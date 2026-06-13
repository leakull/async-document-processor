import io
from unittest.mock import MagicMock, patch

import pytest

from src.storage.exceptions import StorageException

pytestmark = pytest.mark.asyncio


def _make_s3_error():
    from minio.error import S3Error
    mock_response = MagicMock()
    mock_response.status_code = 500
    return S3Error(mock_response, "NoSuchKey", "The specified key does not exist.", "mykey", "req-id", "host-id")


@patch("src.storage.client.Minio")
async def test_upload_file(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.bucket_exists.return_value = True
    mock_client.put_object = MagicMock()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    key = await client.upload_file("test/file.pdf", b"content", "application/pdf")
    assert key == "test/file.pdf"
    mock_client.put_object.assert_called_once()


@patch("src.storage.client.Minio")
async def test_download_file(mock_minio_cls):
    mock_client = MagicMock()
    mock_response = MagicMock()
    mock_response.read.return_value = b"file content"
    mock_response.__enter__ = lambda s: s
    mock_response.__exit__ = MagicMock(return_value=False)
    mock_client.get_object.return_value = mock_response
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    data = await client.download_file("test/file.pdf")
    assert data == b"file content"


@patch("src.storage.client.Minio")
async def test_get_presigned_url(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.presigned_get_object.return_value = "http://minio.local/test/file.pdf"
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    url = await client.get_presigned_url("test/file.pdf")
    assert url == "http://minio.local/test/file.pdf"


@patch("src.storage.client.Minio")
async def test_delete_file(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.remove_object = MagicMock()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    await client.delete_file("test/file.pdf")
    mock_client.remove_object.assert_called_once()


@patch("src.storage.client.Minio")
async def test_upload_s3_error(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.bucket_exists.return_value = True
    mock_client.put_object.side_effect = _make_s3_error()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    with pytest.raises(StorageException, match="Failed to upload file"):
        await client.upload_file("test/file.pdf", b"content")


@patch("src.storage.client.Minio")
async def test_download_s3_error(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.get_object.side_effect = _make_s3_error()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    with pytest.raises(StorageException, match="Failed to download file"):
        await client.download_file("test/file.pdf")


@patch("src.storage.client.Minio")
async def test_presigned_url_s3_error(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.presigned_get_object.side_effect = _make_s3_error()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    with pytest.raises(StorageException, match="Failed to generate presigned URL"):
        await client.get_presigned_url("test/file.pdf")


@patch("src.storage.client.Minio")
async def test_delete_s3_error(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.remove_object.side_effect = _make_s3_error()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    with pytest.raises(StorageException, match="Failed to delete file"):
        await client.delete_file("test/file.pdf")


@patch("src.storage.client.Minio")
async def test_ensure_bucket_creates_if_missing(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.bucket_exists.return_value = False
    mock_client.make_bucket = MagicMock()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    await client._ensure_bucket()
    mock_client.make_bucket.assert_called_once()
    assert client._bucket_checked is True


@patch("src.storage.client.Minio")
async def test_ensure_bucket_skips_if_already_checked(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.bucket_exists.return_value = True
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    client._bucket_checked = True
    await client._ensure_bucket()
    mock_client.bucket_exists.assert_not_called()


@patch("src.storage.client.Minio")
async def test_upload_default_content_type(mock_minio_cls):
    mock_client = MagicMock()
    mock_client.bucket_exists.return_value = True
    mock_client.put_object = MagicMock()
    mock_minio_cls.return_value = mock_client

    from src.storage.client import MinioClient
    client = MinioClient()
    await client.upload_file("test/file.pdf", b"content")
    call_args = mock_client.put_object.call_args
    assert call_args[0][4] == "application/octet-stream"
