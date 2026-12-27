import math
from datetime import datetime, time
from zoneinfo import ZoneInfo

from twiggy_common.config import Settings

DIET_TYPES = {"veg": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}


def now(s: Settings) -> datetime:
    tz = ZoneInfo(s.timezone)
    moment = s.clock_override or datetime.now(tz)
    return moment.astimezone(tz) if moment.tzinfo else moment.replace(tzinfo=tz)


def availability(restaurant: dict, at: datetime) -> str:
    """Return 'open', 'closed' (flagged unavailable) or 'outside_hours'."""
    if not restaurant["is_open"]:
        return "closed"
    start, end = (time.fromisoformat(t) for t in restaurant["open_hours"].split("-"))
    t = at.time()
    inside = start <= t < end if start < end else t >= start or t < end
    return "open" if inside else "outside_hours"


def distance_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lng1, lat2, lng2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2
    h += math.cos(lat1) * math.cos(lat2) * math.sin((lng2 - lng1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def eta_minutes(prep: int, origin: tuple, destination: tuple, s: Settings) -> int:
    road = distance_km(origin, destination) * s.road_factor
    return math.ceil(prep + road / s.delivery_speed_kmph * 60 + s.handling_minutes)


def centroid(restaurants: list[dict]) -> tuple[float, float]:
    n = len(restaurants)
    return sum(r["lat"] for r in restaurants) / n, sum(r["lng"] for r in restaurants) / n


def dish_allowed(dish: dict, diet: str | None, excluded: set[str]) -> bool:
    allergens = dish.get("allergens")
    if excluded and (allergens is None or excluded & {a.lower() for a in allergens}):
        return False
    if diet == "jain":
        return dish.get("jain_friendly") is True
    # "nonveg" is no restriction, so dishes of unknown type stay visible to those users.
    return diet in (None, "nonveg") or dish["veg_type"] in DIET_TYPES[diet]
