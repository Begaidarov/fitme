"""Fixed-window rate limits in Redis. IPs are hashed — raw addresses are never stored."""

import hashlib
from datetime import UTC, datetime

from fastapi import HTTPException, Request
from redis.asyncio import Redis


def client_ip(request: Request, trust_proxy: bool) -> str:
    if trust_proxy:
        forwarded = request.headers.get("x-forwarded-for")
        if forwarded:
            return forwarded.split(",")[0].strip()
        real = request.headers.get("x-real-ip")
        if real:
            return real.strip()
    return request.client.host if request.client else "unknown"


def ip_key(ip: str, salt: str) -> str:
    return hashlib.sha256(f"{salt}:{ip}".encode()).hexdigest()[:24]


async def hit(redis: Redis, bucket: str, ident: str, limit: int, window_seconds: int) -> int:
    """Count one request; raise 429 when the limit for the current window is exceeded."""
    window = int(datetime.now(UTC).timestamp()) // window_seconds
    key = f"rl:{bucket}:{ident}:{window}"
    count = await redis.incr(key)
    if count == 1:
        await redis.expire(key, window_seconds)
    if count > limit:
        raise HTTPException(
            status_code=429,
            detail="Слишком много запросов. Попробуйте позже.",
        )
    return count
