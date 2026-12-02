"""Inbound FHIR import from a hospital system with validation, duplicate
detection, idempotency, provenance and audit."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ...models import CareTeamMember, Encounter, ExchangeLog, Patient, Tenant, User, Ward
from ...services import audit
from ...services.clinical import passport, record_observation
from .base import PermanentIntegrationError, map_code


def structural_validate(bundle: dict[str, Any]) -> list[str]:
    errors = []
    try:
        from fhir.resources.R4B.bundle import Bundle
        Bundle.model_validate(bundle)
    except ImportError:  # pragma: no cover
        pass
    except Exception as exc:
        errors.append(f"FHIR structural validation failed: {str(exc)[:300]}")
    kinds = [e.get("resource", {}).get("resourceType") for e in bundle.get("entry", [])]
    if kinds.count("Patient") != 1 or kinds.count("Encounter") != 1:
        errors.append("Bundle must contain exactly one Patient and one Encounter")
    return errors


def _ext(res, suffix):
    for e in res.get("extension", []):
        if e["url"].endswith(suffix):
            return e.get("valueString") or e.get("valueInteger")
    return None


def import_episode(db: Session, tenant: Tenant, bundle: dict[str, Any], idempotency_key: str, actor: User,
                   attempts: int = 1, ward: Ward | None = None) -> dict[str, Any]:
    digest = hashlib.sha256(json.dumps(bundle, sort_keys=True).encode()).hexdigest()
    prior = db.execute(select(ExchangeLog).where(ExchangeLog.tenant_id == tenant.id,
                                                 ExchangeLog.idempotency_key == idempotency_key)).scalars().first()
    if prior:
        return {"status": "idempotent_replay", "original_status": prior.status, "summary": prior.summary}
    errors = structural_validate(bundle)
    if errors:
        db.add(ExchangeLog(tenant_id=tenant.id, system="HMIS", direction="inbound", operation="import_episode",
                           idempotency_key=idempotency_key, status="rejected", attempts=attempts, error="; ".join(errors),
                           payload_digest=digest, actor_id=actor.id))
        audit.record(db, "ehr.import_rejected", user=actor, outcome="denied", detail={"errors": errors})
        db.commit()
        raise PermanentIntegrationError("; ".join(errors))
    entries = [e["resource"] for e in bundle["entry"]]
    pr = next(r for r in entries if r["resourceType"] == "Patient")
    er = next(r for r in entries if r["resourceType"] == "Encounter")
    mrn = pr["identifier"][0]["value"]
    existing = db.execute(select(Patient).where(Patient.tenant_id == tenant.id, Patient.mrn == mrn)).scalars().first()
    if existing:
        db.add(ExchangeLog(tenant_id=tenant.id, system="HMIS", direction="inbound", operation="import_episode",
                           idempotency_key=idempotency_key, status="duplicate", attempts=attempts, patient_id=existing.id,
                           summary={"mrn": mrn, "action": "skipped — patient already registered"}, payload_digest=digest, actor_id=actor.id))
        audit.record(db, "ehr.import_duplicate", user=actor, patient_id=existing.id, detail={"mrn": mrn})
        db.commit()
        return {"status": "duplicate", "patient_id": existing.id, "mrn": mrn}
    origin = next((t["code"] for t in bundle.get("meta", {}).get("tag", []) if t.get("system", "").endswith("/tags")), "unknown")
    p = Patient(tenant_id=tenant.id, mrn=mrn, display_label=pr.get("name", [{}])[0].get("text", mrn),
                age_years=int(_ext(pr, "age-years") or 40), sex=pr.get("gender", "unknown"), data_origin=origin,
                scenario="Imported from synthetic HMIS via FHIR")
    db.add(p)
    db.flush()
    start = datetime.fromisoformat(er["period"]["start"].replace("Z", ""))
    pacu = ward or db.execute(select(Ward).where(Ward.tenant_id == tenant.id, Ward.care_setting == "PACU")).scalars().first()
    enc = Encounter(tenant_id=tenant.id, patient_id=p.id, procedure=_ext(er, "procedure") or "Procedure (not specified)",
                    specialty=_ext(er, "specialty") or "General & abdominal surgery", pathway_code=_ext(er, "pathway") or "GEN-ABD-MAJOR",
                    anaesthesia_type=_ext(er, "anaesthesia"), surgery_at=start, care_setting="PACU", setting_since=start,
                    ward_id=pacu.id if pacu else None)
    db.add(enc)
    db.flush()
    enc.patient = p
    imported, unmapped = 0, []
    by_time: dict[str, dict] = {}
    for r in entries:
        if r["resourceType"] != "Observation":
            continue
        c = r["code"]["coding"][0]
        field = map_code(c["system"], c["code"])
        if not field:
            unmapped.append(c["code"])
            continue
        by_time.setdefault(r["effectiveDateTime"], {})[field] = r["valueQuantity"]["value"]
    for ts, values in by_time.items():
        o = record_observation(db, enc, values, source="ehr_import", user=None,
                               recorded_at=datetime.fromisoformat(ts.replace("Z", "")))
        o.notes = f"Imported from HMIS bundle {bundle.get('id')} (provenance: {idempotency_key})"
        imported += 1
    passport(db, enc, "admission", f"Registered from HMIS ({mrn}) via FHIR import", user=actor, patient_visible=False)
    summary = {"mrn": mrn, "patient_id": p.id, "encounter_id": enc.id, "observation_sets": imported, "unmapped_codes": unmapped}
    db.add(ExchangeLog(tenant_id=tenant.id, system="HMIS", direction="inbound", operation="import_episode",
                       idempotency_key=idempotency_key, status="success", attempts=attempts, patient_id=p.id,
                       summary=summary, payload_digest=digest, actor_id=actor.id))
    audit.record(db, "ehr.import", user=actor, resource_type="patient", resource_id=p.id, patient_id=p.id, detail=summary)
    db.commit()
    return {"status": "imported", **summary}


def assign_imported(db: Session, enc: Encounter, users: list[User]) -> None:
    for u in users:
        db.add(CareTeamMember(tenant_id=enc.tenant_id, encounter_id=enc.id, user_id=u.id, team_role=u.role))
