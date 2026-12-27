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
from app.search import base
from app.tenancy import dataset_of
from app.weather import IDEAS
from app.weather import current as current_weather

router = APIRouter(prefix="/api/v1")


WEIGHTS = {
    "quality": 0.5, "repeat": 3, "stars": 4, "restaurant": 2, "cuisine": 2, "period": 3,
    "spend": 1, "liked": 5, "liked_kind": 2, "disliked_kind": -4, "weather": 2, "meal": 1,
}


def score(dish: dict, history: dict, w: dict = WEIGHTS) -> tuple[float, list[str]]:
    points, reasons = dish["rating"] * w["quality"], []
    name = dish.get("name", "")

    def add(weight: str, reason: str | None, times: float = 1) -> None:
        nonlocal points
        points += w[weight] * times
        if reason and w[weight] > 0:
            reasons.append(reason)

    if times := history["times"].get(dish["id"]):
        add("repeat", f"You've ordered it {times} time(s)", min(times, 3))
    if stars := history["stars"].get(dish["id"]):
        average = sum(stars) / len(stars)
        add("stars", f"You rated it {average:g}/5" if average >= 4 else None, average - 3)
    if dish["id"] in history.get("liked", set()):
        add("liked", "You liked it")
    elif base(name) in history.get("liked_kinds", set()):
        add("liked_kind", f"You liked another {base(name)}")
    if base(name) in history.get("disliked_kinds", set()):
        add("disliked_kind", None)
    if dish["restaurant_id"] in history["restaurants"]:
        add("restaurant", "From a restaurant you've used")
    if dish["cuisine"] == history["cuisine"]:
        add("cuisine", f"You often order {dish['cuisine']}")
    if dish["id"] in history["this_period"]:
        add("period", "You usually order it around this time")
    if history["average_total"] and dish["total_paise"] <= history["average_total"]:
        add("spend", "Within your usual spend")
    condition = history.get("weather")
    if any(idea in name for idea in IDEAS.get(condition, [])):
        add("weather", f"Suits the {condition} weather")
    meal, ideas = history.get("meal", ("", []))
    if any(idea in name for idea in ideas):
        add("meal", f"A {meal} choice")
    return points, reasons or [f"Rated {dish['rating']} by diners"]


def top_restaurants(ranked: list[dict], limit: int = 3) -> list[dict]:
    """A restaurant scores as the mean of its three best eligible dishes."""
    grouped: dict[str, list[dict]] = {}
    for dish in ranked:  # already sorted best first
        grouped.setdefault(dish["restaurant_id"], []).append(dish)
    found = [
        {
            "restaurant_id": key,
            "name": dishes[0]["restaurant_name"],
            "score": round(sum(d["score"] for d in dishes[:3]) / len(dishes[:3]), 2),
            "best_dish": dishes[0]["name"],
            "reasons": dishes[0]["reasons"][:2],
        }
        for key, dishes in grouped.items()
    ]
    return sorted(found, key=lambda r: (-r["score"], r["restaurant_id"]))[:limit]


class Feedback(BaseModel):
    model_config = ConfigDict(extra="forbid")
    dish_id: str = Field(max_length=20)
    value: int = Field(ge=-1, le=1)  # 1 like, -1 dislike, 0 clear


@router.post("/recommendations/feedback")
async def feedback(body: Feedback, user: User, db: Db):
    dish = await db.dishes.find_one({"_id": body.dish_id})
    if not dish:
        raise HTTPException(404, "Dish not found")
    key = {"_id": f"{user['_id']}:{body.dish_id}"}
    if body.value == 0:
        await db.feedback.delete_one(key)
    else:
        record = {"user_id": user["_id"], "dish_id": body.dish_id,
                  "kind": base(dish["name"]), "value": body.value}
        await db.feedback.update_one(key, {"$set": record}, upsert=True)
    return body.model_dump()


@router.get("/recommendations")
async def recommendations(user: User, db: Db, s: Config):
    zone, at = ZoneInfo(s.timezone), now(s)
    stored = await db.user_preferences.find_one({"_id": user["_id"]}) or {}
    orders = await db.orders.find(
        {"user_id": user["_id"], "status": {"$ne": "CANCELLED"}, "dataset_id": dataset_of(db)}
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
    opinions = await db.feedback.find({"user_id": user["_id"]}).to_list()
    disliked = {f["dish_id"] for f in opinions if f["value"] < 0}
    weather = await current_weather(
        user["address"]["latitude"], user["address"]["longitude"]
    )
    history |= {
        "liked": {f["dish_id"] for f in opinions if f["value"] > 0},
        "liked_kinds": {f["kind"] for f in opinions if f["value"] > 0},
        "disliked_kinds": {f["kind"] for f in opinions if f["value"] < 0},
        "weather": weather["condition"] if weather.get("available") else None,
        "meal": period(at.hour),
    }
    weights = WEIGHTS | {k: v for k, v in s.recommendation_weights.items() if k in WEIGHTS}
    ignored = set(stored.get("ignored_dish_ids") or []) | disliked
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
        points, reasons = score(dish, history, weights)
        ranked.append(
            {
                "dish_id": dish["id"],
                "name": dish["name"],
                "restaurant_id": dish["restaurant_id"],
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
    return {
        "based_on_orders": len(orders),
        "weather": history["weather"],
        "items": list(chosen.values())[:5],
        "restaurants": top_restaurants(ranked),
    }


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
