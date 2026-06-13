import uuid
from datetime import datetime, timezone

import pytest

from src.documents.enums import DocumentStatus
from src.documents.schemas import (
    DocumentResponse,
    DocumentUploadResponse,
    ProcessingLogResponse,
)


def test_document_upload_response_valid():
    data = DocumentUploadResponse(document_id=uuid.uuid4())
    assert data.message == "Document uploaded successfully"
    assert isinstance(data.document_id, uuid.UUID)


def test_document_upload_response_custom_message():
    data = DocumentUploadResponse(document_id=uuid.uuid4(), message="Custom")
    assert data.message == "Custom"


def test_document_response_valid():
    now = datetime.now(timezone.utc)
    data = DocumentResponse(
        id=uuid.uuid4(),
        filename="test.pdf",
        status=DocumentStatus.UPLOADED,
        original_url="http://minio.local/test",
        result_url=None,
        created_at=now,
        updated_at=now,
    )
    assert data.filename == "test.pdf"
    assert data.status == DocumentStatus.UPLOADED
    assert data.result_url is None


def test_document_response_with_urls():
    now = datetime.now(timezone.utc)
    data = DocumentResponse(
        id=uuid.uuid4(),
        filename="test.pdf",
        status=DocumentStatus.DONE,
        original_url="http://minio.local/original",
        result_url="http://minio.local/result",
        created_at=now,
        updated_at=now,
    )
    assert data.original_url == "http://minio.local/original"
    assert data.result_url == "http://minio.local/result"
    assert data.status == DocumentStatus.DONE


def test_document_response_all_statuses():
    now = datetime.now(timezone.utc)
    for status in DocumentStatus:
        data = DocumentResponse(
            id=uuid.uuid4(),
            filename="test.pdf",
            status=status,
            created_at=now,
            updated_at=now,
        )
        assert data.status == status


def test_processing_log_response_valid():
    data = ProcessingLogResponse(
        id=uuid.uuid4(),
        stage="parsing",
        message="Started",
        timestamp="2024-01-01T00:00:00",
    )
    assert data.stage == "parsing"
    assert data.message == "Started"


def test_processing_log_response_from_attributes():
    class FakeLog:
        id = uuid.uuid4()
        stage = "translation"
        message = "Done"
        timestamp = "2024-01-01T00:00:00"

    data = ProcessingLogResponse.model_validate(FakeLog(), from_attributes=True)
    assert data.stage == "translation"


def test_document_status_enum_values():
    assert DocumentStatus.UPLOADED == "UPLOADED"
    assert DocumentStatus.PROCESSING == "PROCESSING"
    assert DocumentStatus.FAILED == "FAILED"
    assert DocumentStatus.DONE == "DONE"


def test_document_status_enum_count():
    assert len(DocumentStatus) == 4
