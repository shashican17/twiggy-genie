import secrets
import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool

from app import ingest
from app.account_routes import Config, limit
from app.domain import centroid
from app.order_routes import User

router = APIRouter(prefix="/api/v1/datasets")


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Import(Strict):
    name: str = Field(min_length=1, max_length=60)
    mapping: dict


class Join(Strict):
    code: str = Field(min_length=6, max_length=20)


class Active(Strict):
    dataset_id: str | None = Field(None, max_length=32)


def raw(request: Request):
    return request.app.state.db


@router.post("/uploads")
async def upload(
    request: Request, user: User, s: Config, filename: str = Query(max_length=120)
):
    db = raw(request)
    await limit(request, db, 5)
    data = bytearray()
    async for chunk in request.stream():
        data += chunk
        if len(data) > ingest.MAX_BYTES:
            raise HTTPException(413, "Files up to 5 MB")
    try:
        tables = await run_in_threadpool(ingest.parse, filename, bytes(data))
    except Exception as err:  # noqa: BLE001 - any malformed file is the user's error
        raise HTTPException(422, f"Could not read the file: {str(err)[:200]}") from None
    if not tables:
        raise HTTPException(422, "No table with a header row and data was found")
    mapping, method = await ingest.suggest(tables, s)
    upload_id = uuid.uuid4().hex
    await db.dataset_uploads.insert_one(
        {"_id": upload_id, "user_id": user["_id"], "tables": tables,
         "expires_at": datetime.now(UTC) + timedelta(hours=1)}
    )
    return {
        "upload_id": upload_id, "mapping": mapping, "suggested_by": method,
        "fields": ingest.FIELDS,
        "tables": [{"name": t["name"], "columns": t["columns"], "rows": len(t["rows"])}
                   for t in tables],
    }


@router.post("/uploads/{upload_id}/import", status_code=201)
async def import_upload(upload_id: str, body: Import, request: Request, user: User):
    db = raw(request)
    staged = await db.dataset_uploads.find_one({"_id": upload_id, "user_id": user["_id"]})
    if not staged:
        raise HTTPException(404, "Upload expired. Choose the file again")
    try:
        mapping = ingest.clean(body.mapping, staged["tables"])
    except (KeyError, ValueError, TypeError):
        raise HTTPException(422, "Invalid column mapping") from None
    known = await db.restaurants.find({}).to_list()
    centres = {c: centroid([r for r in known if r["city"] == c]) for c in {r["city"] for r in known}}
    restaurants, dishes, skipped = await run_in_threadpool(
        ingest.build, staged["tables"], mapping, user["city"], centres
    )
    if not restaurants or not dishes:
        raise HTTPException(
            422, "Nothing to import. Check the restaurant name, location, dish link and price"
        )
    dataset_id = uuid.uuid4().hex[:12]
    await db[f"restaurants__{dataset_id}"].insert_many(restaurants)
    await db[f"dishes__{dataset_id}"].insert_many(dishes)
    record = {
        "_id": dataset_id, "owner_id": user["_id"], "members": [user["_id"]], "name": body.name,
        "share_code": secrets.token_urlsafe(8), "cities": sorted({r["city"] for r in restaurants}),
        "restaurants": len(restaurants), "dishes": len(dishes),
    }
    await db.datasets.insert_one(record)
    await db.dataset_uploads.delete_one({"_id": upload_id})
    unknown = sum(d["allergens"] is None or d["veg_type"] == "unknown" for d in dishes)
    return view(record, user) | {"skipped_rows": skipped, "dishes_missing_safety_data": unknown}


def view(d: dict, user: dict) -> dict:
    mine = d["owner_id"] == user["_id"]
    return {
        "id": d["_id"], "name": d["name"], "restaurants": d["restaurants"], "dishes": d["dishes"],
        "cities": d["cities"], "mine": mine, "share_code": d["share_code"] if mine else None,
        "active": user.get("active_dataset") == d["_id"],
    }


@router.get("")
async def listing(request: Request, user: User):
    found = await raw(request).datasets.find({"members": user["_id"]}).to_list()
    return [view(d, user) for d in found]


@router.post("/join")
async def join(body: Join, request: Request, user: User):
    db = raw(request)
    await limit(request, db, 10)
    found = await db.datasets.find_one_and_update(
        {"share_code": body.code}, {"$addToSet": {"members": user["_id"]}}
    )
    if not found:
        raise HTTPException(404, "No dataset has that code")
    return view(found, user)


@router.put("/active")
async def activate(body: Active, request: Request, user: User):
    """Switch catalogue. The cart is emptied; location moves to the data's city and back."""
    db = raw(request)
    home = user.get("home") or {"city": user["city"], "address": user["address"]}
    changes = {"active_dataset": None, "home": None, **home}
    if body.dataset_id:
        query = {"_id": body.dataset_id, "members": user["_id"]}
        dataset = await db.datasets.find_one(query)
        if not dataset:
            raise HTTPException(404, "Dataset not found")
        changes = {"active_dataset": body.dataset_id, "home": home, **home}
        if home["city"] not in dataset["cities"]:
            first = await db[f"restaurants__{body.dataset_id}"].find_one({})
            changes |= {"city": first["city"], "address": {
                "line1": f"{first['city']} centre",
                "latitude": first["lat"], "longitude": first["lng"]}}
    await db.users.update_one({"_id": user["_id"]}, {"$set": changes})
    await db.carts.delete_one({"_id": user["_id"]})
    return {"active": changes["active_dataset"], "city": changes["city"]}


@router.delete("/{dataset_id}", status_code=204)
async def delete(dataset_id: str, request: Request, user: User):
    db = raw(request)
    done = await db.datasets.delete_one({"_id": dataset_id, "owner_id": user["_id"]})
    if not done.deleted_count:
        raise HTTPException(404, "Dataset not found")
    for person in await db.users.find({"active_dataset": dataset_id}).to_list():
        await db.users.update_one(
            {"_id": person["_id"]},
            {"$set": {"active_dataset": None, "home": None, **(person.get("home") or {})}},
        )
        await db.carts.delete_one({"_id": person["_id"]})
    await db[f"restaurants__{dataset_id}"].drop()
    await db[f"dishes__{dataset_id}"].drop()
