import uuid

import pytest

from src.documents.enums import DocumentStatus
from src.documents.repository import DocumentRepository

pytestmark = pytest.mark.asyncio


async def test_create_document(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    assert doc.id is not None
    assert doc.filename == "test.pdf"
    assert doc.status == DocumentStatus.UPLOADED


async def test_get_by_id(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    found = await repo.get_by_id(doc.id)
    assert found is not None
    assert found.filename == "test.pdf"


async def test_get_by_id_not_found(db_session):
    repo = DocumentRepository(db_session)
    found = await repo.get_by_id(uuid.uuid4())
    assert found is None


async def test_update_status(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    updated = await repo.update_status(doc.id, DocumentStatus.PROCESSING)
    assert updated.status == DocumentStatus.PROCESSING


async def test_add_processing_log(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    log = await repo.add_processing_log(doc.id, "parsing", "Started")
    assert log.stage == "parsing"
    logs = await repo.get_processing_logs(doc.id)
    assert len(logs) == 1


async def test_update_result_file(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    updated = await repo.update_result_file(doc.id, "reports/doc/report.json")
    assert updated.result_file_key == "reports/doc/report.json"
    assert updated.status == DocumentStatus.DONE


async def test_update_result_file_sets_status_done(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    assert doc.status == DocumentStatus.UPLOADED
    updated = await repo.update_result_file(doc.id, "reports/doc/report.json")
    assert updated.status == DocumentStatus.DONE


async def test_update_result_file_nonexistent_doc(db_session):
    repo = DocumentRepository(db_session)
    result = await repo.update_result_file(uuid.uuid4(), "key")
    assert result is None


async def test_update_status_nonexistent_doc(db_session):
    repo = DocumentRepository(db_session)
    result = await repo.update_status(uuid.uuid4(), DocumentStatus.PROCESSING)
    assert result is None


async def test_get_processing_logs_empty(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    logs = await repo.get_processing_logs(doc.id)
    assert len(logs) == 0


async def test_get_processing_logs_multiple_ordered(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    await repo.add_processing_log(doc.id, "parsing", "Step 1")
    await repo.add_processing_log(doc.id, "translation", "Step 2")
    await repo.add_processing_log(doc.id, "summarization", "Step 3")
    logs = await repo.get_processing_logs(doc.id)
    assert len(logs) == 3
    assert logs[0].stage == "parsing"
    assert logs[1].stage == "translation"
    assert logs[2].stage == "summarization"


async def test_add_processing_log_fields(db_session):
    repo = DocumentRepository(db_session)
    doc = await repo.create("test.pdf", "uploads/test.pdf")
    log = await repo.add_processing_log(doc.id, "finalization", "Report generated")
    assert log.document_id == doc.id
    assert log.stage == "finalization"
    assert log.message == "Report generated"
    assert log.id is not None
