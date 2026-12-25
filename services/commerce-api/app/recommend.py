"""Explainable ranking: fixed points per signal, only for dishes the user can order now."""
from collections import Counter
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.account_routes import Config, Db
from app.domain import availability, dish_allowed, eta_minutes, now
from app.meals import period
from app.order_routes import User
from app.orders import price

router = APIRouter(prefix="/api/v1")


def score(dish: dict, history: dict) -> tuple[float, list[str]]:
    points, reasons = dish["rating"] / 2, []
    if times := history["times"].get(dish["id"]):
        points += 3 * min(times, 3)
        reasons.append(f"You've ordered it {times} time(s)")
    if stars := history["stars"].get(dish["id"]):
        average = sum(stars) / len(stars)
        points += 4 * (average - 3)
        if average >= 4:
            reasons.append(f"You rated it {average:g}/5")
    if dish["restaurant_id"] in history["restaurants"]:
        points += 2
        reasons.append("From a restaurant you've used")
    if dish["cuisine"] == history["cuisine"]:
        points += 2
        reasons.append(f"You often order {dish['cuisine']}")
    if dish["id"] in history["this_period"]:
        points += 3
        reasons.append("You usually order it around this time")
    if history["average_total"] and dish["total_paise"] <= history["average_total"]:
        points += 1
        reasons.append("Within your usual spend")
    return points, reasons or [f"Rated {dish['rating']} by diners"]


@router.get("/recommendations")
async def recommendations(user: User, db: Db, s: Config):
    zone, at = ZoneInfo(s.timezone), now(s)
    stored = await db.user_preferences.find_one({"_id": user["_id"]}) or {}
    orders = await db.orders.find(
        {"user_id": user["_id"], "status": {"$ne": "CANCELLED"}}
    ).to_list()
    times, stars, this_period, restaurants = Counter(), {}, set(), Counter()
    for order in orders:
        restaurants[order["restaurant_id"]] += 1
        same_period = period(order["created_at"].astimezone(zone).hour)[0] == period(at.hour)[0]
        for item in order["items"]:
            times[item["dish_id"]] += 1
            if same_period:
                this_period.add(item["dish_id"])
            if order.get("rating"):
                stars.setdefault(item["dish_id"], []).append(order["rating"])
    places = {r["_id"]: r for r in await db.restaurants.find({}).to_list()}
    cuisines = Counter()
    for restaurant_id, count in restaurants.items():
        cuisines[places[restaurant_id]["cuisine"]] += count
    history = {
        "times": times,
        "stars": stars,
        "this_period": this_period,
        "restaurants": set(restaurants),
        "cuisine": cuisines.most_common(1)[0][0] if cuisines else None,
        "average_total": sum(o["total_paise"] for o in orders) / len(orders) if orders else None,
    }
    open_ids = [
        i for i, r in places.items() if r["city"] == user["city"] and availability(r, at) == "open"
    ]
    ignored = set(stored.get("ignored_dish_ids") or [])
    max_spice = stored.get("max_spice")
    home = (user["address"]["latitude"], user["address"]["longitude"])
    ranked = []
    for dish in await db.dishes.find({"restaurant_id": {"$in": open_ids}}).to_list():
        if dish["id"] in ignored or not dish_allowed(dish, user["diet"], set(user["allergens"])):
            continue
        if max_spice is not None and dish["spice_level"] > max_spice:
            continue
        place = places[dish["restaurant_id"]]
        line = [{"unit_price_paise": dish["price_paise"], "quantity": 1}]
        dish |= {"cuisine": place["cuisine"], "total_paise": price(line, s)["total_paise"]}
        if dish["total_paise"] > user["default_budget_paise"]:
            continue
        points, reasons = score(dish, history)
        ranked.append(
            {
                "dish_id": dish["id"],
                "name": dish["name"],
                "restaurant_name": place["name"],
                "total_paise": dish["total_paise"],
                "eta_minutes": eta_minutes(
                    dish["prep_minutes"], (place["lat"], place["lng"]), home, s
                ),
                "score": round(points, 2),
                "reasons": reasons,
            }
        )
    ranked.sort(key=lambda d: (-d["score"], d["eta_minutes"], d["dish_id"]))
    chosen: dict[str, dict] = {}
    for item in ranked:  # one per kind of dish, for variety
        chosen.setdefault(item["name"].split(" (")[0], item)
    return {"based_on_orders": len(orders), "items": list(chosen.values())[:5]}


class Rating(BaseModel):
    model_config = ConfigDict(extra="forbid")
    stars: int = Field(ge=1, le=5)


@router.post("/orders/{order_id}/rating")
async def rate(order_id: str, body: Rating, user: User, db: Db):
    mine = {"_id": order_id, "user_id": user["_id"]}
    done = await db.orders.update_one(
        mine | {"status": "DELIVERED"}, {"$set": {"rating": body.stars}}
    )
    if not done.matched_count:
        if await db.orders.find_one(mine):
            raise HTTPException(409, "You can rate an order after it is delivered")
        raise HTTPException(404, "Order not found")
    return {"order_id": order_id, "rating": body.stars}
