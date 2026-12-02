"""Applies ABDM (NRCeS FHIR Implementation Guide for ABDM) profiles to RECOVER AI
FHIR resources and builds a DischargeSummaryRecord-style document bundle.

Profile canonical URLs follow https://nrces.in/ndhm/fhir/r4/StructureDefinition/<Name>.
Conformance must be checked with the official IG validator package for the IG
version in force at certification time; RECOVER AI's tests perform structural
FHIR validation only.
"""
from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy.orm import Session

from ...interop import fhir_mapper as fm
from ...models import Encounter, Patient, Tenant, User, utcnow

NRCES = "https://nrces.in/ndhm/fhir/r4/StructureDefinition/"
PROFILES = {"Patient": "Patient", "Organization": "Organization", "Practitioner": "Practitioner", "Encounter": "Encounter",
            "Observation": "ObservationVitalSigns", "Procedure": "Procedure", "CarePlan": "CarePlan",
            "DocumentReference": "DocumentReference", "Composition": "DischargeSummaryRecord", "Bundle": "DocumentBundle"}


def with_profile(res: dict[str, Any]) -> dict[str, Any]:
    prof = PROFILES.get(res["resourceType"])
    if prof:
        res.setdefault("meta", {})["profile"] = [NRCES + prof]
    return res


def discharge_summary_bundle(db: Session, enc: Encounter, pathway: dict) -> dict[str, Any]:
    tenant, patient = db.get(Tenant, enc.tenant_id), db.get(Patient, enc.patient_id)

    author = db.get(User, enc.consultant_id) if enc.consultant_id else None
    coll = fm.encounter_bundle(db, enc, pathway)
    resources = [with_profile(e["resource"]) for e in coll["entry"]]
    obs_refs = [fm.full_url("Observation", r["id"]) for r in resources if r["resourceType"] == "Observation"]
    comp_id = uuid.uuid4().hex
    composition = with_profile({
        "resourceType": "Composition", "id": comp_id, "status": "final",
        "type": {"coding": [{"system": fm.SNOMED, "code": "373942005", "display": "Discharge summary"}], "text": "Discharge summary"},
        "subject": {"reference": fm.full_url("Patient", patient.id)},
        "encounter": {"reference": fm.full_url("Encounter", enc.id)},
        "date": utcnow().replace(microsecond=0).isoformat() + "Z",
        "author": [{"reference": fm.full_url("Practitioner", author.id)}] if author else [{"display": "RECOVER AI (synthetic demo)"}],
        "title": "Discharge summary — RECOVER AI synthetic demonstration",
        "custodian": {"reference": fm.full_url("Organization", tenant.id)},
        "section": [
            {"title": "Procedures", "code": {"coding": [{"system": fm.SNOMED, "code": "1003640003", "display": "History of past procedure section"}]},
             "entry": [{"reference": fm.full_url("Procedure", f"proc-{enc.id}")}]},
            {"title": "Vital signs", "code": {"coding": [{"system": fm.SNOMED, "code": "1184593002", "display": "Vital sign document section"}]},
             "entry": [{"reference": r} for r in obs_refs[:40]] or [{"display": "None recorded"}]},
            {"title": "Care plan", "code": {"coding": [{"system": fm.SNOMED, "code": "734163000", "display": "Care plan"}]},
             "entry": [{"reference": fm.full_url("CarePlan", f"cp-{enc.id}")}]},
            {"title": "Clinical summary", "text": {"status": "generated",
             "div": f"<div xmlns=\"http://www.w3.org/1999/xhtml\">{fm.discharge_note_text(db, enc)}</div>"}},
        ],
    })
    entries = [{"fullUrl": fm.full_url("Composition", comp_id), "resource": composition}] + \
              [{"fullUrl": fm.full_url(r["resourceType"], r["id"]), "resource": r} for r in resources]
    # Rewrite literal references to the bundle's urn:uuid fullUrls
    for e in entries:
        _rewrite_refs(e["resource"])
    return with_profile({"resourceType": "Bundle", "id": uuid.uuid4().hex, "type": "document",
                         "timestamp": utcnow().replace(microsecond=0).isoformat() + "Z",
                         "identifier": {"system": "https://recover.ai/bundle", "value": uuid.uuid4().hex},
                         "meta": {"security": [{"system": "http://terminology.hl7.org/CodeSystem/v3-Confidentiality", "code": "V", "display": "very restricted"}],
                                  "tag": [{"system": "https://recover.ai/fhir/tags", "code": patient.data_origin}]},
                         "entry": entries})


def _rewrite_refs(obj):
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == "reference" and isinstance(v, str) and "/" in v and not v.startswith("urn:"):
                rtype, rid = v.split("/", 1)
                obj[k] = fm.full_url(rtype, rid)
            else:
                _rewrite_refs(v)
    elif isinstance(obj, list):
        for x in obj:
            _rewrite_refs(x)
