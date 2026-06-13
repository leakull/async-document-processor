import time

import redis.asyncio as aioredis
from fastapi import HTTPException, Request

from src.config import settings


class RateLimiter:
    def __init__(self, requests_per_minute: int = None):
        self._limit = requests_per_minute or settings.RATE_LIMIT_PER_MINUTE
        self._window = 60

    async def _get_client(self):
        return aioredis.from_url(settings.REDIS_URL)

    async def is_allowed(self, key: str) -> bool:
        client = await self._get_client()
        try:
            now = time.time()
            window_start = now - self._window

            pipe = client.pipeline()
            pipe.zremrangebyscore(key, 0, window_start)
            pipe.zadd(key, {str(now): now})
            pipe.zcard(key)
            pipe.expire(key, self._window)
            results = await pipe.execute()

            request_count = results[2]
            return request_count <= self._limit
        finally:
            await client.aclose()


rate_limiter = RateLimiter()


async def check_rate_limit(request: Request):
    client_id = request.client.host if request.client else "unknown"
    key = f"rate_limit:ip:{client_id}"

    if not await rate_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(rate_limiter._window)},
        )


async def check_user_rate_limit(user_id: str):
    key = f"rate_limit:user:{user_id}"

    if not await rate_limiter.is_allowed(key):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Try again later.",
            headers={"Retry-After": str(rate_limiter._window)},
        )
