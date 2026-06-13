import uuid
from unittest.mock import patch, AsyncMock, MagicMock

import pytest

from src.cache import RedisCache, cache

pytestmark = pytest.mark.asyncio


async def mock_scan_iter(pattern):
    yield b"cache:doc:1"
    yield b"cache:doc:2"


@patch("src.cache.aioredis.from_url")
async def test_cache_set_and_get(mock_from_url):
    mock_client = MagicMock()
    mock_client.setex = AsyncMock()
    mock_client.get = AsyncMock(return_value=b'{"key": "value"}')
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    test_cache = RedisCache()
    await test_cache.set("test:key", '{"key": "value"}', ttl=60)
    result = await test_cache.get("test:key")

    mock_client.setex.assert_called_once()
    assert result is not None


@patch("src.cache.aioredis.from_url")
async def test_cache_delete(mock_from_url):
    mock_client = MagicMock()
    mock_client.delete = AsyncMock()
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    test_cache = RedisCache()
    await test_cache.delete("test:key")
    mock_client.delete.assert_called_once()


@patch("src.cache.aioredis.from_url")
async def test_cache_delete_pattern(mock_from_url):
    mock_client = MagicMock()
    mock_client.scan_iter = mock_scan_iter
    mock_client.delete = AsyncMock()
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    test_cache = RedisCache()
    await test_cache.delete_pattern("doc:*")
    assert mock_client.delete.call_count == 1


@patch("src.cache.aioredis.from_url")
async def test_cache_get_returns_none_on_error(mock_from_url):
    mock_client = MagicMock()
    mock_client.get = AsyncMock(side_effect=Exception("Redis error"))
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    test_cache = RedisCache()
    result = await test_cache.get("test:key")
    assert result is None


@patch("src.cache.aioredis.from_url")
async def test_cache_set_handles_error(mock_from_url):
    mock_client = MagicMock()
    mock_client.setex = AsyncMock(side_effect=Exception("Redis error"))
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    test_cache = RedisCache()
    await test_cache.set("test:key", "value", ttl=60)
