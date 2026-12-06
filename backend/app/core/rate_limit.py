"""Fixed-window rate limiter for API abuse protection (login, register, webhooks).

In-memory per process by default; uses Redis (shared across replicas) when REDIS_URL is set.
"""

import threading
import time
from collections import defaultdict

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class _MemoryLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, tuple[float, int]] = defaultdict(lambda: (0.0, 0))
        self._lock = threading.Lock()

    def hit(self, key: str, limit: int, window: int) -> bool:
        now = time.time()
        with self._lock:
            start, count = self._hits[key]
            if now - start >= window:
                start, count = now, 0
            count += 1
            self._hits[key] = (start, count)
            if len(self._hits) > 50_000:  # bound memory
                self._hits.clear()
            return count <= limit


class _RedisLimiter:
    def __init__(self, url: str) -> None:
        import redis

        self.r = redis.Redis.from_url(url)

    def hit(self, key: str, limit: int, window: int) -> bool:
        bucket = f"rl:{key}:{int(time.time() // window)}"
        pipe = self.r.pipeline()
        pipe.incr(bucket)
        pipe.expire(bucket, window)
        count = pipe.execute()[0]
        return int(count) <= limit


_limiter: _MemoryLimiter | _RedisLimiter | None = None


def _get() -> _MemoryLimiter | _RedisLimiter:
    global _limiter
    if _limiter is None:
        url = get_settings().redis_url
        _limiter = _RedisLimiter(url) if url else _MemoryLimiter()
    return _limiter


def reset() -> None:
    global _limiter
    _limiter = None


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def rate_limit(name: str, limit: int, window: int = 60):
    """FastAPI dependency factory: `Depends(rate_limit("login", 10, 60))`."""

    def dep(request: Request) -> None:
        if get_settings().environment == "test":
            return
        if not _get().hit(f"{name}:{client_ip(request)}", limit, window):
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests. Please slow down.")

    return dep
