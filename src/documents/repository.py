import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.documents.enums import DocumentStatus
from src.documents.models import Document, ProcessingLog


class DocumentRepository:
    def __init__(self, session: AsyncSession):
        self._session = session

    async def create(self, filename: str, original_file_key: str) -> Document:
        doc = Document(filename=filename, original_file_key=original_file_key, status=DocumentStatus.UPLOADED)
        self._session.add(doc)
        await self._session.flush()
        return doc

    async def get_by_id(self, doc_id: uuid.UUID) -> Document | None:
        result = await self._session.execute(select(Document).where(Document.id == doc_id))
        return result.scalar_one_or_none()

    async def update_status(self, doc_id: uuid.UUID, status: DocumentStatus) -> Document | None:
        doc = await self.get_by_id(doc_id)
        if doc:
            doc.status = status
            await self._session.flush()
        return doc

    async def update_result_file(self, doc_id: uuid.UUID, key: str) -> Document | None:
        doc = await self.get_by_id(doc_id)
        if doc:
            doc.result_file_key = key
            doc.status = DocumentStatus.DONE
            await self._session.flush()
        return doc

    async def add_processing_log(self, doc_id: uuid.UUID, stage: str, message: str) -> ProcessingLog:
        log = ProcessingLog(document_id=doc_id, stage=stage, message=message)
        self._session.add(log)
        await self._session.flush()
        return log

    async def get_processing_logs(self, doc_id: uuid.UUID) -> list[ProcessingLog]:
        result = await self._session.execute(
            select(ProcessingLog).where(ProcessingLog.document_id == doc_id).order_by(ProcessingLog.timestamp)
        )
        return list(result.scalars().all())

    async def delete(self, doc_id: uuid.UUID) -> None:
        doc = await self.get_by_id(doc_id)
        if doc:
            await self._session.delete(doc)
            await self._session.flush()

    async def list_documents(self, page: int = 1, size: int = 20) -> list[Document]:
        offset = (page - 1) * size
        result = await self._session.execute(
            select(Document).order_by(Document.created_at.desc()).offset(offset).limit(size)
        )
        return list(result.scalars().all())
