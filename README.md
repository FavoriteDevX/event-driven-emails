
**This repository** is a resilient, event-driven email triage and automation engine built for enterprise environments. It ingests inbound emails via webhooks, redacts Personally Identifiable Information (PII) in-memory before external LLM processing, classifies intent/priority, and routes actionable payloads to downstream systems—backed by automated exponential retries and a replayable **Dead Letter Queue (DLQ)**.

---

## 🏗️ System Architecture

```mermaid
flowchart TD
    A[Inbound Email Webhook<br/>SendGrid / SES / Mailgun] -->|POST /webhooks/email| B(FastAPI Ingestion Service)
    B -->|Enqueue Task| C[(Redis Broker<br/>email_ingestion)]
    C --> D[Celery Worker]
    
    subgraph Secure Processing Pipeline
        D --> E[1. PII Masker<br/>Regex + Luhn Validation]
        E -->|Sanitized Text| F[2. LLM Classifier<br/>Structured JSON Output]
        F --> G[3. Action Dispatcher<br/>Slack / Jira / ERP / PagerDuty]
    end

    D -.->|Transient Error<br/>Exponential Backoff + Jitter| C
    D -->|Max Retries Exhausted| H[(Dead Letter Queue<br/>email_dlq + Redis Store)]
    H -->|POST /dlq/replay/:id| C
```

---

## ✨ Key Engineering Features

* **Privacy-First Reversible PII Masking (`app/core/pii_masker.py`)**:
  * Detects and replaces sensitive entities (`CPF`, `CNPJ`, `Credit Cards` validated via **Luhn algorithm**, `Emails`, `Phone Numbers`, and `API/Bearer Tokens`) with contextual placeholders (e.g., `[CPF_1]`, `[CREDIT_CARD_1]`) before any data leaves your infrastructure.
  * Preserves semantic context for accurate LLM classification while maintaining an in-memory token map for internal unmasking when required (LGPD/GDPR compliant).
* **Fault-Tolerant Processing & Dead Letter Queue (`app/worker/tasks.py`)**:
  * Configured with `task_acks_late=True` and `worker_prefetch_multiplier=1` to guarantee at-least-once delivery even if worker containers crash mid-execution.
  * Implements **Exponential Backoff with Jitter** for transient third-party API outages.
  * Terminal failures are intercepted by a custom `ResilientEmailTask` base class, persisted with full stack trace context in Redis, and published to a dedicated `email_dlq` queue.
* **One-Click DLQ Inspection & Replay (`app/main.py`)**:
  * Built-in REST endpoints to inspect failed payloads (`GET /dlq`) and re-inject them into the main pipeline (`POST /dlq/replay/{message_id}`) once downstream incidents are resolved.
* **Zero-Config Local Simulation**:
  * Includes a built-in mock mode when `OPENAI_API_KEY` is omitted and a simulated outage trigger (`TRIGGER_SIMULATED_OUTAGE`) to test DLQ routing out of the box.

---

## 📂 Project Structure

```text
aegis-mail-router/
├── app/
│   ├── core/
│   │   ├── config.py            # Environment settings via Pydantic
│   │   └── pii_masker.py        # Contextual PII detection & Luhn verification
│   ├── services/
│   │   ├── dispatcher.py        # Downstream system router (Slack, Jira, ERP)
│   │   └── llm_classifier.py    # Async OpenAI structured triage engine
│   ├── worker/
│   │   ├── celery_app.py        # Celery broker & queue topology
│   │   └── tasks.py             # Resilient task lifecycle & DLQ handler
│   ├── main.py                  # FastAPI ingestion & DLQ management API
│   └── schemas.py               # Strict Pydantic v2 data contracts
├── docker-compose.yml
├── Dockerfile
└── requirements.txt
```

---

## 🚀 Quick Start

### Prerequisites
* Docker & Docker Compose

### 1. Clone and Start Services
```bash
git clone https://github.com
cd aegis-mail-router

# Start Redis, FastAPI, and Celery workers (runs in mock LLM mode by default)
docker-compose up --build
```

*(Optional)* To use a real OpenAI key and Slack notifications, export them before running `docker-compose`:
```bash
export OPENAI_API_KEY="sk-your-real-key"
export SLACK_WEBHOOK_URL="https://slack.com..."
docker-compose up --build
```

---

## 🧪 Testing the Pipeline

### 1. Test PII Redaction & Triage
Send an email containing sensitive data (CPF and a Luhn-valid test credit card). Check the worker logs to verify that sensitive values are masked prior to classification:

```bash
curl -X POST http://localhost:8000/webhooks/email \
  -H "Content-Type: application/json" \
  -d '{
    "message_id": "msg-2026-001",
    "sender": "customer@example.com",
    "recipient": "billing@company.com",
    "subject": "Duplicate charge on invoice",
    "body": "Hi, my CPF is 123.456.789-00 and my card 4532015112830366 was charged twice."
  }'
```

### 2. Test Dead Letter Queue (DLQ) & Replay
Trigger a simulated upstream outage to watch Celery execute retries and route the message to the DLQ:

```bash
curl -X POST http://localhost:8000/webhooks/email \
  -H "Content-Type: application/json" \
  -d '{
    "message_id": "msg-fail-999",
    "sender": "alerts@monitoring.io",
    "recipient": "ops@company.com",
    "subject": "TRIGGER_SIMULATED_OUTAGE Database latency spike",
    "body": "Primary cluster CPU at 98%."
  }'
```

After retries complete (~10 seconds), inspect the DLQ:
```bash
curl http://localhost:8000/dlq
```

Replay the failed message back into the main ingestion queue:
```bash
curl -X POST http://localhost:8000/dlq/replay/msg-fail-999
```

---

## 🔌 API Reference

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `POST` | `/webhooks/email` | Ingests an inbound email payload and queues it asynchronously (`202 Accepted`). |
| `GET` | `/dlq` | Lists failed email records currently stored in the Dead Letter Queue. |
| `POST` | `/dlq/replay/{message_id}` | Removes a failed record from the DLQ and re-queues it for processing. |

---

## 📄 License

Distributed under the MIT License. See `LICENSE` for more information.
