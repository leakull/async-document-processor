import io
import time
from unittest.mock import patch, AsyncMock, MagicMock

import pytest

from src.documents.exceptions import FileTooLargeException, RateLimitExceededException
from src.documents.validators import validate_file_size
from src.documents.rate_limiter import RateLimiter, check_rate_limit

pytestmark = pytest.mark.asyncio


async def test_validate_file_size_ok():
    mock_file = AsyncMock()
    mock_file.read = AsyncMock(return_value=b"small file content")
    mock_file.seek = AsyncMock()

    result = await validate_file_size(mock_file)
    assert result == mock_file
    mock_file.seek.assert_called_once_with(0)


async def test_validate_file_size_too_large():
    mock_file = AsyncMock()
    mock_file.read = AsyncMock(return_value=b"x" * (11 * 1024 * 1024))

    with pytest.raises(FileTooLargeException):
        await validate_file_size(mock_file)


async def test_validate_file_size_exact_limit():
    mock_file = AsyncMock()
    mock_file.read = AsyncMock(return_value=b"x" * (10 * 1024 * 1024))
    mock_file.seek = AsyncMock()

    result = await validate_file_size(mock_file)
    assert result == mock_file


@patch("src.documents.rate_limiter.aioredis.from_url")
async def test_rate_limiter_allows_first_request(mock_from_url):
    mock_client = MagicMock()
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 1, True])
    mock_client.pipeline.return_value = mock_pipe
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    limiter = RateLimiter(requests_per_minute=10)
    result = await limiter.is_allowed("test_key")
    assert result is True
    mock_client.aclose.assert_called_once()


@patch("src.documents.rate_limiter.aioredis.from_url")
async def test_rate_limiter_blocks_when_exceeded(mock_from_url):
    mock_client = MagicMock()
    mock_pipe = MagicMock()
    mock_pipe.zremrangebyscore = MagicMock(return_value=mock_pipe)
    mock_pipe.zadd = MagicMock(return_value=mock_pipe)
    mock_pipe.zcard = MagicMock(return_value=mock_pipe)
    mock_pipe.expire = MagicMock(return_value=mock_pipe)
    mock_pipe.execute = AsyncMock(return_value=[0, 1, 11, True])
    mock_client.pipeline.return_value = mock_pipe
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    limiter = RateLimiter(requests_per_minute=10)
    result = await limiter.is_allowed("test_key")
    assert result is False


@patch("src.documents.rate_limiter.rate_limiter.is_allowed", new_callable=AsyncMock)
async def test_check_rate_limit_allows(mock_is_allowed):
    mock_is_allowed.return_value = True
    mock_request = MagicMock()
    mock_request.client.host = "127.0.0.1"

    result = await check_rate_limit(mock_request)
    assert result is None


@patch("src.documents.rate_limiter.rate_limiter.is_allowed", new_callable=AsyncMock)
async def test_check_rate_limit_blocks(mock_is_allowed):
    from fastapi import HTTPException
    mock_is_allowed.return_value = False
    mock_request = MagicMock()
    mock_request.client.host = "127.0.0.1"

    with pytest.raises(HTTPException) as exc_info:
        await check_rate_limit(mock_request)
    assert exc_info.value.status_code == 429
