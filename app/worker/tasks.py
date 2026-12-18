import asyncio
import json
import logging
from datetime import datetime, timezone
from typing import Any, Dict

import redis
from celery import Task
from app.core.config import settings
from app.core.pii_masker import PIIMasker
from app.schemas import DLQRecord, IncomingEmailPayload
from app.services.dispatcher import ActionDispatcher
from app.services.llm_classifier import LLMClassifier
from app.worker.celery_app import celery_app

logger = logging.getLogger(__name__)
redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


class ResilientEmailTask(Task):
    """
    Custom Celery Task base class that intercepts terminal failures
    (after max_retries are exhausted) and routes the payload + error context
    into a persistent Dead Letter Queue (DLQ).
    """

    def on_failure(self, exc, task_id, args, kwargs, einfo):
        raw_payload: Dict[str, Any] = kwargs.get("payload") or (args[0] if args else {})
        message_id = raw_payload.get("message_id", task_id)

        dlq_entry = DLQRecord(
            message_id=message_id,
            failed_at=datetime.now(timezone.utc),
            error_type=type(exc).__name__,
            error_message=str(exc),
            retry_count=self.request.retries,
            original_payload=raw_payload,
        )

        # Persist in Redis list for inspection/replay AND publish to Celery DLQ queue
        redis_client.lpush(settings.DLQ_REDIS_KEY, dlq_entry.model_dump_json())
        celery_app.send_task(
            "app.worker.tasks.handle_dead_letter",
            args=[dlq_entry.model_dump(mode="json")],
            queue="email_dlq",
        )
        logger.error("Message %s moved to DLQ after %s retries: %s", message_id, self.request.retries, exc)


@celery_app.task(
    bind=True,
    base=ResilientEmailTask,
    name="app.worker.tasks.process_incoming_email",
    max_retries=settings.MAX_RETRIES,
    autoretry_for=(Exception,),
    retry_backoff=True,       # Exponential backoff: 1s, 2s, 4s...
    retry_backoff_max=60,
    retry_jitter=True,        # Prevents thundering herd on external APIs
)
def process_incoming_email(self, payload: Dict[str, Any]) -> Dict[str, Any]:
    email = IncomingEmailPayload(**payload)
    masker = PIIMasker()
    classifier = LLMClassifier()
    dispatcher = ActionDispatcher()

    # Step 1: Mask PII before any external network call
    subject_report = masker.mask(email.subject)
    body_report = masker.mask(email.body)

    logger.info(
        "PII masking completed for message_id=%s | redacted=%s",
        email.message_id,
        body_report.redacted_counts,
    )

    # Step 2: Run async LLM classification & downstream routing
    async def _execute_pipeline():
        triage = await classifier.classify_email(
            subject=subject_report.sanitized_text,
            sanitized_body=body_report.sanitized_text,
        )
        route = await dispatcher.dispatch(
            message_id=email.message_id,
            sender=email.sender,
            triage=triage,
        )
        return triage, route

    triage_result, routed_to = asyncio.run(_execute_pipeline())

    return {
        "status": "processed",
        "message_id": email.message_id,
        "routed_to": routed_to,
        "pii_redacted": body_report.redacted_counts,
        "triage": triage_result.model_dump(mode="json"),
    }


@celery_app.task(name="app.worker.tasks.handle_dead_letter")
def handle_dead_letter(dlq_record: Dict[str, Any]) -> None:
    """
    Dedicated consumer for DLQ events (e.g., triggers PagerDuty/Ops alert).
    """
    logger.critical("DLQ ALERT: Manual intervention required for message_id=%s", dlq_record.get("message_id"))
