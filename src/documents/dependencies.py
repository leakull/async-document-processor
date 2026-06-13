import uuid

from fastapi import Depends
from sqlalchemy.ext.asyncio import AsyncSession

from src.database import UnitOfWork, get_db
from src.documents.repository import DocumentRepository
from src.documents.service import DocumentService
from src.storage.client import MinioClient


def get_storage() -> MinioClient:
    return MinioClient()


def get_document_repository(session: AsyncSession = Depends(get_db)) -> DocumentRepository:
    return DocumentRepository(session)


async def get_uow(session: AsyncSession = Depends(get_db)) -> UnitOfWork:
    async with UnitOfWork() as uow:
        yield uow


def get_document_service(
    repo: DocumentRepository = Depends(get_document_repository),
    storage: MinioClient = Depends(get_storage),
) -> DocumentService:
    return DocumentService(repo, storage)


async def get_document_by_id(
    document_id: uuid.UUID,
    service: DocumentService = Depends(get_document_service),
):
    return await service.get_document(document_id)
