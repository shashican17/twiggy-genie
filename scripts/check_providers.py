"""Live check: each configured provider must call a tool and then use its result. Costs tokens."""
import asyncio

from twiggy_common.config import get_settings
from twiggy_common.llm import LLMError, Router, configured

TOOL = {
    "type": "function",
    "function": {
        "name": "get_price",
        "description": "Price of a dish in rupees",
        "parameters": {
            "type": "object",
            "properties": {"dish": {"type": "string"}},
            "required": ["dish"],
        },
    },
}


async def main() -> None:
    s = get_settings()
    providers = configured(s)
    if not providers:
        raise SystemExit("No provider has both an API key and a model in .env")
    for p in providers:
        router = Router([p], s)
        history = [{"role": "user", "content": "Use the tool to find the price of a dosa."}]
        try:
            first = (await router.complete(history, [TOOL])).message
            if not first.get("tool_calls"):
                print(f"{p.name}: FAIL (did not call the tool)")
                continue
            history.append(first)
            history += [
                {"role": "tool", "tool_call_id": c["id"], "content": '{"price": 90}'}
                for c in first["tool_calls"]
            ]
            last = await router.complete(history, [TOOL], on_text=lambda _: None)
            print(f"{p.name} ({p.model}): OK, {last.input_tokens} in / {last.output_tokens} out")
        except LLMError as err:
            print(f"{p.name} ({p.model}): FAIL {err}")


if __name__ == "__main__":
    asyncio.run(main())
