import asyncio
import json
import logging
import uuid
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Annotated

import httpx
import httpx2
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from mcp import Client
from mcp.client.streamable_http import streamable_http_client
from pydantic import BaseModel, ConfigDict, Field
from twiggy_common.config import Settings, get_settings
from twiggy_common.llm import LLMError, Router, configured
from twiggy_common.logging import correlation_id
from twiggy_common.ratelimit import enforce

from twiggy_genie.agent import build, trim
from twiggy_genie.restrictions import stated_allergens

router = APIRouter()
log = logging.getLogger("twiggy")
Config = Annotated[Settings, Depends(get_settings)]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Chat(Strict):
    message: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(None, max_length=40)


class Confirm(Strict):
    confirmation_id: str = Field(min_length=10, max_length=100)


async def user(s: Config, authorization: Annotated[str, Header()] = "") -> dict:
    try:
        async with httpx.AsyncClient(base_url=s.commerce_api_url, timeout=5) as http:
            res = await http.get("/api/v1/users/me", headers={"authorization": authorization})
    except httpx.HTTPError:
        raise HTTPException(503, "Commerce API is unavailable") from None
    if res.status_code != 200:
        raise HTTPException(401, "Invalid or missing token")
    return res.json() | {"authorization": authorization}


User = Annotated[dict, Depends(user)]


def llm(request: Request) -> Router:
    """One router per process, so its circuit breaker keeps state."""
    if not hasattr(request.app.state, "llm"):
        s = get_settings()
        request.app.state.llm = Router(configured(s), s)
    return request.app.state.llm


@asynccontextmanager
async def tool_session(s: Settings, authorization: str):
    async with (
        httpx2.AsyncClient(
            headers={"authorization": authorization, "x-correlation-id": correlation_id.get()},
            timeout=30,
        ) as http,
        Client(streamable_http_client(s.mcp_server_url, http_client=http)) as client,
    ):

        async def call(name: str, arguments: dict):
            result = await client.call_tool(name, arguments)
            if result.is_error:
                return False, " ".join(getattr(c, "text", "") for c in result.content)
            return True, result.structured_content

        listed = (await client.list_tools()).tools
        tools = [
            {
                "type": "function",
                "function": {
                    "name": t.name,
                    "description": t.description,
                    "parameters": t.input_schema,
                },
            }
            for t in listed
        ]
        yield call, tools


async def load(db, conversation_id: str, user_id: str) -> dict:
    found = await db.conversations.find_one({"_id": conversation_id, "user_id": user_id})
    if not found:
        raise HTTPException(404, "Conversation not found")
    return found


Model = Annotated[Router, Depends(llm)]


@router.post("/chat")
async def chat(body: Chat, me: User, request: Request, s: Config, model: Model):
    enforce(f"chat:{me['user_id']}", s.chat_rate_limit_per_minute)
    return await run_turn(body, me, request.app.state.db, s, model)


@router.post("/chat/stream")
async def chat_stream(body: Chat, me: User, request: Request, s: Config, model: Model):
    """Same turn as /chat, as server-sent events. Disconnecting cancels the turn."""
    enforce(f"chat:{me['user_id']}", s.chat_rate_limit_per_minute)
    queue: asyncio.Queue = asyncio.Queue()

    async def work() -> None:
        try:
            done = await run_turn(body, me, request.app.state.db, s, model, queue.put_nowait)
            queue.put_nowait({"type": "done", **done})
        except HTTPException as exc:
            queue.put_nowait({"type": "error", "message": exc.detail})
        except Exception:
            log.exception("stream failed")
            queue.put_nowait({"type": "error", "message": "Something went wrong. Try again."})

    async def events():
        task = asyncio.create_task(work())
        try:
            while True:
                event = await queue.get()
                yield f"data: {json.dumps(event, default=str)}\n\n"
                if event["type"] in ("done", "error"):
                    break
        finally:
            task.cancel()

    # no-transform stops proxies compressing, and therefore buffering, the stream.
    headers = {"cache-control": "no-cache, no-transform", "x-accel-buffering": "no"}
    return StreamingResponse(events(), media_type="text/event-stream", headers=headers)


async def run_turn(body: Chat, me: dict, db, s: Settings, model: Router, emit=None) -> dict:
    if body.conversation_id:
        old = await load(db, body.conversation_id, me["user_id"])
    else:
        old = {"_id": uuid.uuid4().hex, "messages": [], "pending": None, "version": 0}
    state = {
        "messages": trim([*old["messages"], {"role": "user", "content": body.message}]),
        "trace": [],
        "pending": old["pending"],
        "steps": 0,
        "provider": None,
        "usage": {"input_tokens": 0, "output_tokens": 0, "llm_ms": 0, "model": None},
    }
    avoid = sorted(set(old.get("avoid", [])) | stated_allergens(body.message))
    async with tool_session(s, me["authorization"]) as (call, tools):
        graph = build(model, call, tools, me, s.agent_max_steps, emit, avoid)
        # Errors are returned, not raised, so the MCP session can close cleanly.
        try:
            result, failed = await graph.ainvoke(state, {"recursion_limit": 50}), None
        except LLMError as err:
            result, failed = None, err
    if failed:
        raise HTTPException(503, f"No language model is available ({failed.kind})")

    reply = result["messages"][-1]
    if reply["role"] != "assistant" or reply.get("tool_calls"):
        reply = {"role": "assistant", "content": "I stopped after too many steps. Some changes may have been made, so check your cart."}
        result["messages"].append(reply)
    new = {
        "_id": old["_id"],
        "user_id": me["user_id"],
        "messages": result["messages"],
        "pending": result["pending"],
        "avoid": avoid,
        "version": old["version"] + 1,
        "title": old.get("title") or body.message[:60],
        "updated_at": datetime.now(UTC),
    }
    if old["version"]:
        saved = await db.conversations.replace_one(
            {"_id": old["_id"], "version": old["version"]}, new
        )
        if not saved.matched_count:
            raise HTTPException(409, "Another message is being processed. Try again")
    else:
        await db.conversations.insert_one(new)
    return {
        "conversation_id": old["_id"],
        "reply": reply["content"],
        "trace": result["trace"],
        "pending_order": result["pending"],
        "provider": result["provider"],
        "usage": result["usage"],
    }


@router.get("/chats")
async def chats(me: User, request: Request):
    found = request.app.state.db.conversations.find(
        {"user_id": me["user_id"]}, {"title": 1}
    ).sort("updated_at", -1)
    return [{"id": c["_id"], "title": c.get("title", "Chat")} for c in await found.to_list(30)]


@router.get("/chats/{conversation_id}")
async def one_chat(conversation_id: str, me: User, request: Request):
    found = await load(request.app.state.db, conversation_id, me["user_id"])
    turns = [
        {"role": "user" if m["role"] == "user" else "genie", "text": m["content"]}
        for m in found["messages"]
        if m["role"] != "tool" and m.get("content") and not m.get("tool_calls")
    ]
    return {"turns": turns, "pending_order": found["pending"]}


async def placed_order(s: Settings, me: dict, confirmation_id: str) -> dict | None:
    """Ask the Commerce API directly. If it cannot answer, never claim the order failed."""
    try:
        async with httpx.AsyncClient(base_url=s.commerce_api_url, timeout=10) as http:
            res = await http.post(
                "/api/v1/orders/lookup",
                json={"confirmation_id": confirmation_id},
                headers={
                    "authorization": me["authorization"],
                    "x-correlation-id": correlation_id.get(),
                },
            )
        if res.status_code == 404:
            return None
        return res.raise_for_status().json()
    except httpx.HTTPError:
        raise HTTPException(
            503, "I could not verify whether the order was placed. Check Orders before retrying"
        ) from None


@router.post("/chat/{conversation_id}/confirm")
async def confirm(conversation_id: str, body: Confirm, me: User, request: Request, s: Config):
    """The only path to place_order, called when the user presses Confirm."""
    db = request.app.state.db
    old = await load(db, conversation_id, me["user_id"])
    pending = old["pending"]
    if not pending or pending["confirmation_id"] != body.confirmation_id:
        raise HTTPException(409, "That preview is no longer current")
    try:
        async with tool_session(s, me["authorization"]) as (call, _):
            ok, data = await call("place_order", {"confirmation_id": body.confirmation_id})
    except Exception:
        log.warning("place_order reply lost", exc_info=True)
        ok, data = False, "the ordering service did not reply"
    if not ok and (order := await placed_order(s, me, body.confirmation_id)):
        ok, data = True, order  # it was placed; only the reply was lost
    follow_up = None
    if ok and data.get("requires_additional_confirmation"):
        follow_up = pending | data
        note = "This is a high-value order. Press Confirm again to place it."
    elif ok:
        note = f"Order {data['order_id']} has been placed."
    else:
        note = f"The order was not placed: {data}"
    await db.conversations.update_one(
        {"_id": conversation_id, "version": old["version"]},
        {
            "$set": {"pending": follow_up, "version": old["version"] + 1},
            "$push": {"messages": {"role": "assistant", "content": note}},
        },
    )
    if not ok:
        raise HTTPException(409, note)
    return {"reply": note, "order": None if follow_up else data, "pending_order": follow_up}
