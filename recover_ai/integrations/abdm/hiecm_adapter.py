"""Health Information Exchange & Consent Manager (HIE-CM) adapter.

In ABDM, consent requests are raised by an HIU through the gateway, the patient
approves them in their PHR / consent-manager app, and the HIP receives the
consent artefact before pushing encrypted data. RECOVER AI never bypasses this:
in MOCK mode the consent manager is simulated in-process (the patient decides in
the RECOVER AI patient app); in sandbox/production the decision state must come
from gateway callbacks and ``decide`` is not available.
"""
from __future__ import annotations

import secrets
from abc import ABC, abstractmethod
from datetime import datetime, timedelta

from fastapi import HTTPException
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...models import AbdmConsentRequest, Patient, User, utcnow

HI_TYPES = ["DischargeSummary", "OPConsultation", "DiagnosticReport", "Prescription", "WellnessRecord"]
PURPOSES = {"CAREMGT": "Care management", "BTG": "Break the glass", "PUBHLTH": "Public health", "HPAYMT": "Healthcare payment",
            "DSRCH": "Disease-specific healthcare research", "PATRQT": "Self requested"}


class HieCmAdapter(ABC):
    mode = "abstract"

    @abstractmethod
    def create_request(self, db: Session, patient: Patient, requester: str, purpose: str, hi_types: list[str],
                       date_from: datetime, date_to: datetime, user: User) -> AbdmConsentRequest: ...

    @abstractmethod
    def decide(self, db: Session, patient: Patient, request_id: str, decision: str, user: User) -> dict: ...

    @abstractmethod
    def artefact_valid(self, req: AbdmConsentRequest) -> bool: ...


class MockHieCm(HieCmAdapter):
    mode = "mock"

    def create_request(self, db, patient, requester, purpose, hi_types, date_from, date_to, user):
        if not patient.abha_address:
            raise HTTPException(400, "Patient has no linked ABHA address; ABHA linkage is optional but required for ABDM exchange")
        if purpose not in PURPOSES:
            raise HTTPException(400, "Unknown ABDM purpose code")
        bad = [h for h in hi_types if h not in HI_TYPES]
        if bad or not hi_types:
            raise HTTPException(400, f"Unknown HI types: {bad}")
        r = AbdmConsentRequest(tenant_id=patient.tenant_id, patient_id=patient.id, requester_name=requester, purpose_code=purpose,
                               hi_types=hi_types, date_from=date_from, date_to=date_to,
                               expires_at=utcnow() + timedelta(days=30), requested_by=user.id, mode="mock")
        db.add(r)
        db.flush()
        return r

    def decide(self, db, patient, request_id, decision, user):
        r = db.get(AbdmConsentRequest, request_id)
        if r is None or r.patient_id != patient.id:
            raise HTTPException(404, "Consent request not found")
        if decision == "REVOKED":
            if r.status != "GRANTED":
                raise HTTPException(409, "Only granted consent can be revoked")
        elif r.status != "REQUESTED":
            raise HTTPException(409, f"Request already {r.status}")
        r.status, r.decided_at, r.decided_by = decision, utcnow(), user.id
        if decision == "GRANTED":
            r.artefact_id = "MOCK-ARTEFACT-" + secrets.token_hex(8)
        return {"id": r.id, "status": r.status, "artefact_id": r.artefact_id, "mode": "mock"}

    def artefact_valid(self, req):
        return req.status == "GRANTED" and req.expires_at > utcnow()


class GatewayHieCm(HieCmAdapter):  # pragma: no cover - requires ABDM sandbox onboarding
    mode = "sandbox"

    def create_request(self, *a, **k):
        raise HTTPException(503, "HIE-CM gateway integration not enabled: complete ABDM sandbox onboarding first")

    def decide(self, *a, **k):
        raise HTTPException(400, "In ABDM, patients decide consent in their consent-manager app; local decisions are not allowed")

    def artefact_valid(self, req):
        return False


def get_hiecm() -> HieCmAdapter:
    return MockHieCm() if get_settings().abdm_mode == "mock" else GatewayHieCm()
