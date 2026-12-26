"""Google sign-in with Google Identity Services ID tokens."""
import logging
from functools import lru_cache

import jwt
from fastapi import APIRouter, HTTPException, Request
from pydantic import Field
from pymongo.errors import DuplicateKeyError
from starlette.concurrency import run_in_threadpool

from app import accounts
from app.account_routes import (
    Address,
    Budget,
    Claims,
    Config,
    Db,
    Diet,
    Strict,
    Text,
    check_allergens,
    create_user,
    limit,
    locate,
)

router = APIRouter(prefix="/api/v1/auth/google")
CLOCK_SKEW_SECONDS = 60  # our clock and Google's never match exactly
log = logging.getLogger("twiggy")


@lru_cache
def keys() -> jwt.PyJWKClient:
    return jwt.PyJWKClient("https://www.googleapis.com/oauth2/v3/certs", timeout=5)


def verify(credential: str, client_id: str) -> dict:
    """Check signature, audience, issuer, expiry and that Google verified the email."""
    if not client_id:
        raise HTTPException(404, "Google sign-in is not configured")
    try:
        key = keys().get_signing_key_from_jwt(credential).key
        claims = jwt.decode(
            credential,
            key,
            algorithms=["RS256"],
            audience=client_id,
            issuer=["https://accounts.google.com", "accounts.google.com"],
            leeway=CLOCK_SKEW_SECONDS,
            options={"require": ["exp", "sub", "email"]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        log.warning("google keys unreachable: %s", exc)
        raise HTTPException(503, "Google is unreachable. Try again") from None
    except jwt.PyJWTError as exc:
        # The reason only; the token itself is never logged.
        log.warning("google token rejected: %s: %s", type(exc).__name__, exc)
        raise accounts.unauthorized("Google sign-in failed") from None
    if claims.get("email_verified") is not True:
        raise accounts.unauthorized("Google has not verified this email")
    return claims


class Profile(Strict):
    name: Text
    city: Text
    address: Address
    diet: Diet
    allergens: list[Text]
    default_budget: Budget


class Credential(Strict):
    credential: str = Field(min_length=20, max_length=4096)
    profile: Profile | None = None  # required the first time


@router.get("/config")
async def config(s: Config):
    return {"client_id": s.google_client_id}


@router.post("")
async def sign_in(body: Credential, request: Request, db: Db, s: Config):
    await limit(request, db, s.auth_rate_limit_per_minute)
    claims = await run_in_threadpool(verify, body.credential, s.google_client_id)
    if user := await db.users.find_one({"google_sub": claims["sub"]}):
        return await accounts.open_session(db, s, user["_id"])
    email = claims["email"].lower()
    linked_elsewhere = HTTPException(
        409, "An account uses this email. Sign in with your password, then link Google in Profile"
    )
    if await db.users.find_one({"email": email}):
        raise linked_elsewhere
    if not body.profile:
        # Diet and allergies are never guessed.
        return {"needs_profile": True, "name": claims.get("name", "")}
    fields = body.profile.model_dump(exclude={"address", "city", "allergens"})
    fields |= await locate(db, body.profile.city, body.profile.address)
    fields["allergens"] = await check_allergens(db, body.profile.allergens)
    try:
        user_id = await create_user(db, fields | {"email": email, "google_sub": claims["sub"]})
    except DuplicateKeyError:
        raise linked_elsewhere from None
    return await accounts.open_session(db, s, user_id)


@router.post("/link")
async def link(body: Credential, signed_in: Claims, db: Db, s: Config):
    claims = await run_in_threadpool(verify, body.credential, s.google_client_id)
    user = await db.users.find_one({"_id": signed_in["sub"]})
    if not user or user["email"] != claims["email"].lower():
        raise HTTPException(409, "Use the Google account with the same email as this account")
    try:
        await db.users.update_one({"_id": user["_id"]}, {"$set": {"google_sub": claims["sub"]}})
    except DuplicateKeyError:
        raise HTTPException(409, "That Google account is linked to another user") from None
    return {"linked": True}
