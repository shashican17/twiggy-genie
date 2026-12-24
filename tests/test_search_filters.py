"""Each search filter against the real dataset, and ETA against hand-computed values."""
import pytest
from app.domain import eta_minutes
from test_catalog import DISHES, RESTAURANTS, client  # noqa: F401
from twiggy_common.config import Settings

SAMPLE = next(r for r in RESTAURANTS if r["city"] == "Delhi" and r["is_open"])


@pytest.mark.parametrize(
    "param,value,check",
    [
        ("cuisine", SAMPLE["cuisine"], lambda r: r["cuisine"] == SAMPLE["cuisine"]),
        ("name", SAMPLE["name"], lambda r: r["name"] == SAMPLE["name"]),
        ("min_rating", 4.0, lambda r: r["rating"] >= 4.0),
        ("price_band", SAMPLE["price_band"], lambda r: r["price_band"] == SAMPLE["price_band"]),
    ],
)
def test_restaurant_filters(client, param, value, check):  # noqa: F811
    params = {"city": "Delhi", "limit": 100, param: value}
    items = client.get("/api/v1/restaurants", params=params).json()["items"]
    assert items and all(check(r) for r in items)


def test_closed_restaurants_appear_only_on_request(client):  # noqa: F811
    def statuses(city, open_only):
        params = {"city": city, "open_only": open_only, "limit": 100}
        items = client.get("/api/v1/restaurants", params=params).json()["items"]
        return {r["status"] for r in items}

    city = next(r["city"] for r in RESTAURANTS if not r["is_open"])
    assert statuses(city, True) == {"open"}
    assert "closed" in statuses(city, False)


@pytest.mark.parametrize(
    "param,value,check",
    [
        ("q", "paratha", lambda d: "paratha" in d["name"].lower()),
        ("max_price_paise", 20000, lambda d: d["price_paise"] <= 20000),
        ("max_spice", 1, lambda d: d["spice_level"] <= 1),
        ("min_rating", 4.0, lambda d: d["rating"] >= 4.0),
        ("max_prep_minutes", 15, lambda d: d["prep_minutes"] <= 15),
        ("restaurant_id", SAMPLE["id"], lambda d: d["restaurant_id"] == SAMPLE["id"]),
        ("diet", "veg", lambda d: d["veg_type"] == "veg"),
        ("diet", "eggetarian", lambda d: d["veg_type"] in ("veg", "egg")),
    ],
)
def test_dish_filters(client, param, value, check):  # noqa: F811
    params = {"city": "Delhi", "limit": 100, param: value}
    items = client.get("/api/v1/dishes", params=params).json()["items"]
    assert items and all(check(d) for d in items)
    assert all(d["id"] in {x["id"] for x in DISHES} for d in items)


def test_eta_values():
    s = Settings(_env_file=None)
    assert eta_minutes(10, (12.0, 77.0), (12.0, 77.0), s) == 15  # prep + handling
    # One degree of latitude is 111.19 km: x1.3 at 20 km/h is 433.7 minutes.
    assert eta_minutes(10, (12.0, 77.0), (13.0, 77.0), s) == 449


def test_total_budget_includes_charges(client):  # noqa: F811
    params = {"city": "Delhi", "max_total_paise": 35000, "limit": 100}
    items = client.get("/api/v1/dishes", params=params).json()["items"]
    assert items and all(d["total_for_one_paise"] <= 35000 for d in items)
    assert all(d["total_for_one_paise"] > d["price_paise"] for d in items)


def test_dish_search_respects_a_time_limit(client):  # noqa: F811
    params = {"city": "Delhi", "max_eta_minutes": 30, "limit": 100}
    items = client.get("/api/v1/dishes", params=params).json()["items"]
    assert items and all(d["eta_minutes"] <= 30 and d["restaurant_name"] for d in items)
