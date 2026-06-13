import json

import redis.asyncio as aioredis

from src.config import settings


async def publish_status(document_id: str, status: str, message: str = ""):
    client = aioredis.from_url(settings.REDIS_URL)
    try:
        channel = f"document:{document_id}"
        data = json.dumps({"status": status, "message": message})
        await client.publish(channel, data)
    finally:
        await client.aclose()
