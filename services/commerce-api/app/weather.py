"""Current weather at the delivery address (Open-Meteo), cached. A suggestion signal only."""
import logging
import time
from datetime import UTC, datetime

import httpx
from fastapi import APIRouter

from app.order_routes import User

log = logging.getLogger("twiggy")
router = APIRouter(prefix="/api/v1")
URL = "https://api.open-meteo.com/v1/forecast"
FRESH_SECONDS, STALE_SECONDS = 15 * 60, 2 * 60 * 60
_cache: dict[tuple, tuple[float, dict]] = {}
# Words that match dish names in the dataset.
IDEAS = {
    "rainy": ["Pav Bhaji", "Vada Pav", "Medu Vada", "Upma"],
    "hot": ["Fruit Custard", "Sprouts Chaat", "Salad"],
    "cool": ["Khichdi", "Dal Makhani", "Rogan Josh", "Gulab Jamun"],
    "mild": [],
}


def condition(temperature: float, precipitation: float, code: int) -> str:
    # WMO codes 51-67 are drizzle and rain, 80 and above are showers and storms.
    if precipitation > 0 or 51 <= code <= 67 or code >= 80:
        return "rainy"
    if temperature >= 30:
        return "hot"
    return "cool" if temperature <= 18 else "mild"


async def current(lat: float, lng: float, transport=None, clock=time.monotonic) -> dict:
    key = (round(lat, 2), round(lng, 2))
    saved = _cache.get(key)
    if saved and clock() - saved[0] < FRESH_SECONDS:
        return saved[1]
    try:
        async with httpx.AsyncClient(timeout=5, transport=transport) as http:
            params = {
                "latitude": key[0],
                "longitude": key[1],
                "current": "temperature_2m,precipitation,weather_code",
            }
            res = (await http.get(URL, params=params)).raise_for_status()
        now = res.json()["current"]
        kind = condition(now["temperature_2m"], now["precipitation"], now["weather_code"])
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        log.warning("weather unavailable", exc_info=True)
        if saved and clock() - saved[0] < STALE_SECONDS:
            return saved[1] | {"stale": True}
        return {"available": False}
    result = {
        "available": True,
        "stale": False,
        "condition": kind,
        "temperature_c": now["temperature_2m"],
        "fetched_at": datetime.now(UTC).isoformat(),
        "dish_ideas": IDEAS[kind],
        "source": "Weather data by Open-Meteo.com",
    }
    _cache[key] = (clock(), result)
    return result


@router.get("/weather")
async def weather(user: User):
    return await current(user["address"]["latitude"], user["address"]["longitude"])
