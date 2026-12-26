import pytest
from app import recommend


@pytest.fixture(autouse=True)
def no_live_weather(monkeypatch):
    """Ranking tests must not depend on today's weather or the network."""

    async def unavailable(*_):
        return {"available": False}

    monkeypatch.setattr(recommend, "current_weather", unavailable)
