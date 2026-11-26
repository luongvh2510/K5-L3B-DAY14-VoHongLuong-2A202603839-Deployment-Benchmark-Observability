"""
Rate limiting — sliding window 60 giây, lưu trong Redis.

Mỗi API key có một sorted set: member = một request, score = thời điểm (ms).
Các bước ZREMRANGEBYSCORE → ZCARD → ZADD → EXPIRE chạy trong một Lua script
nên atomic: nhiều worker / instance cùng đếm trên một bộ đếm, và state vẫn còn
sau khi restart agent.
"""
import hashlib
import math
import uuid

import redis
from fastapi import HTTPException

from app.config import settings
from app.redis_client import r

WINDOW_SECONDS = 60

_SLIDING_WINDOW = r.register_script("""
local t = redis.call('TIME')
local now = t[1] * 1000 + math.floor(t[2] / 1000)
local window = tonumber(ARGV[1]) * 1000
local limit = tonumber(ARGV[2])

redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now - window)
local count = redis.call('ZCARD', KEYS[1])
if count >= limit then
    local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
    return {0, tonumber(oldest[2]) + window - now}
end
redis.call('ZADD', KEYS[1], now, now .. '-' .. ARGV[3])
redis.call('EXPIRE', KEYS[1], ARGV[1])
return {1, 0}
""")


def check_rate_limit(key: str) -> None:
    """Vượt RATE_LIMIT_PER_MINUTE → HTTP 429 kèm Retry-After. Redis lỗi → 503."""
    # Băm API key để không lưu key thật trong Redis
    redis_key = "ratelimit:" + hashlib.sha256(key.encode()).hexdigest()[:32]
    try:
        allowed, wait_ms = _SLIDING_WINDOW(
            keys=[redis_key],
            args=[WINDOW_SECONDS, settings.rate_limit_per_minute, uuid.uuid4().hex],
        )
    except redis.RedisError:
        raise HTTPException(status_code=503, detail="Rate limiter unavailable")

    if not allowed:
        retry_after = max(1, math.ceil(wait_ms / 1000))
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded: {settings.rate_limit_per_minute} requests/minute",
            headers={"Retry-After": str(retry_after)},
        )
