"""Fixed one-minute window per key. In memory, so each instance counts separately."""
import time

from fastapi import HTTPException

_counts: dict[str, int] = {}
_window = 0


def allow(key: str, limit: int, now: float | None = None) -> bool:
    global _window
    window = int((now if now is not None else time.time()) // 60)
    if window != _window:
        _window = window
        _counts.clear()
    _counts[key] = _counts.get(key, 0) + 1
    return _counts[key] <= limit


def enforce(key: str, limit: int) -> None:
    if not allow(key, limit):
        raise HTTPException(429, "Too many requests. Try again in a minute")
