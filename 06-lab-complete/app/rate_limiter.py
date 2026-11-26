"""Redis-backed sliding-window rate limiter shared across workers."""

import hashlib
import math
import time
import uuid

import redis
from fastapi import HTTPException

from app.config import settings
from app.redis_client import r


_CHECK_AND_ADD = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
redis.call('ZREMRANGEBYSCORE', key, '-inf', now - window)
local count = tonumber(redis.call('ZCARD', key))
if count >= limit then
  local first = redis.call('ZRANGE', key, 0, 0, 'WITHSCORES')
  local retry = math.ceil((tonumber(first[2]) + window - now) / 1000)
  return {0, math.max(retry, 1)}
end
redis.call('ZADD', key, now, ARGV[4])
redis.call('EXPIRE', key, math.ceil(window / 1000) + 1)
return {1, limit - count - 1}
"""


def check_rate_limit(api_key: str) -> None:
    """Allow at most RATE_LIMIT_PER_MINUTE requests in a rolling 60 seconds."""
    now_ms = int(time.time() * 1000)
    window_ms = 60_000
    key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
    redis_key = f"rate-limit:{key_hash}"
    try:
        allowed, value = r.eval(
            _CHECK_AND_ADD,
            1,
            redis_key,
            now_ms,
            window_ms,
            settings.rate_limit_per_minute,
            f"{now_ms}:{uuid.uuid4().hex}",
        )
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Rate limiting is unavailable") from exc

    if int(allowed) == 0:
        retry_after = max(1, int(value))
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded",
            headers={"Retry-After": str(retry_after)},
        )
