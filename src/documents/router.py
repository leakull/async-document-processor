import uuid

import structlog
from fastapi import APIRouter, Depends, Request, UploadFile
from sse_starlette.sse import EventSourceResponse

from src.documents.dependencies import get_document_by_id, get_document_service
from src.documents.models import Document
from src.documents.rate_limiter import check_user_rate_limit
from src.documents.schemas import DocumentResponse, DocumentUploadResponse, ProcessingLogResponse
from src.documents.service import DocumentService
from src.documents.validators import validate_file_size
from src.monitoring.metrics import DOCUMENTS_UPLOADED
from src.auth.dependencies import get_current_user
from src.auth.models import User
from src.config import settings

logger = structlog.get_logger()
router = APIRouter(prefix="/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = Depends(validate_file_size),
    service: DocumentService = Depends(get_document_service),
    current_user: User = Depends(get_current_user),
):
    from src.tasks.document_pipeline import dispatch_pipeline

    await check_user_rate_limit(str(current_user.id))
    doc = await service.upload_document(file, dispatch_pipeline=dispatch_pipeline)
    DOCUMENTS_UPLOADED.inc()
    logger.info("document_uploaded", document_id=str(doc.id), filename=doc.filename, user_id=str(current_user.id))
    return DocumentUploadResponse(document_id=doc.id)


@router.post("/batch", response_model=list[DocumentUploadResponse])
async def upload_batch(
    files: list[UploadFile],
    service: DocumentService = Depends(get_document_service),
    current_user: User = Depends(get_current_user),
):
    from src.tasks.document_pipeline import dispatch_pipeline

    await check_user_rate_limit(str(current_user.id))
    results = []
    for file in files:
        if file.size and file.size > settings.MAX_UPLOAD_SIZE_MB * 1024 * 1024:
            continue
        doc = await service.upload_document(file, dispatch_pipeline=dispatch_pipeline)
        DOCUMENTS_UPLOADED.inc()
        results.append(DocumentUploadResponse(document_id=doc.id))
    logger.info("batch_uploaded", count=len(results), user_id=str(current_user.id))
    return results


@router.get("/", response_model=list[DocumentResponse])
async def list_documents(
    page: int = 1,
    size: int = 20,
    service: DocumentService = Depends(get_document_service),
    current_user: User = Depends(get_current_user),
):
    docs = await service.list_documents(page=page, size=size)
    results = []
    for doc in docs:
        urls = await service.get_presigned_urls(doc)
        results.append(DocumentResponse(
            id=doc.id,
            filename=doc.filename,
            status=doc.status,
            original_url=urls["original_url"],
            result_url=urls["result_url"],
            created_at=doc.created_at,
            updated_at=doc.updated_at,
        ))
    return results


@router.get("/{document_id}", response_model=DocumentResponse)
async def get_document(
    document: Document = Depends(get_document_by_id),
    service: DocumentService = Depends(get_document_service),
    current_user: User = Depends(get_current_user),
):
    urls = await service.get_presigned_urls(document)
    return DocumentResponse(
        id=document.id,
        filename=document.filename,
        status=document.status,
        original_url=urls["original_url"],
        result_url=urls["result_url"],
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


@router.get("/{document_id}/logs", response_model=list[ProcessingLogResponse])
async def get_document_logs(
    document: Document = Depends(get_document_by_id),
    service: DocumentService = Depends(get_document_service),
    current_user: User = Depends(get_current_user),
):
    logs = await service.get_logs(document.id)
    return [ProcessingLogResponse.model_validate(log) for log in logs]


@router.delete("/{document_id}")
async def delete_document(
    document: Document = Depends(get_document_by_id),
    service: DocumentService = Depends(get_document_service),
    current_user: User = Depends(get_current_user),
):
    await service.delete_document(document.id)
    logger.info("document_deleted", document_id=str(document.id), user_id=str(current_user.id))
    return {"message": "Document deleted successfully"}


@router.get("/{document_id}/stream")
async def stream_document_status(
    document: Document = Depends(get_document_by_id),
    current_user: User = Depends(get_current_user),
):
    import asyncio
    import json

    import redis.asyncio as aioredis

    from src.config import settings

    async def event_generator():
        pubsub_redis = aioredis.from_url(settings.REDIS_URL)
        pubsub = pubsub_redis.pubsub()
        channel = f"document:{document.id}"
        await pubsub.subscribe(channel)

        try:
            while True:
                message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                if message and message["type"] == "message":
                    data = json.loads(message["data"])
                    yield {"event": "status", "data": json.dumps(data)}
                    if data.get("status") in ("DONE", "FAILED"):
                        break
                await asyncio.sleep(0.1)
        finally:
            await pubsub.unsubscribe(channel)
            await pubsub_redis.aclose()

    return EventSourceResponse(event_generator())
