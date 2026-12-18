import json
import logging
from openai import AsyncOpenAI
from app.core.config import settings
from app.schemas import EmailCategory, PriorityLevel, TriageResult

logger = logging.getLogger(__name__)


class LLMClassifier:
    def __init__(self) -> None:
        self.client = AsyncOpenAI(api_key=settings.OPENAI_API_KEY)

    async def classify_email(self, subject: str, sanitized_body: str) -> TriageResult:
        # Simulate failure if a specific test trigger is present (useful for testing DLQ)
        if "TRIGGER_SIMULATED_OUTAGE" in subject:
            raise ConnectionError("Simulated upstream LLM 503 Service Unavailable")

        # Fallback mock mode when running locally without a real OpenAI key
        if settings.OPENAI_API_KEY == "sk-mock-key":
            logger.warning("Running LLMClassifier in mock mode (no OPENAI_API_KEY provided).")
            return TriageResult(
                category=EmailCategory.BILLING,
                priority=PriorityLevel.HIGH,
                summary=f"Sanitized triage summary for: {subject[:80]}",
                extracted_entities={"sanitized_preview": sanitized_body[:100]},
                requires_human_review=False,
            )

        system_prompt = (
            "You are an enterprise email triage engine. Analyze the sanitized email "
            "and respond ONLY with valid JSON matching this schema: "
            '{"category": "billing|technical_support|security_incident|sales_inquiry|other", '
            '"priority": "low|medium|high|critical", '
            '"summary": "concise summary under 250 chars", '
            '"extracted_entities": {"key": "value"}, '
            '"requires_human_review": boolean}'
        )

        response = await self.client.chat.completions.create(
            model=settings.OPENAI_MODEL,
            response_format={"type": "json_object"},
            temperature=0.1,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": f"Subject: {subject}\n\nBody:\n{sanitized_body}"},
            ],
        )

        raw_content = response.choices[0].message.content or "{}"
        parsed = json.loads(raw_content)
        return TriageResult(**parsed)
