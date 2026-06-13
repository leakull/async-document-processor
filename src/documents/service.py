import uuid
import json
from typing import Callable

from fastapi import UploadFile

from src.cache import cache
from src.documents.enums import DocumentStatus
from src.documents.exceptions import DocumentNotFoundException, InvalidFileFormatException
from src.documents.models import Document, ProcessingLog
from src.documents.repository import DocumentRepository
from src.storage.client import MinioClient

ALLOWED_EXTENSIONS = {".pdf", ".docx"}


class DocumentService:
    def __init__(self, repository: DocumentRepository, storage: MinioClient):
        self._repo = repository
        self._storage = storage

    async def upload_document(self, file: UploadFile, dispatch_pipeline: Callable | None = None) -> Document:
        filename = file.filename or "unnamed"
        ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
        if ext not in ALLOWED_EXTENSIONS:
            raise InvalidFileFormatException(f"Allowed formats: {', '.join(ALLOWED_EXTENSIONS)}")

        data = await file.read()
        doc_id = uuid.uuid4()
        file_key = f"uploads/{doc_id}/{filename}"
        await self._storage.upload_file(file_key, data, file.content_type or "application/octet-stream")

        doc = await self._repo.create(filename=filename, original_file_key=file_key)
        await self._repo._session.commit()

        await cache.delete_pattern(f"doc:*")

        if dispatch_pipeline:
            dispatch_pipeline(str(doc.id))

        return doc

    async def get_document(self, doc_id: uuid.UUID) -> Document:
        cache_key = f"doc:{doc_id}"
        cached_data = await cache.get(cache_key)
        if cached_data:
            doc = await self._repo.get_by_id(doc_id)
            if doc:
                return doc

        doc = await self._repo.get_by_id(doc_id)
        if not doc:
            raise DocumentNotFoundException()

        try:
            doc_data = {
                "id": str(doc.id),
                "filename": doc.filename,
                "status": doc.status.value,
                "created_at": doc.created_at.isoformat(),
            }
            await cache.set(cache_key, json.dumps(doc_data), ttl=60)
        except Exception:
            pass

        return doc

    async def get_presigned_urls(self, doc: Document) -> dict[str, str | None]:
        cache_key = f"doc:{doc.id}:urls"
        cached_urls = await cache.get(cache_key)
        if cached_urls:
            return json.loads(cached_urls)

        original_url = await self._storage.get_presigned_url(doc.original_file_key)
        result_url = None
        if doc.result_file_key:
            result_url = await self._storage.get_presigned_url(doc.result_file_key)

        urls = {"original_url": original_url, "result_url": result_url}
        try:
            await cache.set(cache_key, json.dumps(urls), ttl=300)
        except Exception:
            pass

        return urls

    async def update_status(self, doc_id: uuid.UUID, status: DocumentStatus) -> None:
        await self._repo.update_status(doc_id, status)
        await self._repo._session.commit()
        await cache.delete(f"doc:{doc_id}")

    async def update_result_file(self, doc_id: uuid.UUID, key: str) -> None:
        await self._repo.update_result_file(doc_id, key)
        await self._repo._session.commit()
        await cache.delete(f"doc:{doc_id}")
        await cache.delete(f"doc:{doc_id}:urls")

    async def log_processing(self, doc_id: uuid.UUID, stage: str, message: str) -> None:
        await self._repo.add_processing_log(doc_id, stage, message)
        await self._repo._session.commit()

    async def get_logs(self, doc_id: uuid.UUID) -> list[ProcessingLog]:
        return await self._repo.get_processing_logs(doc_id)

    async def delete_document(self, doc_id: uuid.UUID) -> None:
        doc = await self._repo.get_by_id(doc_id)
        if not doc:
            raise DocumentNotFoundException()
        await self._storage.delete_file(doc.original_file_key)
        if doc.result_file_key:
            await self._storage.delete_file(doc.result_file_key)
        await self._repo.delete(doc_id)
        await self._repo._session.commit()
        await cache.delete(f"doc:{doc_id}")
        await cache.delete(f"doc:{doc_id}:urls")
        await cache.delete_pattern(f"doc:*")

    async def list_documents(self, page: int = 1, size: int = 20) -> list[Document]:
        return await self._repo.list_documents(page=page, size=size)
