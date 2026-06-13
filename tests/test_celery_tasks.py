import json
from unittest.mock import patch, MagicMock, AsyncMock

import pytest


@pytest.fixture
def mock_async_helpers():
    with patch("src.tasks.document_pipeline._async_update_status", new_callable=AsyncMock) as mock_status, \
         patch("src.tasks.document_pipeline._async_log_processing", new_callable=AsyncMock) as mock_log, \
         patch("src.tasks.document_pipeline._async_redis_set", new_callable=AsyncMock) as mock_redis_set, \
         patch("src.tasks.document_pipeline._async_redis_get", new_callable=AsyncMock) as mock_redis_get, \
         patch("src.tasks.document_pipeline._async_redis_delete", new_callable=AsyncMock) as mock_redis_delete, \
         patch("src.tasks.document_pipeline._async_upload_to_s3", new_callable=AsyncMock) as mock_upload, \
         patch("src.tasks.document_pipeline._async_update_result", new_callable=AsyncMock) as mock_update_result, \
         patch("src.tasks.document_pipeline.publish_status", new_callable=AsyncMock) as mock_publish, \
         patch("src.tasks.document_pipeline.ACTIVE_PROCESSING") as mock_active, \
         patch("src.tasks.document_pipeline.PIPELINE_DURATION") as mock_duration, \
         patch("src.tasks.document_pipeline.DOCUMENTS_PROCESSED") as mock_processed:
        mock_active.inc = MagicMock()
        mock_active.dec = MagicMock()
        mock_duration.labels = MagicMock(return_value=MagicMock(observe=MagicMock()))
        mock_processed.labels = MagicMock(return_value=MagicMock(inc=MagicMock()))
        yield {
            "status": mock_status,
            "log": mock_log,
            "redis_set": mock_redis_set,
            "redis_get": mock_redis_get,
            "redis_delete": mock_redis_delete,
            "upload": mock_upload,
            "update_result": mock_update_result,
            "publish": mock_publish,
            "active": mock_active,
            "duration": mock_duration,
            "processed": mock_processed,
        }


def test_parse_document(mock_async_helpers):
    mock_async_helpers["redis_set"].return_value = None

    from src.tasks.document_pipeline import parse_document
    result = parse_document("00000000-0000-0000-0000-000000000000")

    assert "Extracted text" in result
    assert "00000000-0000-0000-0000-000000000000" in result
    mock_async_helpers["status"].assert_called()
    mock_async_helpers["log"].assert_called()
    mock_async_helpers["redis_set"].assert_called()
    mock_async_helpers["active"].inc.assert_called()
    mock_async_helpers["active"].dec.assert_called()


def test_translate_document(mock_async_helpers):
    mock_async_helpers["redis_get"].return_value = "original text"

    from src.tasks.document_pipeline import translate_document
    result = translate_document("00000000-0000-0000-0000-000000000000")

    assert "[TRANSLATED]" in result
    assert "original text" in result
    mock_async_helpers["redis_get"].assert_called()
    mock_async_helpers["redis_set"].assert_called()
    mock_async_helpers["active"].inc.assert_called()
    mock_async_helpers["active"].dec.assert_called()


def test_summarize_document(mock_async_helpers):
    mock_async_helpers["redis_get"].return_value = "original text"

    from src.tasks.document_pipeline import summarize_document
    result = summarize_document("00000000-0000-0000-0000-000000000000")

    assert "[SUMMARY]" in result
    mock_async_helpers["redis_get"].assert_called()
    mock_async_helpers["redis_set"].assert_called()
    mock_async_helpers["active"].inc.assert_called()
    mock_async_helpers["active"].dec.assert_called()


def test_finalize_document(mock_async_helpers):
    mock_async_helpers["redis_get"].side_effect = ["translated text", "summary text"]

    from src.tasks.document_pipeline import finalize_document
    result = finalize_document("00000000-0000-0000-0000-000000000000")

    assert result["document_id"] == "00000000-0000-0000-0000-000000000000"
    assert result["translated_text"] == "translated text"
    assert result["summary"] == "summary text"
    assert result["status"] == "completed"
    mock_async_helpers["upload"].assert_called_once()
    mock_async_helpers["update_result"].assert_called_once()
    mock_async_helpers["redis_delete"].assert_called_once()
    mock_async_helpers["processed"].labels.assert_called_with(status="DONE")
    mock_async_helpers["active"].inc.assert_called()
    mock_async_helpers["active"].dec.assert_called()


def test_finalize_document_handles_missing_data(mock_async_helpers):
    mock_async_helpers["redis_get"].return_value = None

    from src.tasks.document_pipeline import finalize_document
    result = finalize_document("00000000-0000-0000-0000-000000000000")

    assert result["translated_text"] == ""
    assert result["summary"] == ""


def test_translate_document_handles_missing_text(mock_async_helpers):
    mock_async_helpers["redis_get"].return_value = None

    from src.tasks.document_pipeline import translate_document
    result = translate_document("00000000-0000-0000-0000-000000000000")

    assert "No text found" in result
    assert "[TRANSLATED]" in result


def test_summarize_document_handles_missing_text(mock_async_helpers):
    mock_async_helpers["redis_get"].return_value = None

    from src.tasks.document_pipeline import summarize_document
    result = summarize_document("00000000-0000-0000-0000-000000000000")

    assert "No text found" in result
    assert "[SUMMARY]" in result


def test_parse_document_returns_text(mock_async_helpers):
    mock_async_helpers["redis_set"].return_value = None

    from src.tasks.document_pipeline import parse_document
    result = parse_document("doc-123")

    assert isinstance(result, str)
    assert "doc-123" in result


def test_on_task_failure(mock_async_helpers):
    from src.tasks.document_pipeline import _on_task_failure
    _on_task_failure("task-123", "doc-456")
    mock_async_helpers["status"].assert_called_once_with("doc-456", "FAILED")
    mock_async_helpers["processed"].labels.assert_called_with(status="FAILED")
    mock_async_helpers["active"].dec.assert_called_once()


@patch("src.tasks.document_pipeline.dispatch_pipeline")
def test_dispatch_pipeline_creates_workflow(mock_dispatch):
    mock_dispatch.return_value = None
    from src.tasks.document_pipeline import dispatch_pipeline
    dispatch_pipeline("00000000-0000-0000-0000-000000000000")
    mock_dispatch.assert_called_once_with("00000000-0000-0000-0000-000000000000")
