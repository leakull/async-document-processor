import pytest
from httpx import ASGITransport, AsyncClient

pytestmark = pytest.mark.asyncio


async def test_request_id_generated_when_not_provided(client):
    response = await client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000")
    assert "X-Request-ID" in response.headers
    assert len(response.headers["X-Request-ID"]) == 36


async def test_request_id_passthrough_when_provided(client):
    custom_id = "my-custom-request-id-123"
    response = await client.get(
        "/api/v1/documents/00000000-0000-0000-0000-000000000000",
        headers={"X-Request-ID": custom_id},
    )
    assert response.headers["X-Request-ID"] == custom_id


async def test_request_id_in_response_headers(client):
    response = await client.get(
        "/api/v1/documents/00000000-0000-0000-0000-000000000000",
    )
    assert "X-Request-ID" in response.headers


async def test_metrics_endpoint_accessible(client):
    response = await client.get("/metrics/", follow_redirects=True)
    assert response.status_code == 200


async def test_metrics_contains_document_counter(client):
    response = await client.get("/metrics/", follow_redirects=True)
    text = response.text
    assert "documents_uploaded_total" in text


async def test_404_returns_json_detail(client):
    response = await client.get("/api/v1/documents/00000000-0000-0000-0000-000000000000")
    assert response.status_code == 404
    data = response.json()
    assert "detail" in data
