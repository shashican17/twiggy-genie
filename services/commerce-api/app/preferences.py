"""Preferences derived from the user's own orders. Only the user's edits are stored."""
from collections import Counter
from statistics import median
from zoneinfo import ZoneInfo

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field

from app.account_routes import Config, Db
from app.domain import dish_allowed
from app.order_routes import User
from app.tenancy import dataset_of

router = APIRouter(prefix="/api/v1/users/me/preferences")


class Edit(BaseModel):
    """Send only what changes."""

    model_config = ConfigDict(extra="forbid")
    ignored_dish_ids: list[str] | None = Field(None, max_length=200)
    max_spice: int | None = Field(None, ge=0, le=5)


async def summarise(db, s, user: dict) -> dict:
    stored = await db.user_preferences.find_one({"_id": user["_id"]}) or {}
    ignored = set(stored.get("ignored_dish_ids") or [])
    orders = await db.orders.find(
        {"user_id": user["_id"], "status": {"$ne": "CANCELLED"}, "dataset_id": dataset_of(db)}
    ).to_list()
    times, restaurants_count = Counter(), Counter()
    for order in orders:
        restaurants_count[order["restaurant_id"]] += 1
        for item in order["items"]:
            times[item["dish_id"]] += item["quantity"]
    dishes = {d["_id"]: d for d in await db.dishes.find({"_id": {"$in": list(times)}}).to_list()}
    places = {
        r["_id"]: r
        for r in await db.restaurants.find({"_id": {"$in": list(restaurants_count)}}).to_list()
    }
    cuisines = Counter()
    for restaurant_id, count in restaurants_count.items():
        cuisines[places[restaurant_id]["cuisine"]] += count
    usual = [
        {
            "dish_id": dish_id,
            "name": dishes[dish_id]["name"],
            "restaurant_id": dishes[dish_id]["restaurant_id"],
            "restaurant_name": places[dishes[dish_id]["restaurant_id"]]["name"],
            "quantity_ordered": count,
        }
        for dish_id, count in times.most_common()
        # Current diet and allergens always win over history.
        if dish_id not in ignored
        and dish_allowed(dishes[dish_id], user["diet"], set(user["allergens"]))
    ][:10]
    totals = [o["total_paise"] for o in orders]
    zone = ZoneInfo(s.timezone)
    hours = Counter(o["created_at"].astimezone(zone).hour for o in orders)
    return {
        "order_count": len(orders),
        "usual_dishes": usual,
        "restaurants": [
            {"restaurant_id": i, "name": places[i]["name"], "orders": n}
            for i, n in restaurants_count.most_common(5)
        ],
        "cuisines": [name for name, _ in cuisines.most_common(3)],
        "average_total_paise": round(sum(totals) / len(totals)) if totals else None,
        "typical_spice": median(dishes[i]["spice_level"] for i in times) if times else None,
        "common_hours": [hour for hour, _ in hours.most_common(3)],
        "max_spice": stored.get("max_spice"),
        "ignored_dish_ids": sorted(ignored),
    }


@router.get("")
async def read(user: User, db: Db, s: Config):
    return await summarise(db, s, user)


@router.patch("")
async def edit(body: Edit, user: User, db: Db, s: Config):
    if changes := body.model_dump(exclude_unset=True):
        await db.user_preferences.update_one(
            {"_id": user["_id"]}, {"$set": changes}, upsert=True
        )
    return await summarise(db, s, user)
