from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, EmailStr, Field


class EmailCategory(str, Enum):
    BILLING = "billing"
    TECHNICAL_SUPPORT = "technical_support"
    SECURITY_INCIDENT = "security_incident"
    SALES_INQUIRY = "sales_inquiry"
    SPAM_OR_OTHER = "other"


class PriorityLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class IncomingEmailPayload(BaseModel):
    message_id: str = Field(..., description="Unique RFC 5322 Message-ID")
    sender: EmailStr
    recipient: EmailStr
    subject: str
    body: str
    received_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    metadata: Dict[str, Any] = Field(default_factory=dict)


class TriageResult(BaseModel):
    category: EmailCategory
    priority: PriorityLevel
    summary: str = Field(..., max_length=300)
    extracted_entities: Dict[str, Any] = Field(default_factory=dict)
    requires_human_review: bool = False


class DLQRecord(BaseModel):
    message_id: str
    failed_at: datetime
    error_type: str
    error_message: str
    retry_count: int
    original_payload: Dict[str, Any]
