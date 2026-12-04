"""Fixed-window rate limiting.

In-memory by default (single instance). If REDIS_URL is set, counts are shared
in Redis so several API instances enforce one limit.
"""

from __future__ import annotations

import time
from collections import defaultdict
from collections.abc import Callable

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class _MemoryCounter:
    def __init__(self) -> None:
        self._hits: dict[str, tuple[int, int]] = defaultdict(lambda: (0, 0))

    async def hit(self, key: str, window: int) -> int:
        bucket = int(time.time() // window)
        b, n = self._hits[key]
        n = n + 1 if b == bucket else 1
        self._hits[key] = (bucket, n)
        return n

    def reset(self) -> None:
        self._hits.clear()


class _RedisCounter:
    def __init__(self, url: str) -> None:
        import redis.asyncio as redis  # optional dependency

        self._r = redis.from_url(url)

    async def hit(self, key: str, window: int) -> int:
        bucket = int(time.time() // window)
        k = f"rl:{key}:{bucket}"
        n = await self._r.incr(k)
        if n == 1:
            await self._r.expire(k, window)
        return int(n)


_settings = get_settings()
counter: _MemoryCounter | _RedisCounter = _RedisCounter(_settings.redis_url) if _settings.redis_url else _MemoryCounter()


def client_key(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for")
    return (fwd.split(",")[0].strip() if fwd else None) or (request.client.host if request.client else "unknown")


def rate_limit(scope: str, per_minute: Callable[[], int]) -> Callable:
    async def dependency(request: Request) -> None:
        if get_settings().app_env == "test" and not request.headers.get("x-test-rate-limit"):
            return
        n = await counter.hit(f"{scope}:{client_key(request)}", 60)
        if n > per_minute():
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please wait a minute.")

    return dependency


auth_limit = rate_limit("auth", lambda: get_settings().rate_limit_auth_per_minute)
upload_limit = rate_limit("upload", lambda: get_settings().rate_limit_upload_per_minute)
default_limit = rate_limit("default", lambda: get_settings().rate_limit_default_per_minute)
