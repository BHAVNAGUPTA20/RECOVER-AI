"""Interoperability API: integration status, ABDM (mock/sandbox) and FHIR exchange."""
from __future__ import annotations

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...integrations.abdm.abha_adapter import AbhaError, get_abha
from ...integrations.abdm.fhir_adapter import discharge_summary_bundle
from ...integrations.abdm.hiecm_adapter import HI_TYPES, PURPOSES, get_hiecm
from ...integrations.abdm.mock_abdm_service import health_information_transfer, link_care_context
from ...integrations.abdm.sandbox_config import lifecycle
from ...integrations.ehr.base import PermanentIntegrationError, RetryPolicy
from ...integrations.ehr.importer import import_episode
from ...integrations.ehr.mock_hmis import MockHmisAdapter
from ...interop.fhir_mapper import encounter_bundle
from ...models import (AbdmCareContext, AbdmConsentRequest, CareTeamMember, Encounter, ExchangeLog, IntegrationConfig,
                       Tenant, User, utcnow)
from ...services import audit
from ...services.access import get_patient_for
from ...services.clinical import pathway_definition
from ..deps import client_ip, require

router = APIRouter(prefix="/api/integrations", tags=["interoperability"])


def _cfg(db, tenant_id, system) -> IntegrationConfig:
    c = db.execute(select(IntegrationConfig).where(IntegrationConfig.tenant_id == tenant_id, IntegrationConfig.system == system)).scalars().first()
    if c is None:
        c = IntegrationConfig(tenant_id=tenant_id, system=system)
        db.add(c)
        db.flush()
    return c


@router.get("/status")
def status(user: User = Depends(require("integration.read")), db: Session = Depends(get_db), tenant_id: Optional[str] = None):
    tid = tenant_id if (user.role == "system_admin" and tenant_id) else user.tenant_id
    if tid is None:
        t = db.execute(select(Tenant).order_by(Tenant.created_at)).scalars().first()
        tid = t.id
    abdm = _cfg(db, tid, "ABDM")
    lc = lifecycle(abdm.details)
    logs = db.execute(select(ExchangeLog).where(ExchangeLog.tenant_id == tid).order_by(ExchangeLog.created_at.desc()).limit(25)).scalars().all()
    db.commit()
    return {
        "abdm": lc,
        "components": [
            {"name": "ABHA verification & linking (M1)", "module": "integrations/abdm/abha_adapter.py", "mode": lc["mode"]},
            {"name": "HIP — care-context linking & data transfer (M2)", "module": "integrations/abdm/mock_abdm_service.py", "mode": lc["mode"]},
            {"name": "HIU / HIE-CM consent requests (M3)", "module": "integrations/abdm/hiecm_adapter.py", "mode": lc["mode"]},
            {"name": "HPR professional verification", "module": "integrations/abdm/hpr_adapter.py", "mode": lc["mode"]},
            {"name": "HFR facility linkage", "module": "integrations/abdm/hfr_adapter.py", "mode": lc["mode"]},
            {"name": "FHIR R4 / NRCeS ABDM profiles", "module": "integrations/abdm/fhir_adapter.py", "mode": "local (no external call)"},
            {"name": "HMIS / EMR (FHIR import)", "module": "integrations/ehr/", "mode": "mock (synthetic HMIS)"},
            {"name": "Laboratory information system", "module": "integrations/ehr/mock_hmis.py", "mode": "mock"},
            {"name": "Bedside monitoring gateway", "module": "integrations/ehr/mock_hmis.py", "mode": "not configured"},
        ],
        "exchange_log": [{"at": l.created_at.isoformat(), "system": l.system, "direction": l.direction, "operation": l.operation,
                          "status": l.status, "attempts": l.attempts, "summary": l.summary, "error": l.error,
                          "idempotency_key": l.idempotency_key} for l in logs],
        "notice": "No production ABDM or hospital-system connection exists in this build. 'Connected' is shown only after a verified gateway session.",
    }


# ------------------------------------------------------------------ ABHA (mock)
class AbhaStart(BaseModel):
    abha_address: str = Field(min_length=6, max_length=80)


class AbhaVerify(BaseModel):
    txn_id: str
    otp: str = Field(min_length=4, max_length=8)


@router.post("/abdm/patients/{pid}/abha/request-otp")
def abha_otp(pid: str, body: AbhaStart, request: Request, user: User = Depends(require("abdm.request")), db: Session = Depends(get_db)):
    get_patient_for(db, user, pid, ip=client_ip(request))
    try:
        out = get_abha().request_link_otp(body.abha_address)
    except AbhaError as e:
        raise HTTPException(400, str(e))
    db.commit()
    return out


@router.post("/abdm/patients/{pid}/abha/verify")
def abha_verify(pid: str, body: AbhaVerify, request: Request, user: User = Depends(require("abdm.request")), db: Session = Depends(get_db)):
    p, _ = get_patient_for(db, user, pid, ip=client_ip(request))
    try:
        out = get_abha().verify_link_otp(body.txn_id, body.otp)
    except AbhaError as e:
        raise HTTPException(400, str(e))
    p.abha_address, p.abha_number_masked, p.abha_linked_at, p.abha_link_mode = out["abha_address"], out["abha_number_masked"], utcnow(), out["mode"]
    audit.record(db, "abdm.abha_linked", user=user, resource_type="patient", resource_id=p.id, patient_id=p.id,
                 detail={"mode": out["mode"], "address": out["abha_address"]})
    db.commit()
    return {"ok": True, **out}


@router.post("/abdm/encounters/{eid}/link-care-context")
def link_cc(eid: str, request: Request, user: User = Depends(require("abdm.request")), db: Session = Depends(get_db)):
    enc = db.get(Encounter, eid)
    if enc is None or enc.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    p, _ = get_patient_for(db, user, enc.patient_id, ip=client_ip(request))
    cc = link_care_context(db, p, enc, user)
    db.commit()
    return {"reference": cc.reference, "display": cc.display, "mode": cc.mode}


class ConsentReqIn(BaseModel):
    requester_name: str = Field("Synthetic Referral Hospital (HIU, DEMO)", max_length=160)
    purpose: str = "CAREMGT"
    hi_types: list[str] = ["DischargeSummary"]
    days_back: int = Field(90, ge=1, le=3650)


@router.post("/abdm/patients/{pid}/consent-requests")
def consent_request(pid: str, body: ConsentReqIn, request: Request, user: User = Depends(require("abdm.request")),
                    db: Session = Depends(get_db)):
    p, _ = get_patient_for(db, user, pid, ip=client_ip(request))
    r = get_hiecm().create_request(db, p, body.requester_name, body.purpose, body.hi_types,
                                   utcnow() - timedelta(days=body.days_back), utcnow(), user)
    audit.record(db, "abdm.consent_requested", user=user, resource_type="abdm_consent", resource_id=r.id, patient_id=p.id,
                 detail={"purpose": body.purpose, "hi_types": body.hi_types, "mode": r.mode})
    db.commit()
    return {"id": r.id, "status": r.status, "mode": r.mode,
            "next": "The patient approves or denies this request in their RECOVER AI app (mock consent manager)."}


@router.get("/abdm/patients/{pid}/consent-requests")
def consent_requests(pid: str, request: Request, user: User = Depends(require("abdm.request")), db: Session = Depends(get_db)):
    p, _ = get_patient_for(db, user, pid, ip=client_ip(request))
    db.commit()
    ccs = db.execute(select(AbdmCareContext).where(AbdmCareContext.patient_id == p.id)).scalars().all()
    return {"abha_address": p.abha_address, "abha_number_masked": p.abha_number_masked, "abha_link_mode": p.abha_link_mode,
            "care_contexts": [{"reference": c.reference, "display": c.display} for c in ccs],
            "purposes": PURPOSES, "hi_types": HI_TYPES,
            "requests": [{"id": r.id, "requester": r.requester_name, "purpose": r.purpose_code, "status": r.status,
                          "artefact_id": r.artefact_id, "requested_at": r.requested_at.isoformat(), "mode": r.mode}
                         for r in db.execute(select(AbdmConsentRequest).where(AbdmConsentRequest.patient_id == p.id)
                                             .order_by(AbdmConsentRequest.requested_at.desc())).scalars()]}


@router.post("/abdm/consent-requests/{cid}/transfer")
def transfer(cid: str, request: Request, user: User = Depends(require("abdm.request")), db: Session = Depends(get_db)):
    req = db.get(AbdmConsentRequest, cid)
    if req is None or req.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    get_patient_for(db, user, req.patient_id, ip=client_ip(request))
    return health_information_transfer(db, cid, user)


# ------------------------------------------------------------------ FHIR
@router.get("/fhir/encounters/{eid}")
def fhir_export(eid: str, request: Request, profile: str = "generic", user: User = Depends(require("fhir.export")),
                db: Session = Depends(get_db)):
    enc = db.get(Encounter, eid)
    if enc is None or enc.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    get_patient_for(db, user, enc.patient_id, ip=client_ip(request))
    pw = pathway_definition(db, enc.tenant_id, enc.pathway_code)
    bundle = discharge_summary_bundle(db, enc, pw) if profile == "abdm" else encounter_bundle(db, enc, pw)
    audit.record(db, "fhir.export", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"profile": profile, "entries": len(bundle["entry"])})
    db.commit()
    return bundle


class ImportIn(BaseModel):
    episode: int = Field(ge=1, le=2)
    idempotency_key: Optional[str] = None
    simulate_transient_failures: int = Field(0, ge=0, le=5)


@router.post("/hmis/import")
def hmis_import(body: ImportIn, request: Request, user: User = Depends(require("integration.manage")), db: Session = Depends(get_db)):
    tenant = db.get(Tenant, user.tenant_id)
    if tenant is None:
        raise HTTPException(400, "System administrators must act within a tenant for imports")
    adapter = MockHmisAdapter(fail_first=body.simulate_transient_failures)
    try:
        bundle, attempts = RetryPolicy(attempts=3, base_delay=0.01).run(lambda: adapter.fetch("episode", n=body.episode))
    except PermanentIntegrationError as e:
        db.add(ExchangeLog(tenant_id=tenant.id, system="HMIS", direction="inbound", operation="fetch_episode",
                           idempotency_key=f"fail:{utcnow().isoformat()}", status="failed", attempts=3, error=str(e), actor_id=user.id))
        audit.record(db, "ehr.import_failed", user=user, outcome="denied", detail={"error": str(e)})
        db.commit()
        raise HTTPException(502, str(e))
    key = body.idempotency_key or f"hmis-episode-{body.episode}"
    try:
        out = import_episode(db, tenant, bundle, key, user, attempts=attempts)
    except PermanentIntegrationError as e:
        raise HTTPException(422, str(e))
    if out["status"] == "imported":
        # Synthetic routing: add PACU staff and the default surgical team so the episode appears on worklists
        enc = db.get(Encounter, out["encounter_id"])
        team = {r: db.execute(select(User).where(User.tenant_id == tenant.id, User.role == r, User.is_active.is_(True))
                              .order_by(User.created_at)).scalars().first() for r in ("nurse", "resident", "consultant")}
        enc.primary_nurse_id, enc.resident_id, enc.consultant_id = (team["nurse"].id if team["nurse"] else None,
                                                                    team["resident"].id if team["resident"] else None,
                                                                    team["consultant"].id if team["consultant"] else None)
        for r, u in team.items():
            if u:
                db.add(CareTeamMember(tenant_id=tenant.id, encounter_id=enc.id, user_id=u.id, team_role=r))
        db.commit()
    out["attempts"] = attempts
    return out
