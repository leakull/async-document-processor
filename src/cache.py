import json

import redis.asyncio as aioredis

from src.config import settings
from src.monitoring.metrics import CACHE_HITS, CACHE_MISSES


class RedisCache:
    def __init__(self):
        self._prefix = "cache:"
        self._client = None

    async def _get_client(self):
        if self._client is None:
            self._client = aioredis.from_url(settings.REDIS_URL)
        return self._client

    async def get(self, key: str) -> str | None:
        client = await self._get_client()
        try:
            result = await client.get(f"{self._prefix}{key}")
            if result:
                CACHE_HITS.labels(cache_type="redis").inc()
            else:
                CACHE_MISSES.labels(cache_type="redis").inc()
            return result
        except Exception:
            CACHE_MISSES.labels(cache_type="redis").inc()
            return None

    async def set(self, key: str, value: str, ttl: int = 300) -> None:
        client = await self._get_client()
        try:
            await client.setex(f"{self._prefix}{key}", ttl, value)
        except Exception:
            pass

    async def delete(self, key: str) -> None:
        client = await self._get_client()
        try:
            await client.delete(f"{self._prefix}{key}")
        except Exception:
            pass

    async def delete_pattern(self, pattern: str) -> None:
        client = await self._get_client()
        try:
            keys = []
            async for key in client.scan_iter(f"{self._prefix}{pattern}"):
                keys.append(key)
            if keys:
                await client.delete(*keys)
        except Exception:
            pass


cache = RedisCache()
