"""In-process simulation of the ABDM HIP flows used for DEMO MODE:
care-context linking and consent-gated health-information transfer.

Real ABDM transfers are asynchronous gateway callbacks with ECDH (Fidelius)
encryption of the payload. The mock marks those steps as SIMULATED.
"""
from __future__ import annotations

import hashlib
import json

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import AbdmCareContext, AbdmConsentRequest, Encounter, ExchangeLog, Patient, User
from ...services import audit
from ...services.clinical import pathway_definition
from .fhir_adapter import discharge_summary_bundle
from .hiecm_adapter import get_hiecm


def link_care_context(db: Session, patient: Patient, enc: Encounter, user: User) -> AbdmCareContext:
    if not patient.abha_address:
        raise HTTPException(400, "Link an ABHA address first (optional for care, required for ABDM exchange)")
    existing = db.execute(select(AbdmCareContext).where(AbdmCareContext.encounter_id == enc.id)).scalars().first()
    if existing:
        return existing
    cc = AbdmCareContext(tenant_id=patient.tenant_id, patient_id=patient.id, encounter_id=enc.id,
                         reference=f"CC-{enc.id[:12]}", display=f"{enc.procedure} ({enc.surgery_at:%d %b %Y})",
                         hi_types=["DischargeSummary"], mode="mock")
    db.add(cc)
    audit.record(db, "abdm.care_context_linked", user=user, resource_type="encounter", resource_id=enc.id,
                 patient_id=patient.id, detail={"mode": "mock", "reference": cc.reference})
    return cc


def health_information_transfer(db: Session, consent_id: str, user: User) -> dict:
    req = db.get(AbdmConsentRequest, consent_id)
    if req is None or req.tenant_id != user.tenant_id:
        raise HTTPException(404, "Consent request not found")
    hiecm = get_hiecm()
    key = f"abdm-hi:{req.id}:{req.artefact_id}"
    if not hiecm.artefact_valid(req):
        db.add(ExchangeLog(tenant_id=req.tenant_id, system="ABDM", direction="outbound", operation="HIP data transfer",
                           idempotency_key=f"{key}:rejected:{req.status}", patient_id=req.patient_id, status="rejected",
                           summary={"reason": f"consent status {req.status}"}, actor_id=user.id))
        audit.record(db, "abdm.transfer_rejected", user=user, resource_type="abdm_consent", resource_id=req.id,
                     patient_id=req.patient_id, outcome="denied", detail={"status": req.status})
        db.commit()
        raise HTTPException(403, f"No valid consent artefact (status {req.status}). Data is never shared without granted consent.")
    contexts = db.execute(select(AbdmCareContext).where(AbdmCareContext.patient_id == req.patient_id)).scalars().all()
    if not contexts:
        raise HTTPException(409, "No linked care contexts for this patient")
    bundles = []
    for cc in contexts:
        enc = db.get(Encounter, cc.encounter_id)
        if not (req.date_from <= enc.surgery_at <= req.date_to):
            continue
        bundles.append(discharge_summary_bundle(db, enc, pathway_definition(db, enc.tenant_id, enc.pathway_code)))
    payload = json.dumps(bundles, sort_keys=True, default=str)
    prior = db.execute(select(ExchangeLog).where(ExchangeLog.tenant_id == req.tenant_id, ExchangeLog.idempotency_key == key)).scalars().first()
    if prior is None:
        db.add(ExchangeLog(tenant_id=req.tenant_id, system="ABDM", direction="outbound", operation="HIP data transfer",
                           idempotency_key=key, patient_id=req.patient_id, status="success", actor_id=user.id,
                           payload_digest=hashlib.sha256(payload.encode()).hexdigest(),
                           summary={"bundles": len(bundles), "artefact": req.artefact_id, "hi_types": req.hi_types, "mode": "mock"}))
    else:
        prior.attempts += 1
    audit.record(db, "abdm.health_information_transfer", user=user, resource_type="abdm_consent", resource_id=req.id,
                 patient_id=req.patient_id, detail={"bundles": len(bundles), "mode": "mock", "artefact": req.artefact_id})
    db.commit()
    return {"mode": "mock", "consent_artefact": req.artefact_id, "bundles": bundles,
            "encryption": "SIMULATED — ABDM requires ECDH (Fidelius) encryption and push to the HIU data-push URL",
            "duplicate_request": prior is not None}
