"""Result cache: same input + prompt version + model → same answer."""

import hashlib
import json
from typing import Any

from redis.asyncio import Redis


def input_hash(payload: dict[str, Any], prompt_version_id: int, model: str) -> str:
    blob = json.dumps(
        {"input": payload, "prompt": prompt_version_id, "model": model},
        sort_keys=True,
        ensure_ascii=False,
        default=str,
    )
    return hashlib.sha256(blob.encode()).hexdigest()


async def get_cached(redis: Redis, key: str) -> dict[str, Any] | None:
    raw = await redis.get(f"fitcache:{key}")
    if not raw:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return None


async def set_cached(redis: Redis, key: str, value: dict[str, Any], ttl: int) -> None:
    if ttl <= 0:
        return
    await redis.set(f"fitcache:{key}", json.dumps(value, ensure_ascii=False), ex=ttl)
