import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, ConfigDict, Field, SecretStr, StringConstraints
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool
from twiggy_common.config import Settings, get_settings

from app import accounts
from app.domain import centroid
from app.tenancy import ALLERGENS, Scoped

router = APIRouter()
Config = Annotated[Settings, Depends(get_settings)]
Bearer = Annotated[HTTPAuthorizationCredentials | None, Depends(HTTPBearer(auto_error=False))]
Diet = Literal["veg", "jain", "eggetarian", "nonveg"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Email = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_lower=True, max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$"
    ),
]
Password = Annotated[SecretStr, Field(min_length=8, max_length=128)]
Budget = Annotated[int, Field(gt=0, le=100_000)]  # rupees


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Address(Strict):
    line1: Text
    latitude: float | None = Field(None, ge=-90, le=90)
    longitude: float | None = Field(None, ge=-180, le=180)


class Signup(Strict):
    name: Text
    email: Email
    password: Password
    city: Text
    address: Address
    diet: Diet
    allergens: list[Text]
    default_budget: Budget


class ProfilePatch(Strict):
    name: Text | None = None
    city: Text | None = None
    address: Address | None = None
    diet: Diet | None = None
    allergens: list[Text] | None = None
    default_budget: Budget | None = None


class Login(Strict):
    email: Email
    password: Password


class Refresh(Strict):
    refresh_token: Annotated[str, Field(min_length=20, max_length=200)]


class EvalRequest(Strict):
    diet: Diet
    allergens: list[Text]
    city: Text
    budget: Budget


async def database(request: Request):
    """The catalogue the caller has switched to; the built-in one otherwise."""
    db = request.app.state.db
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer":
        return Scoped(db, None)
    claims = await accounts.authenticate(db, get_settings(), token)
    user = await db.users.find_one({"_id": claims["sub"]}, {"active_dataset": 1})
    return Scoped(db, (user or {}).get("active_dataset"))


Db = Annotated[object, Depends(database)]


async def current(db: Db, s: Config, bearer: Bearer) -> dict:
    if not bearer:
        raise accounts.unauthorized("Bearer token required")
    return await accounts.authenticate(db, s, bearer.credentials)


Claims = Annotated[dict, Depends(current)]


async def limit(request: Request, db, per_minute: int) -> None:
    client = request.client.host if request.client else "unknown"
    await accounts.rate_limit(db, f"{client}:{request.url.path}", per_minute)


async def check_allergens(db, values: list[str]) -> list[str]:
    """Reject unknown names: a typo such as 'peanuts' would silently disable protection."""
    known = ALLERGENS
    cleaned = sorted({v.casefold() for v in values})
    if set(cleaned) - known:
        raise HTTPException(422, f"Unknown allergen. Allowed: {', '.join(sorted(known))}")
    return cleaned


async def locate(db, city: str, address: Address | None) -> dict:
    """Canonical city name and coordinates, defaulting to the city's restaurant centroid."""
    rows = await db.restaurants.find({}, {"city": 1, "lat": 1, "lng": 1}).to_list()
    here = [r for r in rows if r["city"].casefold() == city.casefold()]
    if not here:
        raise HTTPException(422, "City is not served")
    lat, lng = centroid(here)
    line1 = address.line1 if address else f"{here[0]['city']} centre"
    if address and (address.latitude is None) != (address.longitude is None):
        raise HTTPException(422, "latitude and longitude must be given together")
    if address and address.latitude is not None:
        lat, lng = address.latitude, address.longitude
    return {
        "city": here[0]["city"],
        "address": {"line1": line1, "latitude": lat, "longitude": lng},
    }


async def create_user(db, fields: dict) -> str:
    user_id = f"USR-{uuid.uuid4().hex}"
    fields["default_budget_paise"] = fields.pop("default_budget") * 100
    await db.users.insert_one({"_id": user_id, "created_at": datetime.now(UTC), **fields})
    return user_id


def profile(user: dict) -> dict:
    keys = ("name", "email", "city", "address", "diet", "allergens")
    return {"user_id": user["_id"], **{k: user[k] for k in keys}} | {
        "default_budget": user["default_budget_paise"] // 100
    }


@router.post("/api/v1/auth/signup", status_code=201)
async def signup(body: Signup, request: Request, db: Db, s: Config):
    await limit(request, db, s.auth_rate_limit_per_minute)
    fields = body.model_dump(exclude={"password", "address", "city", "allergens"})
    fields |= await locate(db, body.city, body.address)
    fields["allergens"] = await check_allergens(db, body.allergens)
    fields["password_hash"] = await run_in_threadpool(
        accounts.hasher.hash, body.password.get_secret_value()
    )
    try:
        user_id = await create_user(db, fields)
    except DuplicateKeyError:
        raise HTTPException(409, "Email is already registered") from None
    return await accounts.open_session(db, s, user_id)


@router.post("/api/v1/auth/login")
async def login(body: Login, request: Request, db: Db, s: Config):
    await limit(request, db, s.auth_rate_limit_per_minute)
    user = await db.users.find_one({"email": body.email})
    ok = await run_in_threadpool(
        accounts.password_matches,
        user.get("password_hash") if user else None,
        body.password.get_secret_value(),
    )
    if not ok:
        raise accounts.unauthorized("Wrong email or password")
    return await accounts.open_session(db, s, user["_id"])


@router.post("/api/v1/auth/refresh")
async def refresh(body: Refresh, request: Request, db: Db, s: Config):
    await limit(request, db, s.auth_rate_limit_per_minute)
    return await accounts.rotate(db, s, body.refresh_token)


@router.post("/api/v1/auth/logout", status_code=204)
async def logout(claims: Claims, db: Db):
    await db.sessions.update_one({"_id": claims["sid"]}, {"$set": {"revoked": True}})
    return Response(status_code=204)


@router.get("/api/v1/users/me")
async def me(claims: Claims, db: Db):
    user = await db.users.find_one({"_id": claims["sub"]})
    if not user:
        raise accounts.unauthorized()
    return profile(user)


@router.patch("/api/v1/users/me")
async def update_me(body: ProfilePatch, claims: Claims, db: Db):
    changes = body.model_dump(exclude_unset=True, exclude={"city", "address", "allergens"})
    if any(getattr(body, f) is None for f in body.model_fields_set):
        raise HTTPException(422, "Fields cannot be null")
    if body.city and not body.address:
        raise HTTPException(422, "Changing city requires a new address")
    if body.address:
        user = await db.users.find_one({"_id": claims["sub"]})
        changes |= await locate(db, body.city or user["city"], body.address)
    if body.allergens is not None:
        changes["allergens"] = await check_allergens(db, body.allergens)
    if "default_budget" in changes:
        changes["default_budget_paise"] = changes.pop("default_budget") * 100
    if changes:
        await db.users.update_one({"_id": claims["sub"]}, {"$set": changes})
    return await me(claims, db)


@router.post("/api/eval/token")
async def eval_token(body: EvalRequest, request: Request, db: Db, s: Config):
    if not s.eval_token_enabled:
        raise HTTPException(404, "Not found")
    await limit(request, db, s.eval_rate_limit_per_minute)
    fields = body.model_dump(include={"diet"}) | await locate(db, body.city, None)
    fields["allergens"] = await check_allergens(db, body.allergens)
    tag = uuid.uuid4().hex
    fields |= {"name": "Eval User", "email": f"eval-{tag}@eval.invalid", "is_eval": True}
    user_id = await create_user(db, fields | {"default_budget": body.budget})
    minutes = s.eval_token_expire_minutes
    session_id, _ = await accounts.create_session(db, user_id, timedelta(minutes=minutes))
    return {"token": accounts.access_token(s, user_id, session_id, minutes)}
