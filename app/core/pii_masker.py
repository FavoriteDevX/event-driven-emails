import re
from dataclasses import dataclass
from typing import Dict, Pattern, Tuple


@dataclass
class MaskingReport:
    sanitized_text: str
    redacted_counts: Dict[str, int]
    token_map: Dict[str, str]


class PIIMasker:
    """
    Detects and redacts Personally Identifiable Information (PII) using
    contextual placeholders (e.g., [CPF_1], [EMAIL_1]) before external LLM calls.
    """

    PATTERNS: Dict[str, Pattern[str]] = {
        "CPF": re.compile(r"\b\d{3}\.?\d{3}\.?\d{3}-?\d{2}\b"),
        "CNPJ": re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}/?\d{4}-?\d{2}\b"),
        "CREDIT_CARD": re.compile(r"\b(?:\d[ -]*?){13,16}\b"),
        "EMAIL": re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b"),
        "PHONE": re.compile(r"\b(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,3}\)?[\s-]?)?\d{4,5}-?\d{4}\b"),
        "BEARER_TOKEN": re.compile(r"\b(?:sk-[a-zA-Z0-9]{20,}|Bearer\s+[a-zA-Z0-9._-]+)\b"),
    }

    @staticmethod
    def _luhn_check(card_number: str) -> bool:
        digits = [int(d) for d in re.sub(r"\D", "", card_number)]
        if len(digits) < 13 or len(digits) > 16:
            return False
        checksum = 0
        reverse_digits = digits[::-1]
        for idx, digit in enumerate(reverse_digits):
            if idx % 2 == 1:
                doubled = digit * 2
                checksum += doubled - 9 if doubled > 9 else doubled
            else:
                checksum += digit
        return checksum % 10 == 0

    def mask(self, text: str) -> MaskingReport:
        sanitized = text
        redacted_counts: Dict[str, int] = {}
        token_map: Dict[str, str] = {}

        for entity_type, pattern in self.PATTERNS.items():
            counter = 0

            def _replacer(match: re.Match[str]) -> str:
                nonlocal counter
                raw_value = match.group(0)

                if entity_type == "CREDIT_CARD" and not self._luhn_check(raw_value):
                    return raw_value

                counter += 1
                placeholder = f"[{entity_type}_{counter}]"
                token_map[placeholder] = raw_value
                redacted_counts[entity_type] = counter
                return placeholder

            sanitized = pattern.sub(_replacer, sanitized)

        return MaskingReport(
            sanitized_text=sanitized,
            redacted_counts=redacted_counts,
            token_map=token_map,
        )

    @staticmethod
    def unmask(text: str, token_map: Dict[str, str]) -> str:
        restored = text
        for placeholder, original_value in token_map.items():
            restored = restored.replace(placeholder, original_value)
        return restored
