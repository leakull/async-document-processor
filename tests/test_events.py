import json
from unittest.mock import AsyncMock, patch

import pytest

pytestmark = pytest.mark.asyncio


@patch("src.tasks.events.aioredis.from_url")
async def test_publish_status_calls_redis_publish(mock_from_url):
    mock_client = AsyncMock()
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    from src.tasks.events import publish_status
    await publish_status("test-doc-id", "PARSING", "Extracting text...")

    mock_client.publish.assert_called_once()
    call_args = mock_client.publish.call_args
    assert call_args[0][0] == "document:test-doc-id"
    data = json.loads(call_args[0][1])
    assert data["status"] == "PARSING"
    assert data["message"] == "Extracting text..."


@patch("src.tasks.events.aioredis.from_url")
async def test_publish_status_formats_json_correctly(mock_from_url):
    mock_client = AsyncMock()
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    from src.tasks.events import publish_status
    await publish_status("doc-123", "DONE", "")

    call_args = mock_client.publish.call_args
    data = json.loads(call_args[0][1])
    assert data == {"status": "DONE", "message": ""}


@patch("src.tasks.events.aioredis.from_url")
async def test_publish_status_closes_connection(mock_from_url):
    mock_client = AsyncMock()
    mock_client.aclose = AsyncMock()
    mock_from_url.return_value = mock_client

    from src.tasks.events import publish_status
    await publish_status("doc-123", "DONE")

    mock_client.aclose.assert_called_once()


@patch("src.tasks.events.aioredis.from_url")
async def test_publish_status_closes_on_error(mock_from_url):
    mock_client = AsyncMock()
    mock_client.aclose = AsyncMock()
    mock_client.publish.side_effect = Exception("Redis error")
    mock_from_url.return_value = mock_client

    from src.tasks.events import publish_status
    with pytest.raises(Exception, match="Redis error"):
        await publish_status("doc-123", "DONE")

    mock_client.aclose.assert_called_once()
