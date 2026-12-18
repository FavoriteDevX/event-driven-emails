from celery import Celery
from kombu import Queue
from app.core.config import settings

celery_app = Celery(
    "aegis_worker",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
    include=["app.worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    # Reliability settings: acknowledge only after task completion
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_queues=(
        Queue("email_ingestion", routing_key="email.ingest"),
        Queue("email_dlq", routing_key="email.dlq"),
    ),
    task_default_queue="email_ingestion",
)
