"""Patient recovery companion and caregiver API.

Patients see only their own record; caregivers see only patients who granted
them an active link, and only within the granted scopes. Neither ever receives
clinical notes, raw engine output or staff identities beyond role names.
"""
from __future__ import annotations

import json
from datetime import timedelta
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...content.pathways import EDUCATION
from ...core.db import get_db
from ...models import (AbdmConsentRequest, Appointment, CaregiverLink, ConsentRecord, DataRightsRequest,
                       DischargeRecord, Encounter, Observation, PassportEvent, Patient, PrivacyNotice,
                       ProcessingPurpose, Tenant, User, utcnow)
from ...services import audit
from ...services.access import CAREGIVER_SCOPES, current_encounter, get_patient_for
from ...services.clinical import obs_public, pathway_definition, record_observation, run_engine, sync_tasks
from ...intelligence.post_discharge import RED_FLAG_LABELS, red_flags_in
from ..deps import client_ip, require

router = APIRouter(prefix="/api", tags=["patient & caregiver"])

STAGES = [("SURGERY", "Surgery", "सर्जरी"), ("PACU", "Recovery room", "रिकवरी रूम"), ("WARD", "Ward", "वार्ड"),
          ("DISCHARGE", "Discharge", "छुट्टी"), ("HOME", "Home recovery", "घर पर स्वास्थ्य लाभ"), ("FOLLOWUP", "Follow-up", "फॉलो-अप")]

MSG = {
    "en": {
        "routed": "Thank you. Your answers include symptoms that your care team needs to review. Your report has been sent to them now. "
                  "If you feel very unwell, or symptoms are severe or getting worse quickly, call the contact number below or go to "
                  "the nearest emergency department now. Do not wait for a reply.",
        "recorded": "Thank you — your check-in has been saved and shared with your care team. This app cannot tell you that you are "
                    "safe. If you are worried about any symptom, contact your team using the numbers below.",
    },
    "hi": {
        "routed": "धन्यवाद। आपके उत्तरों में ऐसे लक्षण हैं जिनकी समीक्षा आपकी देखभाल टीम को करनी है। आपकी रिपोर्ट अभी उन्हें भेज दी गई है। "
                  "यदि आप बहुत अस्वस्थ महसूस करें, या लक्षण गंभीर हों या तेज़ी से बिगड़ रहे हों, तो नीचे दिए नंबर पर अभी कॉल करें या "
                  "नज़दीकी आपातकालीन विभाग जाएं। उत्तर की प्रतीक्षा न करें।",
        "recorded": "धन्यवाद — आपकी जानकारी सहेज ली गई है और आपकी देखभाल टीम के साथ साझा की गई है। यह ऐप यह नहीं बता सकता कि आप "
                    "सुरक्षित हैं। यदि किसी लक्षण को लेकर चिंता हो, तो नीचे दिए नंबरों पर अपनी टीम से संपर्क करें।",
    },
}


def active_consent(db: Session, patient_id: str, purpose: str) -> Optional[ConsentRecord]:
    return db.execute(select(ConsentRecord).where(ConsentRecord.patient_id == patient_id, ConsentRecord.purpose_code == purpose,
                                                  ConsentRecord.status == "active")).scalars().first()


def recovery_view(db: Session, patient: Patient, scopes: Optional[set[str]] = None) -> dict[str, Any]:
    """Patient-facing recovery companion payload. ``scopes`` restricts content for caregivers."""
    allow = (lambda s: True) if scopes is None else (lambda s: s in scopes)  # noqa: E731
    enc = current_encounter(db, patient.id)
    tenant = db.get(Tenant, patient.tenant_id)
    if enc is None:
        return {"patient": {"label": patient.display_label}, "encounter": None}
    pw = pathway_definition(db, enc.tenant_id, enc.pathway_code)
    res = run_engine(db, enc)
    sync_tasks(db, enc, res)
    order = {"PACU": 1, "WARD": 2, "HOME": 4, "CLOSED": 5}
    cur = order.get(enc.care_setting, 0)
    stages = []
    for i, (code, en, hi) in enumerate(STAGES):
        status = "done" if i < cur else ("current" if i == cur else "upcoming")
        if code == "DISCHARGE":
            status = "done" if enc.discharged_at else "upcoming"
        stages.append({"code": code, "label": en, "label_hi": hi, "status": status})
    own_obs = db.execute(select(Observation).where(Observation.encounter_id == enc.id, Observation.status == "final",
                                                   Observation.source.in_(["patient", "caregiver"]))
                         .order_by(Observation.recorded_at.desc()).limit(14)).scalars().all()
    today = utcnow().date()
    checked_in_today = any(o.recorded_at.date() == today for o in own_obs)
    dis = db.execute(select(DischargeRecord).where(DischargeRecord.encounter_id == enc.id, DischargeRecord.status == "approved")).scalars().first()
    appts = db.execute(select(Appointment).where(Appointment.patient_id == patient.id).order_by(Appointment.scheduled_at)).scalars().all()
    events = db.execute(select(PassportEvent).where(PassportEvent.patient_id == patient.id, PassportEvent.patient_visible.is_(True))
                        .order_by(PassportEvent.occurred_at)).scalars().all()
    pending_review = any(f.module == "post_discharge" for f in res.flags)
    checklist = [{"code": "checkin", "label": "Complete today's recovery check-in", "label_hi": "आज की जानकारी भरें", "done": checked_in_today}]
    for m in res.milestones:
        if m.status in {"due_today", "behind"}:
            checklist.append({"code": m.code, "label": m.label, "label_hi": m.label_hi, "done": False})
    out = {
        "patient": {"label": patient.display_label, "mrn": patient.mrn, "age": patient.age_years, "paediatric": patient.is_paediatric,
                    "preferred_language": patient.preferred_language, "abha_linked": bool(patient.abha_address)},
        "encounter": {"procedure": enc.procedure, "care_setting": enc.care_setting, "pod": res.pod,
                      "surgery_at": enc.surgery_at.isoformat(), "discharged_at": enc.discharged_at.isoformat() if enc.discharged_at else None},
        "stages": stages,
        "pending_team_review": pending_review,
        "checkin_enabled": enc.care_setting == "HOME" and bool(active_consent(db, patient.id, "remote_monitoring")),
        "checkin_requires_consent": enc.care_setting == "HOME" and not active_consent(db, patient.id, "remote_monitoring"),
        "contacts": tenant.escalation_contacts if tenant else [],
        "pain_tools": pw.get("pain_tools", ["NRS"]),
        "education": EDUCATION,
    }
    if allow("recovery_checklist"):
        out["checklist"] = checklist
        out["milestones"] = [{"code": m.code, "label": m.label, "label_hi": m.label_hi, "status": m.status,
                              "expected_by_pod": m.expected_by_pod} for m in res.milestones]
        out["recent_checkins"] = [obs_public(o) for o in own_obs]
        out["journey"] = [{"at": e.occurred_at.isoformat(), "title": e.title, "phase": e.phase, "type": e.event_type} for e in events]
    if allow("discharge_instructions"):
        out["discharge_instructions"] = {"en": dis.instructions_en, "hi": dis.instructions_hi} if dis else None
    if allow("appointments"):
        out["appointments"] = [{"at": a.scheduled_at.isoformat(), "kind": a.kind, "location": a.location, "status": a.status} for a in appts]
    return out


class CheckinIn(BaseModel):
    pain_score: Optional[int] = Field(None, ge=0, le=10)
    pain_tool: Optional[Literal["NRS", "FLACC", "FACES"]] = None
    ponv: Optional[int] = Field(None, ge=0, le=3)
    oral_intake: Optional[int] = Field(None, ge=0, le=3)
    mobility_level: Optional[int] = Field(None, ge=0, le=3)
    sleep_quality: Optional[int] = Field(None, ge=0, le=3)
    wound_status: Optional[Literal["clean", "ooze", "discharge", "bleeding", "not_assessed"]] = None
    temp: Optional[float] = Field(None, ge=34, le=43)
    fever_reported: Optional[bool] = None
    wound_pain_increasing: Optional[bool] = None
    bleeding: Optional[bool] = None
    breathless: Optional[bool] = None
    confusion: Optional[bool] = None
    chest_pain: Optional[bool] = None
    calf_pain: Optional[bool] = None
    notes: Optional[str] = Field(None, max_length=1000)


def submit_checkin(db: Session, patient: Patient, body: CheckinIn, user: User, source: str, lang: str, request: Request):
    enc = current_encounter(db, patient.id)
    bedside_parent = source == "caregiver" and patient.is_paediatric and enc is not None and enc.care_setting in {"PACU", "WARD"}
    if enc is None or (enc.care_setting != "HOME" and not bedside_parent):
        raise HTTPException(409, "Home check-ins are available after discharge")
    if enc.care_setting == "HOME" and not active_consent(db, patient.id, "remote_monitoring"):
        raise HTTPException(403, "Remote recovery monitoring consent is not active. You can give consent in Privacy & consent.")
    data = body.model_dump()
    o = record_observation(db, enc, data, source=source, user=user)
    res = run_engine(db, enc)
    created = sync_tasks(db, enc, res)
    flags = [RED_FLAG_LABELS[k] for k in red_flags_in(data)]
    routed = any(f.module == "post_discharge" and f.latest and f.latest.get("at") == o.recorded_at.isoformat() for f in res.flags)
    from ...services.clinical import passport
    passport(db, enc, "home_checkin", "Home check-in submitted" + (" — sent for team review" if routed else ""),
             user=user, patient_visible=True)
    audit.record(db, "portal.checkin", user=user, resource_type="observation", resource_id=o.id, patient_id=patient.id,
                 detail={"routed_for_review": routed, "tasks_created": len(created)}, ip=client_ip(request))
    db.commit()
    tenant = db.get(Tenant, patient.tenant_id)
    lang = lang if lang in MSG else "en"
    return {"saved": True, "routed_for_review": routed, "symptoms_for_review": flags if routed else [],
            "message": MSG[lang]["routed" if routed else "recorded"], "contacts": tenant.escalation_contacts}


# ===================================================================== patient
def _me(db: Session, user: User, request: Request, scope=None) -> Patient:
    if not user.patient_id:
        raise HTTPException(404, "No linked patient record")
    p, _ = get_patient_for(db, user, user.patient_id, ip=client_ip(request), audit_action="portal.view")
    return p


@router.get("/me/recovery")
def my_recovery(request: Request, user: User = Depends(require("self.portal")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    out = recovery_view(db, p)
    db.commit()
    return out


@router.post("/me/checkin")
def my_checkin(body: CheckinIn, request: Request, lang: str = "en", user: User = Depends(require("self.portal")),
               db: Session = Depends(get_db)):
    p = _me(db, user, request)
    return submit_checkin(db, p, body, user, "patient", lang, request)


class LangIn(BaseModel):
    language: Literal["en", "hi"]


@router.put("/me/language")
def set_lang(body: LangIn, request: Request, user: User = Depends(require("self.portal")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    p.preferred_language = body.language
    db.commit()
    return {"ok": True}


# -------------------------------------------------------------- consent (DPDP)
def consents_payload(db: Session, patient: Patient) -> dict:
    purposes = db.execute(select(ProcessingPurpose).where(ProcessingPurpose.tenant_id == patient.tenant_id)).scalars().all()
    records = db.execute(select(ConsentRecord).where(ConsentRecord.patient_id == patient.id).order_by(ConsentRecord.given_at.desc())).scalars().all()
    notice = db.execute(select(PrivacyNotice).where(PrivacyNotice.tenant_id == patient.tenant_id, PrivacyNotice.language == "en")
                        .order_by(PrivacyNotice.published_at.desc())).scalars().first()
    return {
        "notice_version": notice.version if notice else None,
        "purposes": [{"code": x.code, "name": x.name, "name_hi": x.name_hi, "description": x.description,
                      "description_hi": x.description_hi, "lawful_basis": x.lawful_basis, "requires_consent": x.requires_consent,
                      "data_categories": x.data_categories, "retention": x.retention,
                      "active": any(r.purpose_code == x.code and r.status == "active" for r in records)} for x in purposes],
        "history": [{"id": r.id, "purpose_code": r.purpose_code, "status": r.status, "given_at": r.given_at.isoformat(),
                     "withdrawn_at": r.withdrawn_at.isoformat() if r.withdrawn_at else None, "notice_version": r.notice_version,
                     "given_by_relationship": r.given_by_relationship, "data_categories": r.data_categories,
                     "method": r.method} for r in records],
    }


class ConsentIn(BaseModel):
    purpose_code: str
    notice_version: str


def give_consent(db: Session, patient: Patient, body: ConsentIn, user: User, relationship: str, request: Request,
                 guardian_verification: Optional[dict] = None):
    purpose = db.execute(select(ProcessingPurpose).where(ProcessingPurpose.tenant_id == patient.tenant_id,
                                                         ProcessingPurpose.code == body.purpose_code)).scalars().first()
    if purpose is None or not purpose.requires_consent:
        raise HTTPException(400, "This purpose does not use consent as its basis")
    if active_consent(db, patient.id, purpose.code):
        raise HTTPException(409, "Consent already active")
    if patient.is_paediatric and relationship != "guardian":
        raise HTTPException(403, "Consent for a child must be given by a verified parent or lawful guardian")
    rec = ConsentRecord(tenant_id=patient.tenant_id, patient_id=patient.id, purpose_code=purpose.code,
                        data_categories=purpose.data_categories, notice_version=body.notice_version, given_by_user_id=user.id,
                        given_by_relationship=relationship, guardian_verification=guardian_verification)
    db.add(rec)
    db.flush()
    audit.record(db, "consent.give", user=user, resource_type="consent", resource_id=rec.id, patient_id=patient.id,
                 detail={"purpose": purpose.code, "notice_version": body.notice_version, "relationship": relationship},
                 ip=client_ip(request))
    db.commit()
    return {"id": rec.id}


def withdraw_consent(db: Session, patient: Patient, cid: str, user: User, reason: Optional[str], request: Request):
    rec = db.get(ConsentRecord, cid)
    if rec is None or rec.patient_id != patient.id or rec.status != "active":
        raise HTTPException(404, "Active consent not found")
    rec.status, rec.withdrawn_at, rec.withdrawn_by, rec.withdrawal_reason = "withdrawn", utcnow(), user.id, reason
    effects = []
    if rec.purpose_code == "caregiver_sharing":
        for link in db.execute(select(CaregiverLink).where(CaregiverLink.patient_id == patient.id, CaregiverLink.revoked_at.is_(None),
                                                           CaregiverLink.is_guardian.is_(False))).scalars():
            link.revoked_at, link.revoked_by = utcnow(), user.id
            effects.append("Caregiver access revoked")
    if rec.purpose_code == "remote_monitoring":
        effects.append("Home check-ins paused; your team will contact you through standard follow-up")
    if rec.purpose_code == "research_deidentified":
        effects.append("Your data will be excluded from future de-identified quality exports")
    audit.record(db, "consent.withdraw", user=user, resource_type="consent", resource_id=rec.id, patient_id=patient.id,
                 detail={"purpose": rec.purpose_code, "effects": effects}, ip=client_ip(request))
    db.commit()
    return {"ok": True, "effects": effects}


@router.get("/me/consents")
def my_consents(request: Request, user: User = Depends(require("consent.manage_own")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    db.commit()
    return consents_payload(db, p)


@router.post("/me/consents")
def my_give(body: ConsentIn, request: Request, user: User = Depends(require("consent.manage_own")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    return give_consent(db, p, body, user, "self", request)


class WithdrawIn(BaseModel):
    reason: Optional[str] = Field(None, max_length=1000)


@router.post("/me/consents/{cid}/withdraw")
def my_withdraw(cid: str, body: WithdrawIn, request: Request, user: User = Depends(require("consent.manage_own")),
                db: Session = Depends(get_db)):
    p = _me(db, user, request)
    return withdraw_consent(db, p, cid, user, body.reason, request)


@router.get("/me/privacy-notice")
def privacy_notice(lang: str = "en", user: User = Depends(require("self.portal")), db: Session = Depends(get_db)):
    n = db.execute(select(PrivacyNotice).where(PrivacyNotice.tenant_id == user.tenant_id, PrivacyNotice.language == lang)
                   .order_by(PrivacyNotice.published_at.desc())).scalars().first()
    if not n:
        raise HTTPException(404, "No notice")
    return {"version": n.version, "title": n.title, "body": n.body, "legal_review_status": n.legal_review_status}


# -------------------------------------------------------------- caregiver sharing (patient-controlled)
class CaregiverGrantIn(BaseModel):
    caregiver_username: str
    relationship_label: str = Field(min_length=2, max_length=60)
    scopes: list[str]


def _links(db, patient_id):
    out = []
    for link in db.execute(select(CaregiverLink).where(CaregiverLink.patient_id == patient_id).order_by(CaregiverLink.granted_at.desc())).scalars():
        u = db.get(User, link.caregiver_user_id)
        out.append({"id": link.id, "caregiver": u.display_name if u else None, "username": u.username if u else None,
                    "relationship": link.relationship_label, "is_guardian": link.is_guardian, "scopes": link.scopes,
                    "granted_at": link.granted_at.isoformat(), "revoked_at": link.revoked_at.isoformat() if link.revoked_at else None,
                    "verification_status": link.verification_status})
    return out


@router.get("/me/caregivers")
def my_caregivers(request: Request, user: User = Depends(require("consent.manage_own")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    db.commit()
    return {"links": _links(db, p.id), "available_scopes": {k: v for k, v in CAREGIVER_SCOPES.items() if k != "manage_consents"}}


@router.post("/me/caregivers")
def grant_caregiver(body: CaregiverGrantIn, request: Request, user: User = Depends(require("consent.manage_own")),
                    db: Session = Depends(get_db)):
    p = _me(db, user, request)
    if not active_consent(db, p.id, "caregiver_sharing"):
        raise HTTPException(403, "Give 'caregiver sharing' consent first")
    bad = [s for s in body.scopes if s not in CAREGIVER_SCOPES or s == "manage_consents"]
    if bad or not body.scopes:
        raise HTTPException(400, f"Invalid scopes: {bad}")
    cg = db.execute(select(User).where(User.username == body.caregiver_username.lower(), User.role == "caregiver",
                                       User.tenant_id == p.tenant_id, User.is_active.is_(True))).scalars().first()
    if cg is None:
        raise HTTPException(404, "No active caregiver account with that username at this hospital")
    link = CaregiverLink(tenant_id=p.tenant_id, patient_id=p.id, caregiver_user_id=cg.id, relationship_label=body.relationship_label,
                         scopes=body.scopes, granted_by_user_id=user.id)
    db.add(link)
    db.flush()
    audit.record(db, "caregiver.grant", user=user, resource_type="caregiver_link", resource_id=link.id, patient_id=p.id,
                 detail={"caregiver": cg.username, "scopes": body.scopes}, ip=client_ip(request))
    db.commit()
    return {"id": link.id}


@router.post("/me/caregivers/{lid}/revoke")
def revoke_caregiver(lid: str, request: Request, user: User = Depends(require("consent.manage_own")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    link = db.get(CaregiverLink, lid)
    if link is None or link.patient_id != p.id or link.revoked_at:
        raise HTTPException(404, "Active link not found")
    if link.is_guardian:
        raise HTTPException(403, "Guardian authority is managed by the hospital's verification process")
    link.revoked_at, link.revoked_by = utcnow(), user.id
    audit.record(db, "caregiver.revoke", user=user, resource_type="caregiver_link", resource_id=link.id, patient_id=p.id,
                 ip=client_ip(request))
    db.commit()
    return {"ok": True}


# -------------------------------------------------------------- data principal rights
class RightsIn(BaseModel):
    request_type: Literal["access", "correction", "erasure", "grievance", "nomination"]
    details: str = Field(min_length=5, max_length=4000)


@router.get("/me/rights-requests")
def my_rights(request: Request, user: User = Depends(require("rights.request")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    db.commit()
    return [{"id": r.id, "type": r.request_type, "details": r.details, "status": r.status, "response": r.response,
             "created_at": r.created_at.isoformat(), "due_by": r.due_by.isoformat() if r.due_by else None}
            for r in db.execute(select(DataRightsRequest).where(DataRightsRequest.patient_id == p.id)
                                .order_by(DataRightsRequest.created_at.desc())).scalars()]


@router.post("/me/rights-requests")
def new_rights(body: RightsIn, request: Request, user: User = Depends(require("rights.request")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    r = DataRightsRequest(tenant_id=p.tenant_id, patient_id=p.id, requested_by=user.id, request_type=body.request_type,
                          details=body.details, due_by=utcnow() + timedelta(days=30))
    if body.request_type == "erasure":
        r.response = ("Received. Erasure will be assessed against legal record-retention obligations for health records; "
                      "you will be told what can and cannot be erased and why.")
    db.add(r)
    db.flush()
    audit.record(db, "rights.request", user=user, resource_type="rights_request", resource_id=r.id, patient_id=p.id,
                 detail={"type": body.request_type}, ip=client_ip(request))
    db.commit()
    return {"id": r.id, "status": r.status, "due_by": r.due_by.isoformat()}


@router.get("/me/data-export")
def my_export(request: Request, user: User = Depends(require("rights.request")), db: Session = Depends(get_db)):
    """Right of access: a machine-readable summary of the personal data RECOVER AI holds about the patient."""
    p = _me(db, user, request)
    encs = db.execute(select(Encounter).where(Encounter.patient_id == p.id)).scalars().all()
    data = {
        "generated_at": utcnow().isoformat(), "data_origin": p.data_origin,
        "identity": {"hospital_id": p.mrn, "label": p.display_label, "age": p.age_years, "sex": p.sex,
                     "preferred_language": p.preferred_language, "abha_address": p.abha_address},
        "episodes": [{"procedure": e.procedure, "surgery_at": e.surgery_at.isoformat(), "care_setting": e.care_setting,
                      "discharged_at": e.discharged_at.isoformat() if e.discharged_at else None} for e in encs],
        "observations": [obs_public(o) for o in db.execute(select(Observation).where(Observation.patient_id == p.id)).scalars()],
        "consents": consents_payload(db, p)["history"],
        "caregiver_links": _links(db, p.id),
        "note": "Clinical notes are available through the hospital's medical records access process.",
    }
    audit.record(db, "rights.data_export", user=user, patient_id=p.id, ip=client_ip(request), commit=True)
    return Response(json.dumps(data, indent=2, ensure_ascii=False, default=str), media_type="application/json",
                    headers={"Content-Disposition": f"attachment; filename=recover-ai-my-data-{p.mrn}.json"})


# -------------------------------------------------------------- ABDM (mock HIE-CM) consent decisions
@router.get("/me/abdm/consent-requests")
def my_abdm_requests(request: Request, user: User = Depends(require("abdm.consent_decide")), db: Session = Depends(get_db)):
    p = _me(db, user, request)
    db.commit()
    return [{"id": r.id, "requester": r.requester_name, "purpose": r.purpose_code, "hi_types": r.hi_types, "status": r.status,
             "date_from": r.date_from.isoformat(), "date_to": r.date_to.isoformat(), "expires_at": r.expires_at.isoformat(),
             "requested_at": r.requested_at.isoformat(), "mode": r.mode}
            for r in db.execute(select(AbdmConsentRequest).where(AbdmConsentRequest.patient_id == p.id)
                                .order_by(AbdmConsentRequest.requested_at.desc())).scalars()]


class DecideIn(BaseModel):
    decision: Literal["GRANTED", "DENIED", "REVOKED"]


@router.post("/me/abdm/consent-requests/{rid}/decide")
def decide(rid: str, body: DecideIn, request: Request, user: User = Depends(require("abdm.consent_decide")),
           db: Session = Depends(get_db)):
    p = _me(db, user, request)
    from ...integrations.abdm.hiecm_adapter import get_hiecm
    out = get_hiecm().decide(db, p, rid, body.decision, user)
    audit.record(db, "abdm.consent_decision", user=user, resource_type="abdm_consent", resource_id=rid, patient_id=p.id,
                 detail={"decision": body.decision, "mode": "mock"}, ip=client_ip(request))
    db.commit()
    return out


# ===================================================================== caregiver
def _cg_patient(db, user, pid, request, scope=None) -> tuple[Patient, CaregiverLink]:
    p, _ = get_patient_for(db, user, pid, scope=scope, ip=client_ip(request), audit_action="caregiver.view")
    from ...services.access import caregiver_link
    return p, caregiver_link(db, user, pid)


@router.get("/caregiver/patients")
def cg_patients(user: User = Depends(require("caregiver.portal")), db: Session = Depends(get_db)):
    out = []
    for link in db.execute(select(CaregiverLink).where(CaregiverLink.caregiver_user_id == user.id,
                                                       CaregiverLink.revoked_at.is_(None))).scalars():
        p = db.get(Patient, link.patient_id)
        if p.tenant_id != user.tenant_id:
            continue
        enc = current_encounter(db, p.id)
        out.append({"patient_id": p.id, "label": p.display_label, "age": p.age_years, "paediatric": p.is_paediatric,
                    "relationship": link.relationship_label, "is_guardian": link.is_guardian, "scopes": link.scopes,
                    "verification_status": link.verification_status,
                    "care_setting": enc.care_setting if enc else None, "procedure": enc.procedure if enc else None})
    return out


@router.get("/caregiver/patients/{pid}/recovery")
def cg_recovery(pid: str, request: Request, user: User = Depends(require("caregiver.portal")), db: Session = Depends(get_db)):
    p, link = _cg_patient(db, user, pid, request)
    out = recovery_view(db, p, set(link.scopes or []))
    out["scopes"] = link.scopes
    out["is_guardian"] = link.is_guardian
    if p.is_paediatric and out.get("encounter") and out["encounter"]["care_setting"] in {"PACU", "WARD"}:
        out["checkin_enabled"] = "report_symptoms" in (link.scopes or [])
        out["bedside_mode"] = True
    elif "report_symptoms" not in (link.scopes or []):
        out["checkin_enabled"] = False
    db.commit()
    return out


@router.post("/caregiver/patients/{pid}/checkin")
def cg_checkin(pid: str, body: CheckinIn, request: Request, lang: str = "en", user: User = Depends(require("caregiver.portal")),
               db: Session = Depends(get_db)):
    p, _ = _cg_patient(db, user, pid, request, scope="report_symptoms")
    return submit_checkin(db, p, body, user, "caregiver", lang, request)


@router.get("/caregiver/patients/{pid}/consents")
def cg_consents(pid: str, request: Request, user: User = Depends(require("caregiver.portal")), db: Session = Depends(get_db)):
    p, _ = _cg_patient(db, user, pid, request, scope="manage_consents")
    db.commit()
    return consents_payload(db, p)


@router.post("/caregiver/patients/{pid}/consents")
def cg_give(pid: str, body: ConsentIn, request: Request, user: User = Depends(require("caregiver.portal")), db: Session = Depends(get_db)):
    p, link = _cg_patient(db, user, pid, request, scope="manage_consents")
    return give_consent(db, p, body, user, "guardian", request, guardian_verification={
        "link_id": link.id, "verification_status": link.verification_status, "method": link.verification_method,
        "verified_by": link.verified_by, "verified_at": link.verified_at.isoformat() if link.verified_at else None})


@router.post("/caregiver/patients/{pid}/consents/{cid}/withdraw")
def cg_withdraw(pid: str, cid: str, body: WithdrawIn, request: Request, user: User = Depends(require("caregiver.portal")),
                db: Session = Depends(get_db)):
    p, _ = _cg_patient(db, user, pid, request, scope="manage_consents")
    return withdraw_consent(db, p, cid, user, body.reason, request)
