import asyncio
from datetime import timedelta
from io import BytesIO

from minio import Minio
from minio.error import S3Error

from src.config import settings
from src.storage.exceptions import StorageException


class MinioClient:
    def __init__(self):
        self._client = Minio(
            settings.MINIO_ENDPOINT,
            access_key=settings.MINIO_ACCESS_KEY,
            secret_key=settings.MINIO_SECRET_KEY,
            secure=settings.MINIO_SECURE,
        )
        self._bucket = settings.MINIO_BUCKET
        self._bucket_checked = False

    async def _ensure_bucket(self) -> None:
        if self._bucket_checked:
            return
        def _check():
            if not self._client.bucket_exists(self._bucket):
                self._client.make_bucket(self._bucket)
        await asyncio.to_thread(_check)
        self._bucket_checked = True

    async def upload_file(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        try:
            await self._ensure_bucket()
            await asyncio.to_thread(
                self._client.put_object,
                self._bucket,
                key,
                BytesIO(data),
                len(data),
                content_type,
            )
            return key
        except S3Error as e:
            raise StorageException(f"Failed to upload file: {e}")

    async def download_file(self, key: str) -> bytes:
        try:
            response = await asyncio.to_thread(
                self._client.get_object,
                self._bucket,
                key,
            )
            with response:
                return response.read()
        except S3Error as e:
            raise StorageException(f"Failed to download file: {e}")

    async def get_presigned_url(self, key: str, expires: int = 3600) -> str:
        try:
            url = await asyncio.to_thread(
                self._client.presigned_get_object,
                self._bucket,
                key,
                timedelta(seconds=expires),
            )
            return url
        except S3Error as e:
            raise StorageException(f"Failed to generate presigned URL: {e}")

    async def delete_file(self, key: str) -> None:
        try:
            await asyncio.to_thread(
                self._client.remove_object,
                self._bucket,
                key,
            )
        except S3Error as e:
            raise StorageException(f"Failed to delete file: {e}")
