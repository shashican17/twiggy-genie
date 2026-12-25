"""Time-of-day ideas, limited to what the user can order now. A suggestion, never a rule."""
from fastapi import APIRouter

from app.account_routes import Config, Db
from app.domain import availability, dish_allowed, eta_minutes, now
from app.order_routes import User

router = APIRouter(prefix="/api/v1")
# (starts at this hour, name, words that match dish names in the dataset)
PERIODS = [
    (0, "late night", ["Fried Rice", "Hakka Noodles", "Biryani", "Brownie"]),
    (5, "breakfast", ["Idli Sambar", "Masala Dosa", "Upma", "Aloo Paratha", "Medu Vada"]),
    (11, "lunch", ["Veg Thali", "Biryani", "Jeera Rice", "Khichdi", "Dal Makhani"]),
    (16, "evening snacks", ["Vada Pav", "Pani Puri", "Bhel Puri", "Kathi Roll", "Dabeli"]),
    (19, "dinner", ["Paneer Butter Masala", "Butter Chicken", "Biryani", "Dal Makhani"]),
    (23, "late night", ["Fried Rice", "Hakka Noodles", "Biryani", "Brownie"]),
]


def period(hour: int) -> tuple[str, list[str]]:
    _, name, words = next(p for p in reversed(PERIODS) if hour >= p[0])
    return name, words


@router.get("/meal-period")
async def meal_period(user: User, db: Db, s: Config):
    at = now(s)
    name, words = period(at.hour)
    rows = await db.restaurants.find({"city": user["city"]}).to_list()
    open_now = {r["_id"]: r for r in rows if availability(r, at) == "open"}
    dishes = await db.dishes.find({"restaurant_id": {"$in": list(open_now)}}).to_list()
    home = (user["address"]["latitude"], user["address"]["longitude"])
    ideas = []
    for word in words:
        times = [
            eta_minutes(
                d["prep_minutes"],
                (open_now[d["restaurant_id"]]["lat"], open_now[d["restaurant_id"]]["lng"]),
                home,
                s,
            )
            for d in dishes
            if word in d["name"] and dish_allowed(d, user["diet"], set(user["allergens"]))
        ]
        if times:
            ideas.append({"name": word, "fastest_eta_minutes": min(times)})
    return {
        "period": name,
        "local_time": at.strftime("%H:%M"),
        "open_restaurants": len(open_now),
        "dish_ideas": ideas,
    }
