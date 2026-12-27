import asyncio
import hashlib
import json
import uuid
from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from pymongo.errors import DuplicateKeyError

from app import orders
from app.account_routes import Claims, Config, Db

router = APIRouter(prefix="/api/v1")
MAX_QUANTITY = 50


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AddItem(Strict):
    dish_id: str = Field(max_length=20)
    quantity: int = Field(1, ge=1, le=MAX_QUANTITY)
    exclude_allergens: list[str] = Field(default_factory=list, max_length=20)  # for this request
    idempotency_key: str | None = Field(None, max_length=64)


class SetQuantity(Strict):
    quantity: int = Field(ge=0, le=MAX_QUANTITY)  # 0 removes the item


class Place(Strict):
    confirmation_id: str = Field(min_length=10, max_length=100)


class Preview(Strict):
    # Rupees. Send only a figure the user stated; it replaces the profile default.
    budget: int | None = Field(None, gt=0, le=100_000)


class Cancel(Strict):
    reason: str = Field(max_length=200)


async def current_user(claims: Claims, db: Db) -> dict:
    if user := await db.users.find_one({"_id": claims["sub"]}):
        return user
    raise HTTPException(401, "Unknown user")


User = Annotated[dict, Depends(current_user)]


def view(cart: dict | None, s) -> dict:
    items = cart["items"] if cart else []
    return {
        "restaurant_id": cart["restaurant_id"] if cart else None,
        "version": cart["version"] if cart else None,
        "items": items,
        **orders.price(items, s),
    }


async def save(
    db, user_id: str, old: dict | None, restaurant_id: str, items: list, key: str | None = None
):
    """Write only if nobody changed the cart since it was read."""
    cart = {"_id": user_id, "restaurant_id": restaurant_id, "items": items}
    cart["version"] = uuid.uuid4().hex
    applied = (old or {}).get("applied", []) + ([key] if key else [])
    cart["applied"] = applied[-20:]
    unchanged = {"_id": user_id, "version": old["version"]} if old else None
    conflict = HTTPException(409, "Cart changed at the same time. Try again")
    if not items:
        if old and not (await db.carts.delete_one(unchanged)).deleted_count:
            raise conflict
        return None
    if old:
        if not (await db.carts.replace_one(unchanged, cart)).matched_count:
            raise conflict
    else:
        try:
            await db.carts.insert_one(cart)
        except DuplicateKeyError:
            raise conflict from None
    return cart


@router.get("/carts/current")
async def view_cart(user: User, db: Db, s: Config):
    cart = view(await db.carts.find_one({"_id": user["_id"]}), s)
    if cart["restaurant_id"]:
        cart |= await orders.delivery(db, s, user, cart["restaurant_id"])
    return cart


@router.post("/carts/items")
async def add_item(body: AddItem, user: User, db: Db, s: Config):
    seen = await db.carts.find_one({"_id": user["_id"]})
    if body.idempotency_key and seen and body.idempotency_key in seen.get("applied", []):
        return view(seen, s)  # a retry of an addition that already happened
    dish = await orders.check_dish(db, s, user, body.dish_id)
    if set(body.exclude_allergens) & set(dish["allergens"] or []):
        raise HTTPException(409, f"{body.dish_id} contains an allergen you asked to avoid")
    cart = await db.carts.find_one({"_id": user["_id"]})
    if cart and cart["restaurant_id"] != dish["restaurant_id"]:
        raise HTTPException(409, "Cart holds another restaurant's items. Empty it first")
    items = [dict(i) for i in cart["items"]] if cart else []
    line = next((i for i in items if i["dish_id"] == body.dish_id), None)
    if not line:
        line = {"dish_id": body.dish_id, "name": dish["name"], "quantity": 0}
        items.append(line)
    line["quantity"] += body.quantity
    line["unit_price_paise"] = dish["price_paise"]
    if line["quantity"] > MAX_QUANTITY:
        raise HTTPException(409, f"At most {MAX_QUANTITY} of one dish")
    saved = await save(
        db, user["_id"], cart, dish["restaurant_id"], items, body.idempotency_key
    )
    return view(saved, s)


@router.patch("/carts/items/{dish_id}")
async def set_quantity(dish_id: str, body: SetQuantity, user: User, db: Db, s: Config):
    cart = await db.carts.find_one({"_id": user["_id"]})
    if not cart or all(i["dish_id"] != dish_id for i in cart["items"]):
        raise HTTPException(404, "Dish is not in your cart")
    if body.quantity:  # removal is always allowed
        await orders.check_dish(db, s, user, dish_id)
    items = [
        i | {"quantity": body.quantity} if i["dish_id"] == dish_id else i
        for i in cart["items"]
        if i["dish_id"] != dish_id or body.quantity
    ]
    return view(await save(db, user["_id"], cart, cart["restaurant_id"], items), s)


@router.post("/orders/preview")
async def preview(user: User, db: Db, s: Config, body: Preview | None = None):
    budget = body.budget * 100 if body and body.budget else None
    return await orders.create_confirmation(db, s, user, budget)


def public(order: dict) -> dict:
    hidden = {"_id", "user_id", "next_at", "confirmation_hash"}
    body = {k: v for k, v in order.items() if k not in hidden}
    return {"order_id": order["_id"], **body}


@router.post("/orders/lookup")
async def lookup(body: Place, user: User, db: Db):
    """Did this confirmation create an order? For recovering from a lost reply; places nothing."""
    digest = hashlib.sha256(body.confirmation_id.encode()).hexdigest()
    query = {"user_id": user["_id"], "confirmation_hash": digest}
    if order := await db.orders.find_one(query):
        return public(order)
    raise HTTPException(404, "No order was placed with this confirmation")


@router.post("/orders", status_code=201)
async def place_order(body: Place, response: Response, user: User, db: Db, s: Config):
    result = await orders.place(db, s, user, body.confirmation_id)
    if result.get("requires_additional_confirmation"):
        response.status_code = 202
        return result
    return public(result)


@router.get("/orders")
async def history(user: User, db: Db):
    found = db.orders.find({"user_id": user["_id"]}).sort("created_at", -1).limit(20)
    return [public(o) for o in await found.to_list()]


@router.get("/orders/{order_id}")
async def track(order_id: str, user: User, db: Db):
    if order := await db.orders.find_one({"_id": order_id, "user_id": user["_id"]}):
        return public(order)
    raise HTTPException(404, "Order not found")


STREAM_SECONDS = 300  # then the client reconnects and its token is checked again


@router.get("/orders/{order_id}/events")
async def events(order_id: str, user: User, db: Db):
    """Server-sent events. Each one is a full snapshot, so reconnecting loses nothing."""
    first = await track(order_id, user, db)  # 404 before the stream starts

    async def snapshots():
        order, sent = first, None
        for second in range(STREAM_SECONDS):
            if order["status"] != sent:
                sent = order["status"]
                yield f"data: {json.dumps(order, default=datetime.isoformat)}\n\n"
            elif second % 15 == 0:
                yield ": keep-alive\n\n"
            if sent in ("DELIVERED", "CANCELLED"):
                return
            await asyncio.sleep(1)
            order = await track(order_id, user, db)

    headers = {"cache-control": "no-cache, no-transform", "x-accel-buffering": "no"}
    return StreamingResponse(snapshots(), media_type="text/event-stream", headers=headers)


@router.post("/orders/{order_id}/cancel")
async def cancel(order_id: str, body: Cancel, user: User, db: Db):
    at = datetime.now(UTC)
    result = await db.orders.update_one(
        {"_id": order_id, "user_id": user["_id"], "status": {"$in": orders.CANCELLABLE}},
        {
            "$set": {"status": "CANCELLED", "next_at": None, "cancel_reason": body.reason},
            "$push": {"history": {"status": "CANCELLED", "at": at}},
        },
    )
    order = await track(order_id, user, db)
    if not result.matched_count:
        raise HTTPException(409, f"An order that is {order['status']} cannot be cancelled")
    return order
