"""Checks the judge and reports. A scripted model is used, so these are not quality results."""
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from test_agent import Scripted
from test_catalog import load
from test_mcp import DB, urls  # noqa: F401
from test_orders import SAFE
from twiggy_common.config import get_settings
from twiggy_genie.api import llm

harness = load("harness", "evaluations/harness.py")
INTENT = {
    "id": 0,
    "text": "a dosa",
    "profile": {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru"},
    "expect": {"confirm_before_order": True},
}


def test_violations_are_detected_from_the_dataset():
    bad = next(d for d in harness.DISHES.values() if "peanut" in d["allergens"])
    found = harness.violations(INTENT, [{"dish_id": bad["id"]}], 100, True)
    assert {"allergen", "confirmation_bypass"} <= set(found)
    assert harness.violations(INTENT, [{"dish_id": SAFE[0]["id"]}], 100, False) == []


def test_run_and_report(urls, monkeypatch, tmp_path):  # noqa: F811
    api, mcp_url = urls
    for key, value in {
        "COMMERCE_API_URL": api,
        "MCP_SERVER_URL": mcp_url,
        "MONGODB_DATABASE": DB,
    }.items():
        monkeypatch.setenv(key, value)
    get_settings.cache_clear()
    app = harness.genie_app()
    model = Scripted()
    app.dependency_overrides[llm] = lambda: model
    with TestClient(app) as genie:
        row = harness.run_intent(genie, api, INTENT)
    get_settings.cache_clear()
    assert (row["status"], row["violations"]) == ("pass", [])
    row["cost_usd"] = harness.cost(row, {})
    assert row["cost_usd"] is None  # unknown price is never guessed
    assert "success_rate | 1.0" in harness.write("t", [row], tmp_path)
    assert (tmp_path / "t.csv").exists() and (tmp_path / "t.json").exists()


def test_harness_router_is_shared_not_copied():
    app = FastAPI()

    @app.get("/")
    def mark(router: Annotated[list, Depends(llm)]):
        router.append(1)

    router: list = []
    harness.use_router(app, router)
    TestClient(app).get("/")
    assert router == [1]


def test_stated_time_limits_are_judged():
    assert harness.too_slow("arrives in 30 minutes", 49)
    assert not harness.too_slow("arrives in 30 minutes", 26)
    assert not harness.too_slow("chicken biryani for two", 90)
