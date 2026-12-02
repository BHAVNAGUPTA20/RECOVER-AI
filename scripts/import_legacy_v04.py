"""Import records from a RECOVER AI v0.4 prototype database (recover_ai_demo.sqlite3).

The v0.4 file is opened READ-ONLY and is never modified or deleted. Patients,
observations and passport events are imported into a tenant of the new schema
as synthetic records with source 'legacy_import'. Re-running is safe: patients
whose identifiers already exist in the tenant are skipped.

Usage:  python app.py --import-legacy path\\to\\recover_ai_demo.sqlite3 [--tenant DEMO-NORTHFIELD]
"""
from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from recover_ai.models import Encounter, Observation, PassportEvent, Patient, Tenant, Ward
from recover_ai.services import audit

PATHWAY_MAP = {"General surgery": "GEN-ABD-MAJOR", "Orthopaedics": "ORTHO-ARTHRO", "Cardiac surgery": "CARDIAC-CABG",
               "Obstetrics": "OBGYN-LSCS", "Paediatrics": "PAED-GEN", "Day-care": "DAYCARE-AMB"}
SPECIALTY = {"GEN-ABD-MAJOR": "General & abdominal surgery", "ORTHO-ARTHRO": "Orthopaedics", "CARDIAC-CABG": "Cardiac surgery",
             "OBGYN-LSCS": "Obstetrics & gynaecology", "PAED-GEN": "Paediatric surgery", "DAYCARE-AMB": "Day-care & ambulatory surgery"}
PHASE = {"PACU": "PACU", "Ward": "WARD", "Home": "HOME"}


def import_legacy(db: Session, legacy_path: Path, tenant_code: str) -> dict:
    tenant = db.execute(select(Tenant).where(Tenant.code == tenant_code)).scalars().first()
    if tenant is None:
        raise SystemExit(f"Tenant {tenant_code} not found")
    src = sqlite3.connect(f"file:{legacy_path}?mode=ro", uri=True)
    src.row_factory = sqlite3.Row
    tables = {r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "patients" not in tables:
        raise SystemExit("Not a RECOVER AI v0.4 database (no 'patients' table)")
    ward = db.execute(select(Ward).where(Ward.tenant_id == tenant.id, Ward.care_setting == "WARD")).scalars().first()
    stats = {"patients": 0, "skipped": 0, "observations": 0, "passport_events": 0}
    for row in src.execute("SELECT * FROM patients"):
        mrn = f"V04-{row['patient_id']}"
        if db.execute(select(Patient.id).where(Patient.tenant_id == tenant.id, Patient.mrn == mrn)).first():
            stats["skipped"] += 1
            continue
        p = Patient(tenant_id=tenant.id, mrn=mrn, display_label=row["name"], age_years=int(row["age"]), sex="unknown",
                    data_origin="synthetic", scenario="Imported from prototype v0.4 (legacy_import)")
        db.add(p)
        db.flush()
        pathway = PATHWAY_MAP.get(row["pathway"], "GEN-ABD-MAJOR")
        surgery = datetime.fromisoformat(row["surgery_date"]) + timedelta(hours=4)
        setting = PHASE.get(row["phase"], "WARD")
        enc = Encounter(tenant_id=tenant.id, patient_id=p.id, procedure=row["procedure"], specialty=SPECIALTY[pathway],
                        pathway_code=pathway, surgery_at=surgery, care_setting=setting, setting_since=surgery,
                        ward_id=ward.id if ward and setting != "HOME" else None, status="active")
        db.add(enc)
        db.flush()
        stats["patients"] += 1
        for o in src.execute("SELECT * FROM observations WHERE patient_id=? ORDER BY recorded_at", (row["patient_id"],)):
            db.add(Observation(tenant_id=tenant.id, encounter_id=enc.id, patient_id=p.id,
                               recorded_at=datetime.fromisoformat(o["recorded_at"]), source="legacy_import", care_setting=setting,
                               hr=o["hr"], sbp=o["sbp"], spo2=o["spo2"], rr=o["rr"], temp=o["temp"], pain_score=o["pain"],
                               mobility_level=3 if o["mobility"] else None, oral_intake=3 if o["intake"] else None,
                               ponv=1 if o["nausea"] else 0, breathless=bool(o["breathless"]), bleeding=bool(o["bleeding"]),
                               wound_status="discharge" if o["wound"] else None, confusion=bool(o["confusion"]),
                               notes=f"Imported from v0.4 (original source: {o['source']}). v0.4 recorded mobility/intake as yes/no; "
                                     "'no' is imported as not recorded."))
            stats["observations"] += 1
        if "passport" in tables:
            for ev in src.execute("SELECT * FROM passport WHERE patient_id=?", (row["patient_id"],)):
                db.add(PassportEvent(tenant_id=tenant.id, patient_id=p.id, encounter_id=enc.id,
                                     occurred_at=datetime.fromisoformat(ev["recorded_at"]), phase=PHASE.get(ev["phase"], ev["phase"]),
                                     event_type="legacy", title=ev["event"], detail=ev["note"], actor_role=ev["author"]))
                stats["passport_events"] += 1
    src.close()
    audit.record(db, "system.legacy_import", tenant_id=tenant.id, detail={"source": str(legacy_path.name), **stats})
    db.commit()
    return stats
