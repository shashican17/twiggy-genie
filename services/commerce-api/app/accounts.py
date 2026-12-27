"""Passwords, sessions, tokens and rate limits. State changes are atomic MongoDB updates."""
import hashlib
import secrets
import time
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import HTTPException
from pymongo import ReturnDocument
from twiggy_common.config import Settings

hasher = PasswordHasher()
DUMMY_HASH = hasher.hash("timing-equaliser")


def unauthorized(message: str = "Invalid or expired credentials") -> HTTPException:
    return HTTPException(401, message)


def password_matches(stored: str | None, supplied: str) -> bool:
    """Do the same work when the account does not exist."""
    try:
        hasher.verify(stored or DUMMY_HASH, supplied)
    except Argon2Error:
        return False
    return stored is not None


async def ensure_indexes(db) -> None:
    await db.users.create_index("email", unique=True)
    await db.users.create_index("google_sub", unique=True, sparse=True)
    await db.sessions.create_index("token_hash")
    await db.feedback.create_index("user_id")
    await db.conversations.create_index([("user_id", 1), ("updated_at", -1)])
    await db.sessions.create_index("used_hashes")
    await db.orders.create_index([("user_id", 1), ("created_at", -1)])
    await db.orders.create_index([("status", 1), ("next_at", 1)])
    for name in ("sessions", "rate_limits", "confirmations", "dataset_uploads", "tool_execution_logs"):
        await db[name].create_index("expires_at", expireAfterSeconds=0)


async def rate_limit(db, key: str, limit: int) -> None:
    window = int(time.time() // 60)
    doc = await db.rate_limits.find_one_and_update(
        {"_id": f"{key}:{window}"},
        {
            "$inc": {"count": 1},
            "$setOnInsert": {"expires_at": datetime.now(UTC) + timedelta(minutes=2)},
        },
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    if doc["count"] > limit:
        raise HTTPException(429, "Too many requests. Try again in a minute")


def digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def access_token(s: Settings, user_id: str, session_id: str, minutes: int) -> str:
    claims = {
        "sub": user_id,
        "sid": session_id,
        "iss": "twiggy",
        "aud": "twiggy-api",
        "exp": datetime.now(UTC) + timedelta(minutes=minutes),
    }
    return jwt.encode(claims, s.jwt_secret.get_secret_value(), algorithm="HS256")


async def create_session(db, user_id: str, life: timedelta) -> tuple[str, str]:
    session_id, refresh = uuid.uuid4().hex, secrets.token_urlsafe(32)
    await db.sessions.insert_one(
        {
            "_id": session_id,
            "user_id": user_id,
            "token_hash": digest(refresh),
            "used_hashes": [],
            "revoked": False,
            "expires_at": datetime.now(UTC) + life,
        }
    )
    return session_id, refresh


async def open_session(db, s: Settings, user_id: str) -> dict:
    life = timedelta(days=s.jwt_refresh_token_expire_days)
    return tokens(s, user_id, *await create_session(db, user_id, life))


def tokens(s: Settings, user_id: str, session_id: str, refresh: str) -> dict:
    return {
        "access_token": access_token(s, user_id, session_id, s.jwt_access_token_expire_minutes),
        "refresh_token": refresh,
        "token_type": "bearer",
    }


async def rotate(db, s: Settings, refresh: str) -> dict:
    old, new = digest(refresh), secrets.token_urlsafe(32)
    session = await db.sessions.find_one_and_update(
        {"token_hash": old, "revoked": False, "expires_at": {"$gt": datetime.now(UTC)}},
        {"$set": {"token_hash": digest(new)}, "$push": {"used_hashes": old}},
    )
    if not session:
        # A replayed token may have been stolen, so end that whole session.
        await db.sessions.update_one({"used_hashes": old}, {"$set": {"revoked": True}})
        raise unauthorized()
    return tokens(s, session["user_id"], session["_id"], new)


async def authenticate(db, s: Settings, token: str) -> dict:
    """Return the token's claims if its session is still live."""
    try:
        claims = jwt.decode(
            token,
            s.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience="twiggy-api",
            issuer="twiggy",
            options={"require": ["exp", "sub", "sid"]},
        )
    except jwt.InvalidTokenError:
        raise unauthorized() from None
    live = {"_id": claims["sid"], "user_id": claims["sub"], "revoked": False}
    if not await db.sessions.find_one(live):
        raise unauthorized()
    return claims
