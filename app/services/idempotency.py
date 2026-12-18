from typing import Any
import fakeredis
import fakeredis.aioredis
import redis
import redis.asyncio as aioredis

from app.core.config import get_settings

_async_fake_redis: aioredis.Redis | None = None
_sync_fake_redis: redis.Redis | None = None


def get_async_redis() -> aioredis.Redis:
    global _async_fake_redis
    settings = get_settings()
    if settings.REDIS_URL.startswith("memory://"):
        if _async_fake_redis is None:
            _async_fake_redis = fakeredis.aioredis.FakeRedis(decode_responses=True)
        return _async_fake_redis
    return aioredis.from_url(settings.REDIS_URL, decode_responses=True)


def get_sync_redis() -> redis.Redis:
    global _sync_fake_redis
    settings = get_settings()
    if settings.REDIS_URL.startswith("memory://"):
        if _sync_fake_redis is None:
            _sync_fake_redis = fakeredis.FakeRedis(decode_responses=True)
        return _sync_fake_redis
    return redis.from_url(settings.REDIS_URL, decode_responses=True)


async def acquire_idempotency_key(key: str, ttl_seconds: int = 86400) -> bool:
    """Layer-1 fast-path idempotency via Redis SET NX EX."""
    r = get_async_redis()
    try:
        res = await r.set(f"idem:{key}", "1", nx=True, ex=ttl_seconds)
        return bool(res)
    except Exception:
        # Fail-open to DB UNIQUE constraint if Redis is temporarily unavailable
        return True


async def flush_idempotency_cache() -> None:
    r = get_async_redis()
    try:
        await r.flushdb()
    except Exception:
        pass


async def get_erp_fail_rate() -> float:
    r = get_async_redis()
    settings = get_settings()
    try:
        val = await r.get("demo:erp_fail_rate")
        if val is not None:
            return float(val)
    except Exception:
        pass
    return settings.MOCK_ERP_FAIL_RATE


def get_erp_fail_rate_sync() -> float:
    r = get_sync_redis()
    settings = get_settings()
    try:
        val = r.get("demo:erp_fail_rate")
        if val is not None:
            return float(val)
    except Exception:
        pass
    return settings.MOCK_ERP_FAIL_RATE


async def set_erp_fail_rate(rate: float) -> Any:
    r = get_async_redis()
    await r.set("demo:erp_fail_rate", str(rate))
    return rate
