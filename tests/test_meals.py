import pytest
from app.meals import PERIODS, period
from test_accounts import client  # noqa: F401
from test_catalog import DISHES
from test_orders import api, login  # noqa: F401
from twiggy_common.config import get_settings


@pytest.mark.parametrize(
    "hour,expected",
    [(0, "late night"), (5, "breakfast"), (11, "lunch"), (16, "evening snacks"),
     (19, "dinner"), (23, "late night")],
)
def test_periods(hour, expected):
    assert period(hour)[0] == expected


def test_every_idea_exists_in_the_dataset():
    assert all(any(w in d["name"] for d in DISHES) for _, _, words in PERIODS for w in words)


def test_ideas_need_an_open_restaurant(api, monkeypatch):  # noqa: F811
    who = login(api)
    lunch = api.get("/api/v1/meal-period", headers=who).json()
    assert lunch["period"] == "lunch" and lunch["dish_ideas"]
    monkeypatch.setenv("CLOCK_OVERRIDE", "2026-12-22T07:00:00+05:30")
    get_settings.cache_clear()
    early = api.get("/api/v1/meal-period", headers=who).json()
    assert (early["period"], early["open_restaurants"], early["dish_ideas"]) == ("breakfast", 0, [])
