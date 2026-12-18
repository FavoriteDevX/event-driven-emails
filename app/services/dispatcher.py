import logging
import httpx
from app.core.config import settings
from app.schemas import EmailCategory, PriorityLevel, TriageResult

logger = logging.getLogger(__name__)


class ActionDispatcher:
    """
    Routes classified triage results to downstream enterprise systems
    (Slack, Jira, ERP webhooks) based on category and priority rules.
    """

    async def dispatch(self, message_id: str, sender: str, triage: TriageResult) -> str:
        target_channel = self._resolve_routing_target(triage)
        logger.info(
            "Routing message_id=%s | category=%s | priority=%s -> target=%s",
            message_id,
            triage.category.value,
            triage.priority.value,
            target_channel,
        )

        if settings.SLACK_WEBHOOK_URL and triage.priority in {PriorityLevel.HIGH, PriorityLevel.CRITICAL}:
            async with httpx.AsyncClient(timeout=10.0) as client:
                payload = {
                    "text": (
                        f"*[{triage.priority.value.upper()}]* New `{triage.category.value}` email\n"
                        f"*From:* {sender}\n*Summary:* {triage.summary}"
                    )
                }
                response = await client.post(settings.SLACK_WEBHOOK_URL, json=payload)
                response.raise_for_status()

        return target_channel

    @staticmethod
    def _resolve_routing_target(triage: TriageResult) -> str:
        if triage.category == EmailCategory.SECURITY_INCIDENT:
            return "pagerduty://secops-oncall"
        if triage.category == EmailCategory.BILLING:
            return "erp://accounts-payable-queue"
        if triage.category == EmailCategory.TECHNICAL_SUPPORT:
            return "jira://project-supp-tickets"
        return "crm://general-inbox"
