"""HL7 FHIR R4 mapping for RECOVER AI records.

Produces plain-JSON FHIR resources. Generic mapping lives here; ABDM-specific
profiles (NRCeS FHIR IG for ABDM) are applied by ``integrations/abdm/fhir_adapter``.
Codes: LOINC for vital signs (as used by the FHIR vital-signs profile), SNOMED CT
for document types where the ABDM IG requires it. Any terminology binding must be
reviewed against the current IG version before certification.
"""
from __future__ import annotations

import uuid
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (CareTeamMember, ClinicalNote, DischargeRecord, Encounter, Handover, Observation, Patient,
                      Tenant, User, Ward)

LOINC = "http://loinc.org"
SNOMED = "http://snomed.info/sct"
UCUM = "http://unitsofmeasure.org"
OBS_CAT = "http://terminology.hl7.org/CodeSystem/observation-category"

VITALS = {
    "hr": ("8867-4", "Heart rate", "/min", "beats/minute"),
    "rr": ("9279-1", "Respiratory rate", "/min", "breaths/minute"),
    "spo2": ("59408-5", "Oxygen saturation in Arterial blood by Pulse oximetry", "%", "%"),
    "temp": ("8310-5", "Body temperature", "Cel", "°C"),
    "pain_score": ("72514-3", "Pain severity - 0-10 verbal numeric rating [Score] - Reported", "{score}", "score"),
}
BP = ("85354-9", "Blood pressure panel with all children optional")
SBP = ("8480-6", "Systolic blood pressure")
DBP = ("8462-4", "Diastolic blood pressure")

SETTING_CLASS = {"PACU": ("IMP", "inpatient encounter"), "WARD": ("IMP", "inpatient encounter"),
                 "HOME": ("HH", "home health"), "CLOSED": ("AMB", "ambulatory")}


def full_url(rtype: str, rid: str) -> str:
    """Deterministic RFC 4122 UUID URN for a resource inside a bundle."""
    return "urn:uuid:" + str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://recover.ai/fhir/{rtype}/{rid}"))


def _ref(rtype: str, rid: str) -> dict:
    return {"reference": f"{rtype}/{rid}"}


def _dt(d) -> Optional[str]:
    return d.replace(microsecond=0).isoformat() + "Z" if d else None


def patient_resource(p: Patient, tenant: Tenant) -> dict[str, Any]:
    res = {
        "resourceType": "Patient", "id": p.id,
        "meta": {"tag": [{"system": "https://recover.ai/fhir/tags", "code": p.data_origin, "display": f"{p.data_origin} data"}]},
        "identifier": [{"type": {"coding": [{"system": "http://terminology.hl7.org/CodeSystem/v2-0203", "code": "MR",
                                             "display": "Medical record number"}]},
                        "system": f"https://recover.ai/{tenant.code}/mrn", "value": p.mrn}],
        "name": [{"text": p.display_label}],
        "gender": {"male": "male", "female": "female"}.get(p.sex, "unknown"),
        "communication": [{"language": {"coding": [{"system": "urn:ietf:bcp:47", "code": p.preferred_language}]}}],
    }
    if p.abha_address:
        res["identifier"].append({"system": "https://healthid.abdm.gov.in", "value": p.abha_address,
                                  "type": {"text": "ABHA address"}})
    return res


def organization_resource(t: Tenant) -> dict[str, Any]:
    org = {"resourceType": "Organization", "id": t.id, "name": t.name,
           "identifier": [{"system": "https://recover.ai/tenant", "value": t.code}]}
    if t.hfr_id:
        org["identifier"].append({"system": "https://facility.abdm.gov.in", "value": t.hfr_id})
    return org


def practitioner_resource(u: User) -> dict[str, Any]:
    pr = {"resourceType": "Practitioner", "id": u.id, "name": [{"text": u.display_name}],
          "identifier": [{"system": "https://recover.ai/staff", "value": u.username}]}
    if u.hpr_id:
        pr["identifier"].append({"system": "https://doctor.ndhm.gov.in", "value": u.hpr_id})
    return pr


def encounter_resource(e: Encounter, ward: Optional[Ward]) -> dict[str, Any]:
    code, disp = SETTING_CLASS.get(e.care_setting, ("IMP", "inpatient encounter"))
    res = {
        "resourceType": "Encounter", "id": e.id,
        "status": "finished" if e.status != "active" else ("in-progress" if e.care_setting in {"PACU", "WARD"} else "onleave"),
        "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": code, "display": disp},
        "subject": _ref("Patient", e.patient_id),
        "period": {"start": _dt(e.surgery_at), **({"end": _dt(e.discharged_at)} if e.discharged_at else {})},
        "serviceProvider": _ref("Organization", e.tenant_id),
    }
    if ward:
        res["location"] = [{"location": {"display": ward.name}}]
    return res


def procedure_resource(e: Encounter) -> dict[str, Any]:
    return {"resourceType": "Procedure", "id": f"proc-{e.id}", "status": "completed", "code": {"text": e.procedure},
            "subject": _ref("Patient", e.patient_id), "encounter": _ref("Encounter", e.id),
            "performedDateTime": _dt(e.surgery_at),
            "note": [{"text": f"Anaesthesia: {e.anaesthesia_type}"}] if e.anaesthesia_type else []}


def observation_resources(o: Observation) -> list[dict[str, Any]]:
    out = []
    base = {"status": "final" if o.status == "final" else "amended",
            "category": [{"coding": [{"system": OBS_CAT, "code": "vital-signs", "display": "Vital Signs"}]}],
            "subject": _ref("Patient", o.patient_id), "encounter": _ref("Encounter", o.encounter_id),
            "effectiveDateTime": _dt(o.recorded_at)}
    for field, (code, display, ucum, unit) in VITALS.items():
        v = getattr(o, field)
        if v is None:
            continue
        r = {"resourceType": "Observation", "id": f"{o.id}-{field.replace('_', '-')}", **base,
             "code": {"coding": [{"system": LOINC, "code": code, "display": display}], "text": display},
             "valueQuantity": {"value": v, "unit": unit, "system": UCUM, "code": ucum}}
        if field == "pain_score":
            r["category"] = [{"coding": [{"system": OBS_CAT, "code": "survey", "display": "Survey"}]}]
            if o.pain_tool and o.pain_tool != "NRS":
                r["note"] = [{"text": f"Assessed with {o.pain_tool} tool (0–10)."}]
        out.append(r)
    if o.sbp is not None or o.dbp is not None:
        comps = []
        if o.sbp is not None:
            comps.append({"code": {"coding": [{"system": LOINC, "code": SBP[0], "display": SBP[1]}]},
                          "valueQuantity": {"value": o.sbp, "unit": "mmHg", "system": UCUM, "code": "mm[Hg]"}})
        if o.dbp is not None:
            comps.append({"code": {"coding": [{"system": LOINC, "code": DBP[0], "display": DBP[1]}]},
                          "valueQuantity": {"value": o.dbp, "unit": "mmHg", "system": UCUM, "code": "mm[Hg]"}})
        out.append({"resourceType": "Observation", "id": f"{o.id}-bp", **base,
                    "code": {"coding": [{"system": LOINC, "code": BP[0], "display": BP[1]}], "text": "Blood pressure"},
                    "component": comps})
    func = []
    if o.mobility_level is not None:
        func.append(("Mobility level (RECOVER AI ordinal 0–3)", o.mobility_level))
    if o.oral_intake is not None:
        func.append(("Oral intake level (RECOVER AI ordinal 0–3)", o.oral_intake))
    if o.ponv is not None:
        func.append(("PONV level (RECOVER AI ordinal 0–3)", o.ponv))
    for i, (label, val) in enumerate(func):
        out.append({"resourceType": "Observation", "id": f"{o.id}-fn{i}", **base,
                    "category": [{"coding": [{"system": OBS_CAT, "code": "survey", "display": "Survey"}]}],
                    "code": {"text": label}, "valueInteger": int(val)})
    return out


def provenance_resource(target_refs: list[str], who: Optional[User], activity: str, at) -> dict[str, Any]:
    return {"resourceType": "Provenance", "id": uuid.uuid4().hex,
            "target": [{"reference": r} for r in target_refs], "recorded": _dt(at),
            "activity": {"text": activity},
            "agent": [{"who": _ref("Practitioner", who.id) if who and who.role in {"nurse", "resident", "consultant"} else {"display": "RECOVER AI"}}]}


def careplan_resource(e: Encounter, pathway: dict) -> dict[str, Any]:
    return {"resourceType": "CarePlan", "id": f"cp-{e.id}", "status": "active" if e.status == "active" else "completed",
            "intent": "plan", "title": pathway.get("name"), "subject": _ref("Patient", e.patient_id),
            "encounter": _ref("Encounter", e.id),
            "description": f"Recovery pathway {pathway.get('code')} (governance status: {pathway.get('governance_status')})",
            "activity": [{"detail": {"status": "not-started", "description": m["label"]}} for m in pathway.get("milestones", [])]}


def careteam_resource(db: Session, e: Encounter) -> dict[str, Any]:
    parts = []
    for m in db.execute(select(CareTeamMember).where(CareTeamMember.encounter_id == e.id)).scalars():
        parts.append({"role": [{"text": m.team_role}], "member": _ref("Practitioner", m.user_id)})
    return {"resourceType": "CareTeam", "id": f"ct-{e.id}", "status": "active", "subject": _ref("Patient", e.patient_id),
            "encounter": _ref("Encounter", e.id), "participant": parts}


def document_reference(h: Handover) -> dict[str, Any]:
    import base64
    text = f"S: {h.situation}\nB: {h.background}\nA: {h.assessment}\nR: {h.recommendation}"
    return {"resourceType": "DocumentReference", "id": f"dr-{h.id}", "status": "current",
            "type": {"text": f"SBAR handover ({h.handover_type})"}, "subject": _ref("Patient", h.patient_id),
            "date": _dt(h.signed_at or h.created_at),
            "content": [{"attachment": {"contentType": "text/plain", "data": base64.b64encode(text.encode()).decode()}}],
            "context": {"encounter": [_ref("Encounter", h.encounter_id)]}}


def encounter_bundle(db: Session, e: Encounter, pathway: dict) -> dict[str, Any]:
    """FHIR 'collection' bundle of a full recovery episode (synthetic demo exchange)."""
    tenant = db.get(Tenant, e.tenant_id)
    p = db.get(Patient, e.patient_id)
    ward = db.get(Ward, e.ward_id) if e.ward_id else None
    res: list[dict] = [patient_resource(p, tenant), organization_resource(tenant), encounter_resource(e, ward),
                       procedure_resource(e), careplan_resource(e, pathway), careteam_resource(db, e)]
    for uid in {e.consultant_id, e.resident_id, e.primary_nurse_id} - {None}:
        res.append(practitioner_resource(db.get(User, uid)))
    obs = db.execute(select(Observation).where(Observation.encounter_id == e.id, Observation.status == "final")).scalars().all()
    obs_ids = []
    for o in obs:
        for r in observation_resources(o):
            res.append(r)
            obs_ids.append(f"Observation/{r['id']}")
    for h in db.execute(select(Handover).where(Handover.encounter_id == e.id, Handover.status == "signed")).scalars():
        res.append(document_reference(h))
    if obs_ids:
        res.append(provenance_resource(obs_ids[:50], None, "Exported from RECOVER AI", e.surgery_at))
    return {"resourceType": "Bundle", "id": uuid.uuid4().hex, "type": "collection",
            "meta": {"tag": [{"system": "https://recover.ai/fhir/tags", "code": p.data_origin}]},
            "entry": [{"fullUrl": full_url(r["resourceType"], r["id"]), "resource": r} for r in res]}


def discharge_note_text(db: Session, e: Encounter) -> str:
    d = db.execute(select(DischargeRecord).where(DischargeRecord.encounter_id == e.id)).scalars().first()
    reviews = db.execute(select(ClinicalNote).where(ClinicalNote.encounter_id == e.id, ClinicalNote.status == "signed",
                                                    ClinicalNote.note_type == "consultant_review")).scalars().all()
    parts = [f"Procedure: {e.procedure}."]
    if reviews:
        parts.append("Consultant review: " + reviews[-1].assessment)
    if d and d.approval_note:
        parts.append("Discharge decision note: " + d.approval_note)
    if d and d.instructions_en:
        parts.append("Instructions: " + d.instructions_en)
    return " ".join(parts)
