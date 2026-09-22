"""A small in-process rate limiter for the endpoints strangers can reach.

Per worker and in memory: enough to stop scripted sign-up, login guessing and
mail floods from one machine. A multi-instance deployment would need a shared
store (Redis) — this deliberately doesn't pretend to be that.
"""

import time
from collections import defaultdict

from fastapi import HTTPException, Request, status

_hits: dict[str, list[float]] = defaultdict(list)


def rate_limit(name: str, limit: int, window_seconds: int):
    """Dependency allowing `limit` requests per caller IP per window."""

    async def dependency(request: Request) -> None:
        caller = request.client.host if request.client else "unknown"
        key = f"{name}:{caller}"
        now = time.monotonic()
        cutoff = now - window_seconds

        recent = [hit for hit in _hits[key] if hit > cutoff]
        if len(recent) >= limit:
            retry_after = int(recent[0] + window_seconds - now) + 1
            _hits[key] = recent
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many attempts. Please wait a moment and try again.",
                headers={"Retry-After": str(retry_after)},
            )

        recent.append(now)
        _hits[key] = recent

    return dependency


def reset() -> None:
    """Forget every counter (used by tests)."""
    _hits.clear()
