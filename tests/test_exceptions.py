import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.exceptions import (
    AppException,
    NotFoundException,
    ProcessingException,
    app_exception_handler,
)


def test_app_exception_handler():
    app = FastAPI()
    app.add_exception_handler(AppException, app_exception_handler)

    @app.get("/test")
    def raise_error():
        raise AppException(status_code=400, detail="Bad request")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/test")
    assert response.status_code == 400
    assert response.json() == {"detail": "Bad request"}


def test_not_found_exception():
    exc = NotFoundException()
    assert exc.status_code == 404
    assert exc.detail == "Resource not found"


def test_not_found_exception_custom_detail():
    exc = NotFoundException("Custom not found")
    assert exc.detail == "Custom not found"


def test_processing_exception():
    exc = ProcessingException()
    assert exc.status_code == 500
    assert exc.detail == "Processing error"


def test_processing_exception_custom_detail():
    exc = ProcessingException("Custom error")
    assert exc.detail == "Custom error"


def test_app_exception_default():
    exc = AppException()
    assert exc.status_code == 500
    assert exc.detail == "Internal server error"


def test_app_exception_custom():
    exc = AppException(status_code=422, detail="Validation failed")
    assert exc.status_code == 422
    assert exc.detail == "Validation failed"


def test_document_not_found_exception():
    from src.documents.exceptions import DocumentNotFoundException
    exc = DocumentNotFoundException()
    assert exc.status_code == 404
    assert exc.detail == "Document not found"


def test_document_upload_exception():
    from src.documents.exceptions import DocumentUploadException
    exc = DocumentUploadException()
    assert exc.status_code == 500
    assert exc.detail == "Failed to upload document"


def test_invalid_file_format_exception():
    from src.documents.exceptions import InvalidFileFormatException
    exc = InvalidFileFormatException()
    assert exc.status_code == 400
    assert exc.detail == "Invalid file format"


def test_invalid_file_format_exception_custom():
    from src.documents.exceptions import InvalidFileFormatException
    exc = InvalidFileFormatException("Only PDF allowed")
    assert exc.detail == "Only PDF allowed"
