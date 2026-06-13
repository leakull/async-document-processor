import asyncio
import json
import time
import uuid

import structlog
from celery import chord, chain, group
from sqlalchemy import select

from src.config import settings
from src.database import async_session, Base
from src.logging_config import task_id_var
from src.monitoring.metrics import DOCUMENTS_PROCESSED, PIPELINE_DURATION, ACTIVE_PROCESSING
from src.tasks.celery_app import celery_app
from src.tasks.events import publish_status

logger = structlog.get_logger()


async def _async_log_processing(doc_id: str, stage: str, message: str):
    from src.documents.models import ProcessingLog
    async with async_session() as session:
        log = ProcessingLog(document_id=uuid.UUID(doc_id), stage=stage, message=message)
        session.add(log)
        await session.commit()


async def _async_update_status(doc_id: str, status: str):
    from src.documents.models import Document
    from src.documents.enums import DocumentStatus
    async with async_session() as session:
        result = await session.execute(select(Document).where(Document.id == uuid.UUID(doc_id)))
        doc = result.scalar_one_or_none()
        if doc:
            doc.status = DocumentStatus(status)
            await session.commit()


async def _async_update_result(doc_id: str, result_key: str):
    from src.documents.models import Document
    from src.documents.enums import DocumentStatus
    async with async_session() as session:
        result = await session.execute(select(Document).where(Document.id == uuid.UUID(doc_id)))
        doc = result.scalar_one_or_none()
        if doc:
            doc.result_file_key = result_key
            doc.status = DocumentStatus.DONE
            await session.commit()


async def _async_redis_set(key: str, value: str):
    import redis.asyncio as aioredis
    rc = aioredis.from_url(settings.REDIS_URL)
    try:
        await rc.set(key, value)
    finally:
        await rc.aclose()


async def _async_redis_get(key: str) -> str | None:
    import redis.asyncio as aioredis
    rc = aioredis.from_url(settings.REDIS_URL)
    try:
        val = await rc.get(key)
        return val.decode() if val else None
    finally:
        await rc.aclose()


async def _async_redis_delete(*keys: str):
    import redis.asyncio as aioredis
    rc = aioredis.from_url(settings.REDIS_URL)
    try:
        for key in keys:
            await rc.delete(key)
    finally:
        await rc.aclose()


async def _async_upload_to_s3(key: str, data: bytes):
    from src.storage.client import MinioClient
    client = MinioClient()
    await client.upload_file(key, data, "application/json")


def _run_async(coro):
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        loop = None
    if loop and loop.is_running():
        import concurrent.futures
        with concurrent.futures.ThreadPoolExecutor() as pool:
            future = pool.submit(asyncio.run, coro)
            return future.result()
    else:
        return asyncio.run(coro)


def _on_task_failure(task_id, document_id, *args, **kwargs):
    _run_async(_async_update_status(document_id, "FAILED"))
    _run_async(publish_status(document_id, "FAILED", "Processing failed"))
    DOCUMENTS_PROCESSED.labels(status="FAILED").inc()
    ACTIVE_PROCESSING.dec()
    logger.error("task_failed", document_id=document_id, task_id=task_id)


@celery_app.task(
    bind=True,
    name="parse_document",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    on_failure=_on_task_failure,
)
def parse_document(self, document_id: str):
    task_id_var.set(self.request.id)
    ACTIVE_PROCESSING.inc()
    start_time = time.time()

    logger.info("parse_started", document_id=document_id, task_id=self.request.id)
    _run_async(_async_update_status(document_id, "PROCESSING"))
    _run_async(_async_log_processing(document_id, "parsing", "Started document parsing"))
    _run_async(publish_status(document_id, "PARSING", "Extracting text..."))

    time.sleep(2)

    extracted_text = f"Extracted text content from document {document_id}. This is simulated parsed text for translation and summarization."
    _run_async(_async_redis_set(f"doc:{document_id}:text", extracted_text))

    _run_async(_async_log_processing(document_id, "parsing", "Document parsing completed"))
    _run_async(publish_status(document_id, "PARSING", "Parsing completed"))
    PIPELINE_DURATION.labels(stage="parsing").observe(time.time() - start_time)
    ACTIVE_PROCESSING.dec()
    logger.info("parse_completed", document_id=document_id)
    return extracted_text


@celery_app.task(
    bind=True,
    name="translate_document",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    on_failure=_on_task_failure,
)
def translate_document(self, document_id: str):
    task_id_var.set(self.request.id)
    ACTIVE_PROCESSING.inc()
    start_time = time.time()

    logger.info("translate_started", document_id=document_id, task_id=self.request.id)
    _run_async(_async_log_processing(document_id, "translation", "Started translation"))
    _run_async(publish_status(document_id, "TRANSLATING", "Translating document..."))

    text = _run_async(_async_redis_get(f"doc:{document_id}:text"))

    time.sleep(3)

    translated = f"[TRANSLATED] {text if text else 'No text found'}"
    _run_async(_async_redis_set(f"doc:{document_id}:translated", translated))

    _run_async(_async_log_processing(document_id, "translation", "Translation completed"))
    _run_async(publish_status(document_id, "TRANSLATING", "Translation completed"))
    PIPELINE_DURATION.labels(stage="translation").observe(time.time() - start_time)
    ACTIVE_PROCESSING.dec()
    logger.info("translate_completed", document_id=document_id)
    return translated


@celery_app.task(
    bind=True,
    name="summarize_document",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    on_failure=_on_task_failure,
)
def summarize_document(self, document_id: str):
    task_id_var.set(self.request.id)
    ACTIVE_PROCESSING.inc()
    start_time = time.time()

    logger.info("summarize_started", document_id=document_id, task_id=self.request.id)
    _run_async(_async_log_processing(document_id, "summarization", "Started summarization"))
    _run_async(publish_status(document_id, "SUMMARIZING", "Summarizing document..."))

    text = _run_async(_async_redis_get(f"doc:{document_id}:text"))

    time.sleep(2)

    summary = f"[SUMMARY] Key points from document {document_id}: {(text if text else 'No text found')[:100]}..."
    _run_async(_async_redis_set(f"doc:{document_id}:summary", summary))

    _run_async(_async_log_processing(document_id, "summarization", "Summarization completed"))
    _run_async(publish_status(document_id, "SUMMARIZING", "Summarization completed"))
    PIPELINE_DURATION.labels(stage="summarization").observe(time.time() - start_time)
    ACTIVE_PROCESSING.dec()
    logger.info("summarize_completed", document_id=document_id)
    return summary


@celery_app.task(
    bind=True,
    name="finalize_document",
    autoretry_for=(Exception,),
    retry_backoff=True,
    max_retries=3,
    on_failure=_on_task_failure,
)
def finalize_document(self, document_id: str, *args):
    task_id_var.set(self.request.id)
    ACTIVE_PROCESSING.inc()
    start_time = time.time()

    logger.info("finalize_started", document_id=document_id, task_id=self.request.id)
    _run_async(_async_log_processing(document_id, "finalization", "Generating final report"))

    translated = _run_async(_async_redis_get(f"doc:{document_id}:translated"))
    summary = _run_async(_async_redis_get(f"doc:{document_id}:summary"))

    report = {
        "document_id": document_id,
        "translated_text": translated or "",
        "summary": summary or "",
        "status": "completed",
    }

    report_key = f"reports/{document_id}/report.json"
    _run_async(_async_upload_to_s3(report_key, json.dumps(report, indent=2).encode()))
    _run_async(_async_update_result(document_id, report_key))

    _run_async(_async_redis_delete(
        f"doc:{document_id}:text",
        f"doc:{document_id}:translated",
        f"doc:{document_id}:summary",
    ))

    _run_async(publish_status(document_id, "DONE", "Processing completed"))
    _run_async(_async_log_processing(document_id, "finalization", "Report generated and uploaded to S3"))
    DOCUMENTS_PROCESSED.labels(status="DONE").inc()
    PIPELINE_DURATION.labels(stage="finalize").observe(time.time() - start_time)
    ACTIVE_PROCESSING.dec()
    logger.info("finalize_completed", document_id=document_id)
    return report


def dispatch_pipeline(document_id: str):
    workflow = chain(
        parse_document.s(document_id),
        chord(
            group(translate_document.s(document_id), summarize_document.s(document_id)),
            finalize_document.s(document_id),
        ),
    )
    workflow.apply_async()
