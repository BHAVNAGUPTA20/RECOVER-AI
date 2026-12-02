"""Standards-based HMIS / EMR / LIS integration framework.

Provides: adapter interface, retry with exponential back-off, terminology
mapping, structural validation, duplicate detection, idempotency and an
exchange log (data provenance). Concrete hospital connectors implement
``HospitalSystemAdapter``; this build ships synthetic mock connectors only.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any, Callable, TypeVar

T = TypeVar("T")


class TransientIntegrationError(Exception):
    """Retryable failure (timeout, 5xx, connection reset)."""


class PermanentIntegrationError(Exception):
    """Non-retryable failure (validation, 4xx, mapping)."""


@dataclass
class RetryPolicy:
    attempts: int = 3
    base_delay: float = 0.2
    factor: float = 2.0

    def run(self, fn: Callable[[], T], sleep: Callable[[float], None] = time.sleep) -> tuple[T, int]:
        delay, last = self.base_delay, None
        for attempt in range(1, self.attempts + 1):
            try:
                return fn(), attempt
            except TransientIntegrationError as exc:
                last = exc
                if attempt < self.attempts:
                    sleep(delay)
                    delay *= self.factor
        raise PermanentIntegrationError(f"Gave up after {self.attempts} attempts: {last}")


# Local HMIS code → LOINC (example terminology map; hospitals supply their own)
TERMINOLOGY_MAP = {
    "VS-PULSE": ("8867-4", "hr"), "VS-RESP": ("9279-1", "rr"), "VS-SPO2": ("59408-5", "spo2"),
    "VS-TEMP": ("8310-5", "temp"), "VS-SBP": ("8480-6", "sbp"), "VS-DBP": ("8462-4", "dbp"), "PAIN-NRS": ("72514-3", "pain_score"),
}
LOINC_TO_FIELD = {loinc: field for loinc, field in TERMINOLOGY_MAP.values()}
LOINC_TO_FIELD.update({"8480-6": "sbp", "8462-4": "dbp"})


def map_code(system: str, code: str) -> str | None:
    if system == "http://loinc.org":
        return LOINC_TO_FIELD.get(code)
    if system.endswith("/hmis-codes"):
        m = TERMINOLOGY_MAP.get(code)
        return m[1] if m else None
    return None


class HospitalSystemAdapter(ABC):
    system: str = "HMIS"

    @abstractmethod
    def fetch(self, operation: str, **params) -> dict[str, Any]:
        """Return a FHIR resource or Bundle for the requested operation."""
