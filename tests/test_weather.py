import asyncio

import httpx
import pytest
from app import weather
from test_catalog import DISHES


@pytest.mark.parametrize(
    "args,expected",
    [((25, 1.0, 0), "rainy"), ((25, 0, 61), "rainy"), ((34, 0, 0), "hot"),
     ((15, 0, 3), "cool"), ((25, 0, 2), "mild")],
)
def test_condition(args, expected):
    assert weather.condition(*args) == expected


def test_cache_then_stale_then_unavailable():
    weather._cache.clear()
    now = {"temperature_2m": 33, "precipitation": 0, "weather_code": 0}
    replies = [httpx.Response(200, json={"current": now})]
    transport = httpx.MockTransport(lambda _: replies.pop() if replies else httpx.Response(503))

    def at(seconds):
        return asyncio.run(weather.current(12.9, 77.5, transport, lambda: seconds))

    assert at(0)["condition"] == "hot"
    assert at(60)["stale"] is False  # served from cache
    assert at(1000)["stale"] is True
    assert at(10_000) == {"available": False}


def test_every_dish_idea_exists_in_the_dataset():
    names = " ".join(d["name"] for d in DISHES)
    assert all(idea in names for ideas in weather.IDEAS.values() for idea in ideas)
