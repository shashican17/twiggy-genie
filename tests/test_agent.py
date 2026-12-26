"""Real genie-agent, MCP server, commerce API and database, with a scripted model."""
import asyncio
import json

import httpx
from fastapi.testclient import TestClient
from pymongo import MongoClient
from test_catalog import load
from test_mcp import DB, PROFILE, urls  # noqa: F401
from test_orders import SAFE
from twiggy_common.config import get_settings
from twiggy_common.llm import Completion, LLMError
from twiggy_genie.agent import build, trim
from twiggy_genie.api import llm


class Scripted:
    def __init__(self):
        self.seen, self.offered = [], []
        add = ("add_to_cart", {"dish_id": SAFE[0]["id"]})
        self.turns = [add, ("preview_order", {}), ("place_order", {"confirmation_id": "x" * 20})]

    async def complete(self, messages, tools, on_text=None):
        self.seen.append(json.dumps(messages))
        self.offered = [t["function"]["name"] for t in tools]
        message = {"role": "assistant", "content": "Please press Confirm."}
        if self.turns:
            name, args = self.turns.pop(0)
            call = {"name": name, "arguments": json.dumps(args)}
            message = {"role": "assistant", "tool_calls": [{"id": name, "function": call}]}
        if on_text and message.get("content"):
            on_text(message["content"])
        return Completion("fake", "fake", message, 1, 1, 1, [])


def test_only_the_user_can_place_an_order(urls, monkeypatch):  # noqa: F811
    api, mcp_url = urls
    for key, value in {
        "COMMERCE_API_URL": api,
        "MCP_SERVER_URL": mcp_url,
        "MONGODB_DATABASE": DB,
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    app = load("genie_main", "services/genie-agent/app/main.py").app
    model = Scripted()
    app.dependency_overrides[llm] = lambda: model

    def login():
        token = httpx.post(f"{api}/api/eval/token", json=PROFILE).json()["token"]
        return {"authorization": f"Bearer {token}"}

    with TestClient(app) as genie:
        me = login()
        first = genie.post("/chat", json={"message": "order a dosa"}, headers=me).json()
        pending = first["pending_order"]
        assert [t["ok"] for t in first["trace"]] == [True, True, False]
        assert "place_order" not in model.offered
        assert pending["confirmation_id"] not in "".join(model.seen)
        url = f"/chat/{first['conversation_id']}/confirm"
        wrong = {"confirmation_id": "y" * 20}
        assert genie.post(url, json=wrong, headers=me).status_code == 409
        body = {"confirmation_id": pending["confirmation_id"]}
        assert genie.post(url, json=body, headers=login()).status_code == 404
        assert genie.post(url, json=body, headers=me).json()["order"]["status"] == "PLACED"
        assert genie.post(url, json=body, headers=me).status_code == 409

        # Lost reply: the order exists but the conversation still shows the preview.
        with MongoClient(get_settings().mongodb_uri) as mongo:
            mongo[DB].conversations.update_one(
                {"_id": first["conversation_id"]}, {"$set": {"pending": pending}}
            )
        again = genie.post(url, json=body, headers=me)
        assert again.status_code == 200 and again.json()["order"]["status"]
        assert len(httpx.get(f"{api}/api/v1/orders", headers=me).json()) == 1
        traced = {"x-correlation-id": "trace-abc"}
        model.turns = [("view_cart", {})]
        genie.post("/chat", json={"message": "cart?"}, headers=me | traced)
        with MongoClient(get_settings().mongodb_uri) as mongo:
            assert mongo[DB].tool_execution_logs.find_one({"correlation_id": "trace-abc"})
        assert genie.post("/chat", json={"message": "hi"}).status_code == 401
        streamed = genie.post("/chat/stream", json={"message": "thanks"}, headers=me).text
        kinds = [json.loads(e[6:])["type"] for e in streamed.split("\n\n") if e]
        assert kinds == ["token", "done"]
        listed = genie.get("/chats", headers=me).json()
        assert listed and genie.get("/chats", headers=login()).json() == []
        url = f"/chats/{first['conversation_id']}"
        assert genie.get(url, headers=me).json()["turns"][0]["text"] == "order a dosa"
        assert genie.get(url, headers=login()).status_code == 404
    get_settings.cache_clear()


def test_trim_starts_on_a_user_turn():
    history = [{"role": "user"}, {"role": "assistant"}, {"role": "tool"}] * 20
    assert trim(history, 10)[0]["role"] == "user" and len(trim(history, 10)) == 9


def test_model_failure_after_tools_keeps_the_turn():
    class Failing:
        calls = 0

        async def complete(self, messages, tools, on_text=None):
            self.calls += 1
            if self.calls > 1:
                raise LLMError("all_providers_failed", "down")
            call = {"name": "add_to_cart", "arguments": "{}"}
            message = {"role": "assistant", "tool_calls": [{"id": "1", "function": call}]}
            return Completion("fake", "fake", message, 1, 1, 1, [])

    async def tool(name, args):
        assert args["idempotency_key"]
        return True, {}

    tools = [{"function": {"name": "add_to_cart"}}]
    profile = {"city": "Pune", "diet": "veg", "allergens": [], "default_budget": 1}
    graph = build(Failing(), tool, tools, profile, 4)
    state = {"messages": [{"role": "user", "content": "x"}], "trace": [], "pending": None,
             "steps": 0, "provider": None,
             "usage": {"input_tokens": 0, "output_tokens": 0, "llm_ms": 0, "model": None}}
    result = asyncio.run(graph.ainvoke(state))
    assert "check your cart" in result["messages"][-1]["content"]
