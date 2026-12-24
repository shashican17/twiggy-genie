"""One tool-calling interface over OpenAI, Gemini and Groq, with retries and fallback.

All three expose OpenAI-compatible chat completions, so that message format is the shared one.
"""
import asyncio
import hashlib
import json
import logging
import random
import time
from dataclasses import dataclass, field

import httpx

from .config import Settings

log = logging.getLogger("twiggy")
BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai",
    "groq": "https://api.groq.com/openai/v1",
}
RETRYABLE = {"rate_limit", "timeout", "unavailable", "bad_response"}
MAX_WAIT = 5.0
# OpenAI models that accept function tools on Chat Completions only without reasoning.
NO_REASONING_WITH_TOOLS = ("gpt-5.4", "gpt-5.5", "gpt-5.6", "gpt-6-luna", "gpt-6-sol")
BREAK_AFTER, COOL_DOWN = 3, 60.0


@dataclass
class Provider:
    name: str
    model: str
    api_key: str = field(repr=False)


class LLMError(Exception):
    def __init__(self, kind: str, message: str, retry_after: float | None = None):
        super().__init__(f"{kind}: {message}")
        self.kind, self.retry_after = kind, retry_after


@dataclass
class Completion:
    provider: str
    model: str
    message: dict
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
    failures: list[str]


def configured(s: Settings) -> list[Provider]:
    """Providers in priority order, skipping any without both a key and a model."""
    order = dict.fromkeys([s.primary_provider, s.secondary_provider, s.tertiary_provider])
    found = (
        Provider(n, getattr(s, f"{n}_model"), getattr(s, f"{n}_api_key").get_secret_value())
        for n in order
    )
    return [p for p in found if p.api_key and p.model]


def adapt(messages: list[dict], provider: str) -> list[dict]:
    """Make tool history from any provider acceptable to the next one."""
    out = []
    for message in messages:
        message = dict(message)
        if calls := message.get("tool_calls"):
            calls = [dict(c) for c in calls]
            if provider != "gemini":
                for call in calls:
                    call.pop("extra_content", None)
            elif not calls[0].get("extra_content"):
                # Gemini 3 rejects unsigned history; this is Google's documented placeholder.
                calls[0]["extra_content"] = {
                    "google": {"thought_signature": "skip_thought_signature_validator"}
                }
            message["tool_calls"] = calls
        out.append(message)
    return out


def parse(body: dict) -> dict:
    """Validate the reply, and give tool calls IDs that every provider accepts."""
    try:
        raw = body["choices"][0]["message"]
        message = {"role": "assistant", "content": raw.get("content")}
        calls = []
        for i, call in enumerate(raw.get("tool_calls") or []):
            if not isinstance(json.loads(call["function"]["arguments"] or "{}"), dict):
                raise TypeError("arguments are not an object")
            given = call.get("id") or ""
            if not given or len(given) > 40:
                seed = f"{given}{i}{time.time_ns()}".encode()
                given = "call_" + hashlib.sha256(seed).hexdigest()[:24]
            calls.append(call | {"id": given, "type": "function"})
        if calls:
            message["tool_calls"] = calls
        elif not message["content"]:
            raise ValueError("empty reply")
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise LLMError("bad_response", type(exc).__name__) from None
    return message


def reason(res: httpx.Response, secret: str) -> str:
    """The provider's own explanation, shortened and with the key removed."""
    try:
        body = res.json()
        body = body[0] if isinstance(body, list) else body
        text = str(body["error"]["message"])
    except (ValueError, KeyError, IndexError, TypeError):
        return ""
    if secret:
        text = text.replace(secret, "[key]")
    return " " + text[:300]


def classify(res: httpx.Response, secret: str = "") -> LLMError:
    code = res.status_code
    kind = {401: "auth", 403: "auth", 408: "timeout", 429: "rate_limit"}.get(code)
    kind = kind or ("unavailable" if code >= 500 else "invalid_request")
    try:
        retry_after = float(res.headers.get("retry-after", ""))
    except ValueError:
        retry_after = None
    return LLMError(kind, f"HTTP {code}{reason(res, secret)}", retry_after)


async def assemble(lines, on_text) -> dict:
    """Rebuild a normal completion body from a streamed one, forwarding text as it arrives."""
    text, calls, usage, finished = "", [], None, False
    async for line in lines:
        if not line.startswith("data:"):
            continue
        data = line[5:].strip()
        if data == "[DONE]":
            finished = True
            break
        chunk = json.loads(data)
        usage = chunk.get("usage") or usage
        for choice in chunk.get("choices") or []:
            finished = finished or bool(choice.get("finish_reason"))
            delta = choice.get("delta") or {}
            if piece := delta.get("content"):
                text += piece
                on_text(piece)
            for part in delta.get("tool_calls") or []:
                index, given = part.get("index"), part.get("id")
                current = next((c for c in calls if c["index"] == index), None) if calls else None
                if current is None or (given and current["id"] and given != current["id"]):
                    current = {"index": index, "id": "", "function": {"name": "", "arguments": ""}}
                    calls.append(current)
                current["id"] = given or current["id"]
                for key in ("name", "arguments"):
                    current["function"][key] += (part.get("function") or {}).get(key) or ""
                if part.get("extra_content"):
                    current["extra_content"] = part["extra_content"]
    if not finished:
        raise LLMError("bad_response", "stream ended early")
    for call in calls:
        call.pop("index")
    return {"choices": [{"message": {"content": text, "tool_calls": calls}}], "usage": usage}


class Router:
    def __init__(self, providers, s: Settings, transport=None, sleep=asyncio.sleep):
        self.providers, self.s = providers, s
        self.transport, self.sleep = transport, sleep
        self.strikes: dict[str, int] = {}
        self.open_until: dict[str, float] = {}

    async def _once(self, http, p: Provider, messages, tools, on_text=None) -> dict:
        payload = {"model": p.model, "messages": adapt(messages, p.name)}
        if tools:
            payload["tools"] = tools
            if p.name == "openai" and p.model.startswith(NO_REASONING_WITH_TOOLS):
                payload["reasoning_effort"] = "none"
        url = f"{BASE_URLS[p.name]}/chat/completions"
        headers = {"authorization": f"Bearer {p.api_key}"}
        try:
            if on_text:
                payload |= {"stream": True, "stream_options": {"include_usage": True}}
                async with http.stream("POST", url, json=payload, headers=headers) as res:
                    if res.is_error:
                        await res.aread()
                        raise classify(res, p.api_key)
                    return await assemble(res.aiter_lines(), on_text)
            res = await http.post(url, json=payload, headers=headers)
            if res.is_error:
                raise classify(res, p.api_key)
            return res.json()
        except httpx.TimeoutException:
            raise LLMError("timeout", "request timed out") from None
        except httpx.HTTPError as exc:
            raise LLMError("unavailable", type(exc).__name__) from None
        except ValueError:
            raise LLMError("bad_response", "not JSON") from None

    async def complete(
        self, messages: list[dict], tools: list[dict] | None = None, on_text=None
    ) -> Completion:
        """on_text receives streamed pieces, and None when a failed attempt must be discarded."""
        if not self.providers:
            raise LLMError("not_configured", "set an API key and model for at least one provider")
        now = time.monotonic()
        healthy = [p for p in self.providers if self.open_until.get(p.name, 0) <= now]
        failures: list[str] = []
        async with httpx.AsyncClient(
            timeout=self.s.llm_timeout_seconds, transport=self.transport
        ) as http:
            for p in healthy or self.providers:
                for attempt in range(self.s.llm_max_retries + 1):
                    start = time.monotonic()
                    try:
                        body = await self._once(http, p, messages, tools, on_text)
                        message = parse(body)
                    except LLMError as err:
                        if on_text:
                            on_text(None)
                        failures.append(f"{p.name}: {err}")
                        log.warning("llm call failed: %s", failures[-1])
                        wait = err.retry_after or 0.5 * 2**attempt + random.random() / 4
                        final = attempt == self.s.llm_max_retries
                        if final or err.kind not in RETRYABLE or wait > MAX_WAIT:
                            break
                        await self.sleep(wait)
                        continue
                    self.strikes[p.name] = 0
                    usage = body.get("usage") or {}
                    return Completion(
                        p.name,
                        p.model,
                        message,
                        usage.get("prompt_tokens"),
                        usage.get("completion_tokens"),
                        int((time.monotonic() - start) * 1000),
                        failures,
                    )
                self.strikes[p.name] = self.strikes.get(p.name, 0) + 1
                if self.strikes[p.name] >= BREAK_AFTER:
                    self.open_until[p.name] = time.monotonic() + COOL_DOWN
        raise LLMError("all_providers_failed", "; ".join(failures))
