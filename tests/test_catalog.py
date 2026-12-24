import importlib.util
from datetime import datetime
from pathlib import Path

import pytest
from app.domain import availability, dish_allowed
from app.repository import get_repository
from fastapi.testclient import TestClient
from twiggy_common.config import Settings, get_settings

ROOT = Path(__file__).parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


RESTAURANTS, DISHES = load("seed", "scripts/seed.py").load()


class FakeRepo:
    async def restaurants(self, **q):
        return [r for r in RESTAURANTS if all(r[k] == v for k, v in q.items())]

    async def dishes(self, ids):
        return [d for d in DISHES if d["restaurant_id"] in set(ids)]


@pytest.fixture
def client():
    app = load("commerce_main", "services/commerce-api/app/main.py").app
    app.dependency_overrides[get_repository] = FakeRepo
    app.dependency_overrides[get_settings] = lambda: Settings(
        _env_file=None, clock_override="2026-12-22T13:00:00+05:30"
    )
    return TestClient(app)


@pytest.mark.parametrize(
    "hours,clock,expected",
    [
        ("10:00-23:00", "09:59", "outside_hours"),
        ("10:00-23:00", "10:00", "open"),
        ("10:00-23:00", "23:00", "outside_hours"),
        ("18:00-02:00", "01:30", "open"),
        ("18:00-02:00", "12:00", "outside_hours"),
    ],
)
def test_opening_hours(hours, clock, expected):
    r = {"is_open": True, "open_hours": hours}
    assert availability(r, datetime.fromisoformat(f"2026-12-22T{clock}")) == expected


def test_diet_and_allergen_rules():
    egg = {"veg_type": "egg", "jain_friendly": False, "allergens": ["egg"]}
    assert not dish_allowed(egg, "veg", set())
    assert dish_allowed(egg, "eggetarian", set())
    assert not dish_allowed(egg, "nonveg", {"egg"})
    assert not dish_allowed({"veg_type": "veg"}, None, {"peanut"})  # unknown is unsafe


def test_restaurant_search(client):
    params = {"city": "bengaluru", "max_eta_minutes": 40, "limit": 100}
    items = client.get("/api/v1/restaurants", params=params).json()["items"]
    assert items
    assert all(r["status"] == "open" and r["eta_minutes"] <= 40 for r in items)


def test_dish_search_respects_restrictions(client):
    params = {"city": "Mumbai", "diet": "jain", "exclude_allergens": ["dairy"], "limit": 100}
    items = client.get("/api/v1/dishes", params=params).json()["items"]
    assert items
    assert all(d["jain_friendly"] and "dairy" not in d["allergens"] for d in items)


def test_menu_and_errors(client):
    assert len(client.get("/api/v1/restaurants/R001/menu").json()["dishes"]) == 25
    assert client.get("/api/v1/restaurants/R999/menu").status_code == 404
    params = {"city": "Pune", "lat": 18.5}
    assert client.get("/api/v1/restaurants", params=params).status_code == 422


def test_clock_override_refused_in_production():
    with pytest.raises(ValueError):
        Settings(_env_file=None, app_env="production", clock_override="2026-12-22T13:00:00")
