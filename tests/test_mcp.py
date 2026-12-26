"""End to end: official MCP client -> mcp-server -> commerce-api -> MongoDB, over real HTTP."""
import asyncio
import os
import socket
import subprocess
import sys
import time

import httpx
import httpx2
import pytest
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pymongo import MongoClient
from pymongo.errors import ServerSelectionTimeoutError
from test_catalog import ROOT, load
from test_orders import SAFE

DB = "twiggy_test_mcp"
MONGO = "mongodb://localhost:27017/?directConnection=true"
TOOLS = {
    "search_restaurants", "get_menu", "add_to_cart", "view_cart", "preview_order",
    "place_order", "track_order", "cancel_order",
    "update_cart_item", "search_dishes", "get_order_history", "get_preferences", "get_weather", "get_meal_period", "get_recommendations", "give_dish_feedback",
}
PROFILE = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 5000}


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def urls():
    base = os.getenv("MONGODB_URI", "mongodb://localhost:27017/?directConnection=true")
    with MongoClient(base, serverSelectionTimeoutMS=2000) as mongo:
        try:
            mongo.drop_database(DB)
        except ServerSelectionTimeoutError:
            if os.getenv("REQUIRE_MONGO"):
                raise
            pytest.skip("MongoDB is not running")
        load("seed_mcp", "scripts/seed.py").seed(mongo[DB])
        api_port, mcp_port = free_port(), free_port()
        api = f"http://127.0.0.1:{api_port}"
        env = os.environ | {
            "MONGODB_DATABASE": DB,
            "JWT_SECRET": "test-secret-" * 4,
            "APP_ENV": "test",
            "CLOCK_OVERRIDE": "2026-12-22T13:00:00+05:30",
            "COMMERCE_API_URL": api,
        }
        processes = [
            subprocess.Popen(
                [sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(port)],
                cwd=ROOT / "services" / name,
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            for name, port in (("commerce-api", api_port), ("mcp-server", mcp_port))
        ]
        try:
            for url in (api, f"http://127.0.0.1:{mcp_port}"):
                for _ in range(100):
                    try:
                        if httpx.get(f"{url}/health/ready").status_code == 200:
                            break
                    except httpx.TransportError:
                        pass
                    time.sleep(0.2)
                else:
                    pytest.fail(f"{url} did not start")
            yield api, f"http://127.0.0.1:{mcp_port}/mcp"
        finally:
            for p in processes:
                p.terminate()
                p.wait(timeout=10)
            mongo.drop_database(DB)


def test_rejects_missing_and_bad_tokens(urls):
    for headers in ({}, {"authorization": "Bearer nonsense"}):
        assert httpx.post(urls[1], json={}, headers=headers).status_code == 401


def test_order_through_an_mcp_client(urls):
    api, mcp_url = urls
    token = httpx.post(f"{api}/api/eval/token", json=PROFILE).json()["token"]

    async def flow():
        headers = {"authorization": f"Bearer {token}"}
        async with (
            httpx2.AsyncClient(headers=headers) as http,
            Client(streamable_http_client(mcp_url, http_client=http)) as client,
        ):
            assert {t.name for t in (await client.list_tools()).tools} == TOOLS

            async def use(name, **args):
                result = await client.call_tool(name, args)
                assert not result.is_error, result.content
                return result.structured_content

            assert (await use("search_restaurants"))["total"] > 0
            assert (await use("search_restaurants", price_band=2))["total"] > 0
            dish = SAFE[0]["id"]
            await use("add_to_cart", dish_id=dish)
            cart = await use("update_cart_item", dish_id=dish, quantity=2)
            assert cart["items"][0]["quantity"] == 2
            menu = await use("get_menu", restaurant_id=SAFE[0]["restaurant_id"])
            assert len(menu["dishes"]) == 25
            assert (await use("view_cart"))["total_paise"] == cart["total_paise"]
            found = await use("search_dishes", limit=50)
            assert all("peanut" not in d["allergens"] for d in found["items"])
            safe = await use("search_dishes", exclude_allergens=["dairy"], limit=50)
            assert safe["items"] and all("dairy" not in d["allergens"] for d in safe["items"])
            refused = await client.call_tool("place_order", {"confirmation_id": "x" * 20})
            assert refused.is_error
            preview = await use("preview_order")
            placed = await use("place_order", confirmation_id=preview["confirmation_id"])
            order_id = placed["order_id"]
            assert (await use("track_order", order_id=order_id))["order_id"] == order_id
            done = await use("cancel_order", order_id=order_id, reason="test")
            assert done["status"] == "CANCELLED"
            assert len((await use("get_order_history"))["orders"]) == 1
            assert (await use("get_preferences"))["order_count"] == 0  # cancelled

    asyncio.run(flow())
    with MongoClient(os.getenv("MONGODB_URI", MONGO)) as mongo:
        logs = list(mongo[DB].tool_execution_logs.find())
    refused = [x for x in logs if x["tool"] == "place_order" and not x["ok"]]
    assert refused and all(x["user_id"].startswith("USR-") for x in logs)
    assert token not in str(logs)
