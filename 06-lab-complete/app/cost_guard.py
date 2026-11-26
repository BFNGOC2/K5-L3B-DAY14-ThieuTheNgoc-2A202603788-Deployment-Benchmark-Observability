"""Daily LLM cost guard stored in Redis."""

from datetime import datetime, timezone

import redis
from fastapi import HTTPException

from app.config import settings
from app.redis_client import r


PRICE_INPUT_PER_1K = 0.00015
PRICE_OUTPUT_PER_1K = 0.0006
_TTL_SECONDS = 2 * 24 * 60 * 60


def _daily_key() -> str:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    return f"llm-cost:{day}"


def check_budget() -> None:
    """Reject requests once today's shared spend has reached the configured cap."""
    try:
        current = float(r.get(_daily_key()) or 0.0)
    except (redis.RedisError, TypeError, ValueError) as exc:
        raise HTTPException(status_code=503, detail="Cost guard is unavailable") from exc
    if current >= settings.daily_budget_usd:
        raise HTTPException(status_code=402, detail="Daily budget exceeded")


def record_cost(input_tokens: int, output_tokens: int) -> float:
    """Record token-based cost and return the cost for this request."""
    cost = (
        max(0, input_tokens) / 1000 * PRICE_INPUT_PER_1K
        + max(0, output_tokens) / 1000 * PRICE_OUTPUT_PER_1K
    )
    key = _daily_key()
    try:
        pipe = r.pipeline(transaction=True)
        pipe.incrbyfloat(key, cost)
        pipe.expire(key, _TTL_SECONDS)
        pipe.execute()
    except redis.RedisError as exc:
        raise HTTPException(status_code=503, detail="Cost tracking is unavailable") from exc
    return round(cost, 8)
