"""Lazy Redis client shared by readiness, rate limiting, and cost tracking."""

import redis

from app.config import settings


r = redis.Redis.from_url(
    settings.redis_url,
    decode_responses=True,
    socket_connect_timeout=1,
    socket_timeout=2,
    health_check_interval=30,
)


def redis_healthy() -> bool:
    """Ping Redis on demand so the application can start while Redis is down."""
    try:
        return r.ping() is True
    except redis.RedisError:
        return False
