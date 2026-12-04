"""Fixed-window rate limiting. Uses Redis when configured, else process memory."""

import time
from functools import lru_cache
from threading import Lock

import redis
from fastapi import HTTPException

from app.core.config import get_settings

_memory: dict[str, int] = {}
_lock = Lock()


@lru_cache
def _client(url: str) -> redis.Redis:
    return redis.Redis.from_url(url)


def limit(key: str, maximum: int, window_seconds: int = 60) -> None:
    bucket = f"rate:{key}:{int(time.time() // window_seconds)}"
    url = get_settings().redis_url
    if url:
        client = _client(url)
        count = int(client.incr(bucket))  # type: ignore[arg-type,unused-ignore]
        if count == 1:
            client.expire(bucket, window_seconds)
    else:
        with _lock:
            if len(_memory) > 10_000:
                _memory.clear()
            count = _memory[bucket] = _memory.get(bucket, 0) + 1
    if count > maximum:
        raise HTTPException(429, "too many requests; wait a minute and try again")


def reset() -> None:
    _memory.clear()
