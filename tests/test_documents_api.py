import io
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

pytestmark = pytest.mark.asyncio


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_upload_document(mock_dispatch, client, auth_headers):
    file_content = b"test pdf content"
    files = {"file": ("test.pdf", io.BytesIO(file_content), "application/pdf")}

    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data
    assert data["message"] == "Document uploaded successfully"
    mock_dispatch.assert_called_once()


async def test_upload_no_auth(client):
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    response = await client.post("/api/v1/documents/upload", files=files)
    assert response.status_code == 401


async def test_upload_invalid_format(client, auth_headers):
    files = {"file": ("test.txt", io.BytesIO(b"content"), "text/plain")}
    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 400


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_get_document(mock_dispatch, client, auth_headers):
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    upload_resp = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    doc_id = upload_resp.json()["document_id"]

    response = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["filename"] == "test.pdf"
    assert data["status"] == "UPLOADED"


async def test_get_document_not_found(client, auth_headers):
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await client.get(f"/api/v1/documents/{fake_id}", headers=auth_headers)
    assert response.status_code == 404


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_sse_endpoint_exists(mock_dispatch, client, auth_headers):
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    upload_resp = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    doc_id = upload_resp.json()["document_id"]

    mock_pubsub = MagicMock()
    mock_pubsub.subscribe = AsyncMock()
    mock_pubsub.unsubscribe = AsyncMock()
    call_count = 0

    async def mock_get_message(**kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return {
                "type": "message",
                "data": json.dumps({"status": "DONE", "message": "Completed"}).encode(),
            }
        return None

    mock_pubsub.get_message = mock_get_message

    mock_redis_instance = MagicMock()
    mock_redis_instance.pubsub.return_value = mock_pubsub
    mock_redis_instance.aclose = AsyncMock()

    with patch("redis.asyncio.from_url", return_value=mock_redis_instance):
        async with client.stream("GET", f"/api/v1/documents/{doc_id}/stream", headers=auth_headers) as response:
            assert response.status_code == 200
            ct = response.headers.get("content-type", "")
            assert "text/event-stream" in ct or "application/octet-stream" in ct


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_upload_docx_file(mock_dispatch, client, auth_headers):
    files = {"file": ("report.docx", io.BytesIO(b"docx content"), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")}
    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "document_id" in data


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_get_document_returns_urls(mock_dispatch, client, auth_headers):
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    upload_resp = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    doc_id = upload_resp.json()["document_id"]

    response = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    data = response.json()
    assert "original_url" in data
    assert "result_url" in data
    assert data["original_url"] == "http://minio.local/test"
    assert data["result_url"] is None


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_sse_stream_nonexistent_document(mock_dispatch, client, auth_headers):
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await client.get(f"/api/v1/documents/{fake_id}/stream", headers=auth_headers)
    assert response.status_code == 404


async def test_get_document_invalid_uuid(client, auth_headers):
    response = await client.get("/api/v1/documents/not-a-uuid", headers=auth_headers)
    assert response.status_code == 422


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_upload_empty_file(mock_dispatch, client, auth_headers):
    files = {"file": ("empty.pdf", io.BytesIO(b""), "application/pdf")}
    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 200


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_upload_large_filename(mock_dispatch, client, auth_headers):
    long_name = "a" * 200 + ".pdf"
    files = {"file": (long_name, io.BytesIO(b"content"), "application/pdf")}
    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 200


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_get_document_logs_empty(mock_dispatch, client, auth_headers):
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    upload_resp = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    doc_id = upload_resp.json()["document_id"]

    response = await client.get(f"/api/v1/documents/{doc_id}/logs", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert isinstance(data, list)
    assert len(data) == 0


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_delete_document(mock_dispatch, client, auth_headers):
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    upload_resp = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    doc_id = upload_resp.json()["document_id"]

    response = await client.delete(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert data["message"] == "Document deleted successfully"

    get_response = await client.get(f"/api/v1/documents/{doc_id}", headers=auth_headers)
    assert get_response.status_code == 404


async def test_delete_document_not_found(client, auth_headers):
    fake_id = "00000000-0000-0000-0000-000000000000"
    response = await client.delete(f"/api/v1/documents/{fake_id}", headers=auth_headers)
    assert response.status_code == 404


async def test_delete_document_invalid_uuid(client, auth_headers):
    response = await client.delete("/api/v1/documents/not-a-uuid", headers=auth_headers)
    assert response.status_code == 422


@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_upload_file_too_large(mock_dispatch, client, auth_headers):
    large_content = b"x" * (11 * 1024 * 1024)
    files = {"file": ("large.pdf", io.BytesIO(large_content), "application/pdf")}
    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 413
    assert "too large" in response.json()["detail"].lower()


@patch("src.documents.rate_limiter.rate_limiter.is_allowed", new_callable=AsyncMock)
@patch("src.tasks.document_pipeline.dispatch_pipeline")
async def test_upload_rate_limit_exceeded(mock_dispatch, mock_is_allowed, client, auth_headers):
    mock_is_allowed.return_value = False
    files = {"file": ("test.pdf", io.BytesIO(b"content"), "application/pdf")}
    response = await client.post("/api/v1/documents/upload", files=files, headers=auth_headers)
    assert response.status_code == 429
    assert "rate limit" in response.json()["detail"].lower()
