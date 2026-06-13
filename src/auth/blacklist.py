import redis.asyncio as aioredis

from src.config import settings


class TokenBlacklist:
    def __init__(self):
        self._prefix = "blacklist:token:"

    async def _get_client(self):
        return aioredis.from_url(settings.REDIS_URL)

    async def add(self, jti: str, expires_in_seconds: int) -> None:
        client = await self._get_client()
        try:
            await client.setex(f"{self._prefix}{jti}", expires_in_seconds, "1")
        finally:
            await client.aclose()

    async def is_blacklisted(self, jti: str) -> bool:
        client = await self._get_client()
        try:
            result = await client.get(f"{self._prefix}{jti}")
            return result is not None
        finally:
            await client.aclose()


token_blacklist = TokenBlacklist()
