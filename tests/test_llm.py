import asyncio
import json

import httpx
import pytest
from twiggy_common.config import Settings
from twiggy_common.llm import LLMError, Provider, Router, adapt, classify, configured

PROVIDERS = [Provider(n, "m", "k") for n in ("openai", "gemini", "groq")]
OK = {"choices": [{"message": {"content": "hi"}}], "usage": {"prompt_tokens": 3}}
HOSTS = {"api.openai.com": "openai", "api.groq.com": "groq"}


def run(replies: dict, retries=1):
    """replies maps a provider to an HTTP status or a response body."""
    seen = []

    def handle(request):
        name = HOSTS.get(request.url.host, "gemini")
        seen.append(name)
        reply = replies.get(name, OK)
        if reply == "timeout":
            raise httpx.ReadTimeout("slow")
        return httpx.Response(reply) if isinstance(reply, int) else httpx.Response(200, json=reply)

    async def no_sleep(_):
        pass

    s = Settings(_env_file=None, llm_max_retries=retries)
    router = Router(PROVIDERS, s, httpx.MockTransport(handle), no_sleep)
    return router, seen, lambda: asyncio.run(router.complete([{"role": "user", "content": "x"}]))


@pytest.mark.parametrize("failure", [429, 503, "timeout", {"choices": []}])
def test_transient_failures_retry_then_fall_back(failure):
    _, seen, call = run({"openai": failure})
    result = call()
    assert seen == ["openai", "openai", "gemini"]
    assert result.provider == "gemini" and len(result.failures) == 2


@pytest.mark.parametrize("status", [400, 401])
def test_permanent_failures_are_not_retried(status):
    _, seen, call = run({"openai": status})
    assert call().provider == "gemini"
    assert seen == ["openai", "gemini"]


def test_all_failing_raises():
    _, _, call = run({"openai": 500, "gemini": 500, "groq": 500}, retries=0)
    with pytest.raises(LLMError, match="all_providers_failed"):
        call()


def test_circuit_opens_after_repeated_failures():
    _, seen, call = run({"openai": 503}, retries=0)
    for _ in range(4):
        call()
    assert seen.count("openai") == 3


def test_history_is_adapted_per_provider():
    signed = {"google": {"thought_signature": "abc"}}
    call = {"id": "1", "function": {"name": "f", "arguments": "{}"}}
    history = [{"role": "assistant", "tool_calls": [call | {"extra_content": signed}]}]
    assert "extra_content" not in adapt(history, "openai")[0]["tool_calls"][0]
    assert adapt(history, "gemini")[0]["tool_calls"][0]["extra_content"] == signed
    unsigned = adapt([{"role": "assistant", "tool_calls": [call]}], "gemini")
    assert "skip_thought" in json.dumps(unsigned)


def test_unconfigured_providers_are_skipped():
    s = Settings(_env_file=None, groq_api_key="k", groq_model="m", openai_api_key="k")
    assert [p.name for p in configured(s)] == ["groq"]
    assert "secret" not in repr(Provider("groq", "m", "secret"))


def test_streamed_reply_is_reassembled():
    part = {"index": 0, "id": "c1", "function": {"name": "f", "arguments": '{"a":'}}
    chunks = [
        {"choices": [{"delta": {"content": "Hi"}}]},
        {"choices": [{"delta": {"tool_calls": [part]}}]},
        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": "1}"}}]}}]},
    ]
    sse = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    transport = httpx.MockTransport(lambda _: httpx.Response(200, text=sse))
    router = Router(PROVIDERS[:1], Settings(_env_file=None), transport)
    seen: list = []
    result = asyncio.run(router.complete([], on_text=seen.append))
    assert seen == ["Hi"]
    assert result.message["tool_calls"][0]["function"]["arguments"] == '{"a":1}'


def test_provider_error_message_is_kept_without_the_key():
    body = {"error": {"message": "Request too large for sk-secret"}}
    err = classify(httpx.Response(413, json=body), "sk-secret")
    assert "Request too large" in str(err) and "sk-secret" not in str(err)


@pytest.mark.parametrize("model,tools,expected", [
    ("gpt-6-luna", [{"type": "function"}], "none"),
    ("gpt-6-luna", None, None),
    ("gpt-4.1", [{"type": "function"}], None),
])
def test_reasoning_is_disabled_only_where_tools_require_it(model, tools, expected):
    sent: list = []

    def handle(request):
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=OK)

    provider = [Provider("openai", model, "k")]
    router = Router(provider, Settings(_env_file=None), httpx.MockTransport(handle))
    asyncio.run(router.complete([], tools))
    assert sent[0].get("reasoning_effort") == expected
