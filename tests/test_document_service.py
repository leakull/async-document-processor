import io
import uuid
from unittest.mock import AsyncMock, MagicMock

import pytest

from src.documents.enums import DocumentStatus
from src.documents.exceptions import DocumentNotFoundException, InvalidFileFormatException
from src.documents.repository import DocumentRepository
from src.documents.service import DocumentService
from src.storage.client import MinioClient

pytestmark = pytest.mark.asyncio


async def test_upload_document(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.upload_file = AsyncMock(return_value="uploads/test/file.pdf")

    service = DocumentService(repo, storage)

    mock_file = AsyncMock()
    mock_file.filename = "test.pdf"
    mock_file.content_type = "application/pdf"
    mock_file.read = AsyncMock(return_value=b"test content")

    doc = await service.upload_document(mock_file)
    assert doc.filename == "test.pdf"
    assert doc.status == DocumentStatus.UPLOADED
    storage.upload_file.assert_called_once()


async def test_upload_invalid_format(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    mock_file = AsyncMock()
    mock_file.filename = "test.txt"
    mock_file.read = AsyncMock(return_value=b"content")

    with pytest.raises(InvalidFileFormatException):
        await service.upload_document(mock_file)


async def test_get_document_not_found(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    with pytest.raises(DocumentNotFoundException):
        await service.get_document(uuid.uuid4())


async def test_get_presigned_urls_with_result(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.get_presigned_url = AsyncMock(return_value="http://minio.local/file")
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await repo.update_result_file(doc.id, "reports/doc/report.json")

    doc = await repo.get_by_id(doc.id)
    urls = await service.get_presigned_urls(doc)
    assert urls["original_url"] == "http://minio.local/file"
    assert urls["result_url"] == "http://minio.local/file"
    assert storage.get_presigned_url.call_count == 2


async def test_get_presigned_urls_without_result(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.get_presigned_url = AsyncMock(return_value="http://minio.local/file")
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    urls = await service.get_presigned_urls(doc)
    assert urls["original_url"] == "http://minio.local/file"
    assert urls["result_url"] is None
    storage.get_presigned_url.assert_called_once()


async def test_upload_docx_format(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.upload_file = AsyncMock(return_value="uploads/test/file.docx")
    service = DocumentService(repo, storage)

    mock_file = AsyncMock()
    mock_file.filename = "report.docx"
    mock_file.content_type = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    mock_file.read = AsyncMock(return_value=b"docx content")

    doc = await service.upload_document(mock_file)
    assert doc.filename == "report.docx"


async def test_upload_no_filename_fails(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    mock_file = AsyncMock()
    mock_file.filename = None
    mock_file.read = AsyncMock(return_value=b"content")

    with pytest.raises(InvalidFileFormatException):
        await service.upload_document(mock_file)


async def test_upload_dispatches_pipeline(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.upload_file = AsyncMock(return_value="uploads/test/file.pdf")
    service = DocumentService(repo, storage)

    mock_dispatch = MagicMock()
    mock_file = AsyncMock()
    mock_file.filename = "test.pdf"
    mock_file.content_type = "application/pdf"
    mock_file.read = AsyncMock(return_value=b"content")

    doc = await service.upload_document(mock_file, dispatch_pipeline=mock_dispatch)
    mock_dispatch.assert_called_once_with(str(doc.id))


async def test_update_status_delegates_to_repo(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await service.update_status(doc.id, DocumentStatus.PROCESSING)
    updated = await repo.get_by_id(doc.id)
    assert updated.status == DocumentStatus.PROCESSING


async def test_update_result_file_delegates_to_repo(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await service.update_result_file(doc.id, "reports/doc/report.json")
    updated = await repo.get_by_id(doc.id)
    assert updated.result_file_key == "reports/doc/report.json"


async def test_log_processing_delegates_to_repo(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await service.log_processing(doc.id, "parsing", "Started")
    logs = await service.get_logs(doc.id)
    assert len(logs) == 1
    assert logs[0].stage == "parsing"


async def test_get_logs_delegates_to_repo(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await repo.add_processing_log(doc.id, "parsing", "Step 1")
    await repo.add_processing_log(doc.id, "translation", "Step 2")
    logs = await service.get_logs(doc.id)
    assert len(logs) == 2


async def test_delete_document(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.delete_file = AsyncMock()
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await service.delete_document(doc.id)

    deleted = await repo.get_by_id(doc.id)
    assert deleted is None
    storage.delete_file.assert_called_once_with("uploads/test.pdf")


async def test_delete_document_with_result(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    storage.delete_file = AsyncMock()
    service = DocumentService(repo, storage)

    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await repo.update_result_file(doc.id, "reports/doc/report.json")

    doc = await repo.get_by_id(doc.id)
    await service.delete_document(doc.id)

    assert storage.delete_file.call_count == 2


async def test_delete_document_not_found(db_session):
    repo = DocumentRepository(db_session)
    storage = AsyncMock(spec=MinioClient)
    service = DocumentService(repo, storage)

    with pytest.raises(DocumentNotFoundException):
        await service.delete_document(uuid.uuid4())
