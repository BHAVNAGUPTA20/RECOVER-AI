"""ABHA (Ayushman Bharat Health Account) verification and linking.

ABHA linkage is OPTIONAL and never required for clinical functionality. ABHA does
not replace hospital identity management (the hospital MRN remains primary).
Only the ABHA address and a masked ABHA number are stored. Aadhaar numbers, OTPs
and ABDM credentials are never stored.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from typing import Any

from ...core.config import get_settings
from .sandbox_config import sandbox_env

DEMO_OTP = "123456"


class AbhaError(Exception):
    pass


class AbhaAdapter(ABC):
    mode = "abstract"

    @abstractmethod
    def request_link_otp(self, abha_address: str) -> dict[str, Any]: ...

    @abstractmethod
    def verify_link_otp(self, txn_id: str, otp: str) -> dict[str, Any]: ...


class MockAbhaAdapter(AbhaAdapter):
    """DEMO MODE: simulates the ABHA address verification / OTP link flow."""
    mode = "mock"
    _txns: dict[str, str] = {}

    def request_link_otp(self, abha_address: str) -> dict[str, Any]:
        if not re.fullmatch(r"[a-z0-9._]{4,32}@sbx", abha_address.strip().lower()):
            raise AbhaError("DEMO MODE accepts synthetic sandbox-style addresses only, e.g. 'demo.patient@sbx'")
        import secrets
        txn = "MOCK-TXN-" + secrets.token_hex(6)
        self._txns[txn] = abha_address.strip().lower()
        return {"txn_id": txn, "mode": "mock", "message": f"DEMO MODE: no OTP is sent. Use {DEMO_OTP}."}

    def verify_link_otp(self, txn_id: str, otp: str) -> dict[str, Any]:
        addr = self._txns.pop(txn_id, None)
        if addr is None or otp != DEMO_OTP:
            raise AbhaError("Invalid transaction or OTP")
        digits = sum(ord(c) for c in addr) % 10000
        return {"abha_address": addr, "abha_number_masked": f"XX-XXXX-XXXX-{digits:04d}", "mode": "mock", "verified": True}


class SandboxAbhaAdapter(AbhaAdapter):
    """Sandbox adapter. Endpoint paths must be taken from the current ABDM sandbox
    (V3) documentation at onboarding time; this class refuses to run until the
    sandbox environment is configured."""
    mode = "sandbox"

    def __init__(self):
        self.env = sandbox_env()
        if not self.env.credentials_present:
            raise AbhaError("ABDM sandbox not configured — set RECOVER_ABDM_SANDBOX_* variables (see docs/ABDM_INTEGRATION.md)")

    def request_link_otp(self, abha_address: str) -> dict[str, Any]:  # pragma: no cover - requires sandbox
        raise AbhaError("Sandbox ABHA calls are not enabled in this build. Implement against the ABDM V3 sandbox APIs after onboarding.")

    def verify_link_otp(self, txn_id: str, otp: str) -> dict[str, Any]:  # pragma: no cover
        raise AbhaError("Sandbox ABHA calls are not enabled in this build.")


def get_abha() -> AbhaAdapter:
    return MockAbhaAdapter() if get_settings().abdm_mode == "mock" else SandboxAbhaAdapter()
