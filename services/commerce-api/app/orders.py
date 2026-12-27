"""Cart pricing, confirmations, placement and the durable order simulator."""
import asyncio
import hashlib
import json
import logging
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import HTTPException
from pymongo import ReturnDocument
from twiggy_common.config import Settings

from app.domain import availability, dish_allowed, eta_minutes, now
from app.tenancy import dataset_of

log = logging.getLogger("twiggy")
FLOW = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = ["PLACED", "ACCEPTED"]


def price(items: list[dict], s: Settings) -> dict:
    subtotal = sum(i["unit_price_paise"] * i["quantity"] for i in items)
    fee = s.delivery_fee_paise if items else 0
    tax = (subtotal * s.tax_rate_bps + 5000) // 10000
    return {
        "subtotal_paise": subtotal,
        "delivery_fee_paise": fee,
        "tax_paise": tax,
        "total_paise": subtotal + fee + tax,
    }


async def delivery(db, s: Settings, user: dict, restaurant_id: str) -> dict:
    """Restaurant name and ETA to the user's address, using the cart's slowest dish."""
    restaurant = await db.restaurants.find_one({"_id": restaurant_id})
    cart = await db.carts.find_one({"_id": user["_id"]})
    ids = [i["dish_id"] for i in cart["items"]] if cart else []
    dishes = await db.dishes.find({"_id": {"$in": ids}}).to_list()
    home = (user["address"]["latitude"], user["address"]["longitude"])
    prep = max((d["prep_minutes"] for d in dishes), default=0)
    eta = eta_minutes(prep, (restaurant["lat"], restaurant["lng"]), home, s)
    return {"restaurant_name": restaurant["name"], "eta_minutes": eta}


async def check_dish(db, s: Settings, user: dict, dish_id: str) -> dict:
    """Every rule a dish must pass to enter a cart or an order."""
    dish = await db.dishes.find_one({"_id": dish_id})
    if not dish:
        raise HTTPException(404, "Dish not found")
    restaurant = await db.restaurants.find_one({"_id": dish["restaurant_id"]})
    if restaurant["city"] != user["city"]:
        raise HTTPException(409, "Restaurant does not deliver to your city")
    if (status := availability(restaurant, now(s))) != "open":
        raise HTTPException(409, f"Restaurant is not taking orders ({status})")
    if not dish_allowed(dish, user["diet"], set(user["allergens"])):
        raise HTTPException(409, f"{dish_id} breaks your diet or allergen restrictions")
    return dish


async def quote(db, s: Settings, user: dict, cart: dict, session=None) -> dict:
    """Revalidate the cart at current prices. The fingerprint covers all the user approves."""
    items = []
    for item in cart["items"]:
        dish = await check_dish(db, s, user, item["dish_id"])
        items.append(item | {"unit_price_paise": dish["price_paise"]})
    result = {
        "restaurant_id": cart["restaurant_id"],
        "items": items,
        "address": user["address"],
        **price(items, s),
    }
    encoded = json.dumps([cart["version"], result], sort_keys=True).encode()
    return result | {"fingerprint": hashlib.sha256(encoded).hexdigest()}


def check_budget(user: dict, total: int, explicit: int | None) -> int:
    """An explicit request budget replaces the profile default, higher or lower."""
    limit = explicit if explicit is not None else user["default_budget_paise"]
    if total > limit:
        raise HTTPException(
            409,
            f"Total Rs {total / 100:.2f} exceeds the budget of Rs {limit / 100:.2f}. "
            "Reduce the cart, or preview again with a budget the user has explicitly approved",
        )
    return limit


async def issue(db, s: Settings, fields: dict, session=None) -> tuple[str, datetime]:
    token = secrets.token_urlsafe(24)
    expires = datetime.now(UTC) + timedelta(seconds=s.confirmation_ttl_seconds)
    key = hashlib.sha256(token.encode()).hexdigest()
    await db.confirmations.insert_one(
        fields | {"_id": key, "used": False, "expires_at": expires}, session=session
    )
    return token, expires


async def create_confirmation(
    db, s: Settings, user: dict, budget_paise: int | None = None
) -> dict:
    cart = await db.carts.find_one({"_id": user["_id"]})
    if not cart:
        raise HTTPException(409, "Cart is empty")
    order = await quote(db, s, user, cart)
    limit = check_budget(user, order["total_paise"], budget_paise)
    token, expires = await issue(
        db,
        s,
        {
            "user_id": user["_id"],
            "fingerprint": order.pop("fingerprint"),
            "budget_paise": budget_paise,
            "acknowledged": False,
        },
    )
    return order | await delivery(db, s, user, order["restaurant_id"]) | {
        "budget_paise": limit,
        "high_value": order["total_paise"] > s.high_value_threshold_paise,
        "confirmation_id": token,
        "expires_at": expires,
        "requires_confirmation": True,
    }


async def place(db, s: Settings, user: dict, token: str) -> dict:
    """Consume the confirmation, create the order and clear the cart in one transaction."""

    async def work(session):
        confirmation = await db.confirmations.find_one_and_update(
            {
                "_id": hashlib.sha256(token.encode()).hexdigest(),
                "user_id": user["_id"],
                "used": False,
                "expires_at": {"$gt": datetime.now(UTC)},
            },
            {"$set": {"used": True}},
            session=session,
        )
        if not confirmation:
            raise HTTPException(409, "Confirmation is invalid, expired or already used")
        cart = await db.carts.find_one({"_id": user["_id"]}, session=session)
        order = await quote(db, s, user, cart, session) if cart else None
        if not order or order.pop("fingerprint") != confirmation["fingerprint"]:
            raise HTTPException(409, "Cart or profile changed. Preview the order again")
        check_budget(user, order["total_paise"], confirmation["budget_paise"])
        high = order["total_paise"] > s.high_value_threshold_paise
        if high and not confirmation["acknowledged"]:
            # Nothing is placed yet: swap in a second ID that records the first approval.
            fields = {k: confirmation[k] for k in ("user_id", "fingerprint", "budget_paise")}
            second, expires = await issue(db, s, fields | {"acknowledged": True}, session)
            return {
                "requires_additional_confirmation": True,
                "confirmation_id": second,
                "expires_at": expires,
                "total_paise": order["total_paise"],
            }
        at = datetime.now(UTC)
        order |= {
            "_id": f"ORD-{uuid.uuid4().hex[:12]}",
            "confirmation_hash": hashlib.sha256(token.encode()).hexdigest(),
            "user_id": user["_id"],
            "dataset_id": dataset_of(db),
            "status": FLOW[0],
            "history": [{"status": FLOW[0], "at": at}],
            "created_at": at,
            "next_at": at + timedelta(seconds=s.order_step_seconds[0]),
        }
        await db.orders.insert_one(order, session=session)
        await db.carts.delete_one({"_id": user["_id"]}, session=session)
        return order

    async with db.client.start_session() as session:
        return await session.with_transaction(work)


async def advance(db, s: Settings, at: datetime) -> int:
    """Move each due order one step. The status filter makes concurrent workers safe."""
    moved = 0
    for i, status in enumerate(FLOW[:-1]):
        following = FLOW[i + 1]
        wait = s.order_step_seconds[i + 1] if i + 1 < len(s.order_step_seconds) else None
        update = {
            "$set": {
                "status": following,
                "next_at": at + timedelta(seconds=wait) if wait is not None else None,
            },
            "$push": {"history": {"status": following, "at": at}},
        }
        due = {"status": status, "next_at": {"$lte": at}}
        while await db.orders.find_one_and_update(
            due, update, return_document=ReturnDocument.AFTER
        ):
            moved += 1
    return moved


async def run_simulator(db, s: Settings) -> None:
    while True:
        try:
            await advance(db, s, datetime.now(UTC))
        except Exception:
            log.warning("order simulator failed; retrying", exc_info=True)
        await asyncio.sleep(2)
