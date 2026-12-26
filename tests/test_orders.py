import asyncio
import json
import threading
from datetime import UTC, datetime, timedelta

import pytest
from app.orders import FLOW, advance, price
from pymongo import AsyncMongoClient, MongoClient
from test_accounts import PROFILE, bearer, client  # noqa: F401
from test_catalog import DISHES, RESTAURANTS
from twiggy_common.config import Settings, get_settings

OPEN = {r["id"] for r in RESTAURANTS if r["city"] == "Bengaluru" and r["is_open"]}
SAFE = sorted(
    (
        d
        for d in DISHES
        if d["restaurant_id"] in OPEN
        and d["veg_type"] == "veg"
        and "peanut" not in d["allergens"]
    ),
    key=lambda d: d["price_paise"],
)


@pytest.fixture
def api(client, monkeypatch):  # noqa: F811
    monkeypatch.setenv("CLOCK_OVERRIDE", "2026-12-22T13:00:00+05:30")
    get_settings.cache_clear()
    return client


def login(api):
    return bearer(api.post("/api/eval/token", json=PROFILE).json()["token"])


def add(api, who, dish, quantity=1):
    body = {"dish_id": dish["id"], "quantity": quantity}
    return api.post("/api/v1/carts/items", json=body, headers=who)


def confirm(api, who):
    return api.post("/api/v1/orders/preview", headers=who).json()["confirmation_id"]


def place(api, who, confirmation):
    return api.post("/api/v1/orders", json={"confirmation_id": confirmation}, headers=who)


def test_totals():
    total = price([{"unit_price_paise": 10_000, "quantity": 2}], Settings(_env_file=None))
    assert total["total_paise"] == 20_000 + 1100 + 1000


def test_cart_rules(api):
    who = login(api)
    bad = next(d for d in DISHES if d["restaurant_id"] in OPEN and "peanut" in d["allergens"])
    meat = next(d for d in DISHES if d["restaurant_id"] in OPEN and d["veg_type"] == "nonveg")
    shut = next(d for d in DISHES if d["restaurant_id"] not in OPEN)
    assert [add(api, who, d).status_code for d in (bad, meat, shut)] == [409, 409, 409]
    assert add(api, who, SAFE[0], 2).json()["items"][0]["quantity"] == 2
    cart = api.get("/api/v1/carts/current", headers=who).json()
    assert cart["restaurant_name"] and cart["eta_minutes"] > 0
    other = next(d for d in SAFE if d["restaurant_id"] != SAFE[0]["restaurant_id"])
    assert add(api, who, other).status_code == 409
    url = f"/api/v1/carts/items/{SAFE[0]['id']}"
    assert api.patch(url, json={"quantity": 0}, headers=who).json()["items"] == []


def test_confirmation_is_single_use_private_and_bound_to_the_cart(api):
    who, stranger = login(api), login(api)
    add(api, who, SAFE[0])
    stale = confirm(api, who)
    add(api, who, SAFE[0])
    assert place(api, who, stale).status_code == 409
    fresh = confirm(api, who)
    assert place(api, stranger, fresh).status_code == 409
    order = place(api, who, fresh)
    assert order.status_code == 201
    assert place(api, who, fresh).status_code == 409
    url = f"/api/v1/orders/{order.json()['order_id']}"
    assert api.get(url, headers=stranger).status_code == 404
    assert len(api.get("/api/v1/orders", headers=who).json()) == 1


def test_expired_confirmation(api):
    who = login(api)
    add(api, who, SAFE[0])
    token = confirm(api, who)
    s = get_settings()
    with MongoClient(s.mongodb_uri) as mongo:
        past = datetime.now(UTC) - timedelta(seconds=1)
        mongo[s.mongodb_database].confirmations.update_many({}, {"$set": {"expires_at": past}})
    assert place(api, who, token).status_code == 409


def test_cancel_and_simulator(api):
    who = login(api)
    add(api, who, SAFE[0])
    url = f"/api/v1/orders/{place(api, who, confirm(api, who)).json()['order_id']}"
    cancelled = api.post(f"{url}/cancel", json={"reason": "test"}, headers=who)
    assert cancelled.json()["status"] == "CANCELLED"

    add(api, who, SAFE[0])
    url = f"/api/v1/orders/{place(api, who, confirm(api, who)).json()['order_id']}"
    s = get_settings()
    with MongoClient(s.mongodb_uri) as mongo:
        past = datetime.now(UTC) - timedelta(seconds=1)
        mongo[s.mongodb_database].orders.update_many(
            {"status": "PLACED"}, {"$set": {"status": "PREPARING", "next_at": past}}
        )
    assert api.post(f"{url}/cancel", json={"reason": "late"}, headers=who).status_code == 409


def test_simulator_reaches_delivered(api):
    who = login(api)
    add(api, who, SAFE[0])
    order_id = place(api, who, confirm(api, who)).json()["order_id"]
    s = get_settings()

    async def run():
        async with AsyncMongoClient(s.mongodb_uri, tz_aware=True) as mongo:
            at = datetime.now(UTC)
            for _ in range(4):
                at += timedelta(minutes=1)
                await advance(mongo[s.mongodb_database], s, at)

    asyncio.run(run())
    order = api.get(f"/api/v1/orders/{order_id}", headers=who).json()
    assert [h["status"] for h in order["history"]] == FLOW


def test_preferences_come_from_real_orders_and_obey_the_profile(api):
    who, stranger = login(api), login(api)
    url = "/api/v1/users/me/preferences"
    assert api.get(url, headers=who).json()["usual_dishes"] == []
    dish = next(d for d in SAFE if d["allergens"])
    add(api, who, dish, 2)
    place(api, who, confirm(api, who))
    found = api.get(url, headers=who).json()
    assert found["order_count"] == 1
    assert found["usual_dishes"][0]["quantity_ordered"] == 2
    assert api.get(url, headers=stranger).json()["order_count"] == 0
    hidden = api.patch(url, json={"ignored_dish_ids": [dish["id"]]}, headers=who).json()
    assert hidden["usual_dishes"] == []
    api.patch(url, json={"ignored_dish_ids": []}, headers=who)
    change = {"allergens": [dish["allergens"][0]]}
    api.patch("/api/v1/users/me", json=change, headers=who)
    assert api.get(url, headers=who).json()["usual_dishes"] == []


def test_tracking_stream_pushes_changes_to_the_owner_only(api):
    who, stranger = login(api), login(api)
    add(api, who, SAFE[0])
    url = f"/api/v1/orders/{place(api, who, confirm(api, who)).json()['order_id']}"
    assert api.get(f"{url}/events", headers=stranger).status_code == 404
    assert api.get(f"{url}/events").status_code == 401
    cancel = threading.Timer(
        1.5, lambda: api.post(f"{url}/cancel", json={"reason": "t"}, headers=who)
    )
    cancel.start()
    text = api.get(f"{url}/events", headers=who).text
    cancel.join()
    seen = [json.loads(e[6:])["status"] for e in text.split("\n\n") if e.startswith("data:")]
    assert seen == ["PLACED", "CANCELLED"]


def test_retried_addition_is_applied_once(api):
    who = login(api)
    body = {"dish_id": SAFE[0]["id"], "idempotency_key": "retry-1"}
    for _ in range(2):
        cart = api.post("/api/v1/carts/items", json=body, headers=who).json()
    assert cart["items"][0]["quantity"] == 1
    assert add(api, who, SAFE[0]).json()["items"][0]["quantity"] == 2


def test_lookup_finds_only_the_owners_order(api):
    who, stranger = login(api), login(api)
    add(api, who, SAFE[0])
    token = confirm(api, who)
    body, url = {"confirmation_id": token}, "/api/v1/orders/lookup"
    assert api.post(url, json=body, headers=who).status_code == 404
    order = place(api, who, token).json()
    assert "confirmation_hash" not in order
    assert api.post(url, json=body, headers=who).json()["order_id"] == order["order_id"]
    assert api.post(url, json=body, headers=stranger).status_code == 404
