from celery import Celery

from src.config import settings

celery_app = Celery("docproc")

celery_app.config_from_object({
    "broker_url": settings.RABBITMQ_URL,
    "result_backend": settings.REDIS_URL,
    "task_serializer": "json",
    "result_serializer": "json",
    "accept_content": ["json"],
    "task_acks_late": True,
    "worker_prefetch_multiplier": 1,
    "task_routes": {
        "src.tasks.document_pipeline.*": {"queue": "documents"},
    },
    "task_default_queue": "celery",
})

celery_app.autodiscover_tasks(["src.tasks"])
