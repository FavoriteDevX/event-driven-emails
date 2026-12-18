import json
from typing import List
import redis
from fastapi import FastAPI, HTTPException, status
from app.core.config import settings
from app.schemas import DLQRecord, IncomingEmailPayload
from app.worker.tasks import process_incoming_email

app = FastAPI(title=settings.PROJECT_NAME, version="1.0.0")
redis_client = redis.Redis.from_url(settings.REDIS_URL, decode_responses=True)


@app.post("/webhooks/email", status_code=status.HTTP_202_ACCEPTED)
async def ingest_email(payload: IncomingEmailPayload):
    """
    Receives inbound emails from providers (SendGrid, Mailgun, SES, IMAP bridge)
    and enqueues them for asynchronous processing.
    """
    task = process_incoming_email.delay(payload.model_dump(mode="json"))
    return {
        "status": "enqueued",
        "task_id": task.id,
        "message_id": payload.message_id,
    }


@app.get("/dlq", response_model=List[DLQRecord])
async def list_dead_letters(limit: int = 50):
    """Inspect failed messages currently sitting in the Dead Letter Queue."""
    raw_items = redis_client.lrange(settings.DLQ_REDIS_KEY, 0, limit - 1)
    return [DLQRecord(**json.loads(item)) for item in raw_items]


@app.post("/dlq/replay/{message_id}")
async def replay_dead_letter(message_id: str):
    """
    Re-enqueues a specific failed message from the DLQ back into the main
    processing pipeline after an upstream outage is resolved.
    """
    raw_items = redis_client.lrange(settings.DLQ_REDIS_KEY, 0, -1)
    for raw in raw_items:
        record = json.loads(raw)
        if record["message_id"] == message_id:
            redis_client.lrem(settings.DLQ_REDIS_KEY, 1, raw)
            # Remove test outage trigger if replaying
            payload = record["original_payload"]
            payload["subject"] = payload["subject"].replace("TRIGGER_SIMULATED_OUTAGE", "[REPLAYED]")
            task = process_incoming_email.delay(payload)
            return {"status": "replayed", "new_task_id": task.id, "message_id": message_id}

    raise HTTPException(status_code=404, detail="Message ID not found in DLQ")
