"""Audit immutability, database migrations (incl. v0.4 legacy import) and analytics/export."""
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select, text

from recover_ai.models import AuditLog, Base, Patient
from recover_ai.services import audit

ROOT = Path(__file__).resolve().parents[1]


def test_audit_chain_and_append_only(db):
    rec = audit.record(db, "test.event", detail={"x": 1}, commit=True)
    assert audit.verify_chain(db)["valid"]
    rec.action = "tampered"
    with pytest.raises(PermissionError):
        db.commit()
    db.rollback()
    with pytest.raises(Exception):  # database trigger (migration 0002) blocks raw updates/deletes
        db.execute(text("UPDATE audit_log SET action='x' WHERE id=:i"), {"i": rec.id})
    db.rollback()
    with pytest.raises(Exception):
        db.execute(text("DELETE FROM audit_log WHERE id=:i"), {"i": rec.id})
    db.rollback()


def test_hash_chain_detects_tampering(tmp_path):
    from recover_ai.services.audit import _digest, _payload  # noqa: F401
    eng = create_engine(f"sqlite:///{tmp_path}/a.db")
    Base.metadata.create_all(eng, tables=[AuditLog.__table__])
    from sqlalchemy.orm import Session
    with Session(eng) as s:
        for i in range(3):
            audit.record(s, f"e{i}", commit=True)
        assert audit.verify_chain(s)["valid"]
        s.execute(text("UPDATE audit_log SET action='forged' WHERE id=2"))  # no trigger on this bare table
        s.commit()
        out = audit.verify_chain(s)
        assert not out["valid"] and out["first_invalid_id"] == 2


def test_migrations_match_models_and_roundtrip(tmp_path):
    from alembic import command
    from alembic.autogenerate import compare_metadata
    from alembic.config import Config
    from alembic.migration import MigrationContext
    url = f"sqlite:///{tmp_path}/m.db"
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", url)
    cfg.attributes["configure_logger"] = False
    command.upgrade(cfg, "head")
    eng = create_engine(url)
    with eng.connect() as c:
        diffs = compare_metadata(MigrationContext.configure(c, opts={"compare_type": False}), Base.metadata)
        assert diffs == [], diffs
        tables = set(c.execute(text("SELECT name FROM sqlite_master WHERE type='table'")).scalars())
    assert {"patients", "encounters", "observations", "audit_log", "consent_records", "abdm_consent_requests"} <= tables
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


def test_legacy_v04_database_import(tmp_path, db):
    """Creates a v0.4 database with the preserved prototype's own schema function, adds records the way the
    v0.4 'Register patient' / 'Check-in' / 'Passport' forms did, then imports it.

    Note: v0.4's built-in seed() cannot run on a fresh database — its observation tuples carry 17 values for a
    16-column INSERT — so records are created through the v0.4 form statements instead."""
    legacy = tmp_path / "recover_ai_demo.sqlite3"
    src = (ROOT / "legacy" / "app_v04.py").read_text()
    ns = {"sqlite3": sqlite3, "DB": legacy}
    exec(src[src.index("def db():"):src.index("def seed():")], ns)  # noqa: S102 - trusted legacy code
    con = ns["db"]()
    con.execute("INSERT INTO patients VALUES(?,?,?,?,?,?,?,?)", ("RA-1001", "Synthetic Patient A", 67, "Major abdominal surgery", "General surgery", "Ward", 2, "2026-11-30"))
    con.execute("INSERT INTO patients VALUES(?,?,?,?,?,?,?,?)", ("RA-1003", "Synthetic Patient C", 9, "Paediatric general surgery", "Paediatrics", "PACU", 0, "2026-12-02"))
    ins = ("INSERT INTO observations(patient_id,recorded_at,hr,sbp,spo2,rr,temp,pain,mobility,intake,nausea,breathless,bleeding,wound,confusion,source) "
           "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)")
    con.execute(ins, ("RA-1001", "2026-12-01 08:00", 88, 122, 97, 18, 37.1, 3, 1, 1, 0, 0, 0, 0, 0, "Synthetic clinician entry"))
    con.execute(ins, ("RA-1001", "2026-12-02 08:00", 112, 104, 94, 22, 38.2, 7, 0, 0, 1, 0, 0, 0, 0, "Synthetic clinician entry"))
    con.execute(ins, ("RA-1003", "2026-12-02 14:00", 105, 102, 96, 22, 37.0, 4, 1, 0, 0, 0, 0, 0, 0, "Synthetic caregiver entry"))
    con.execute("INSERT INTO passport(patient_id,recorded_at,phase,event,note,author) VALUES(?,?,?,?,?,?)",
                ("RA-1001", "2026-12-01 09:00", "Ward", "Transfer to ward", "Synthetic note", "Nursing"))
    con.commit()
    con.close()
    before = legacy.read_bytes()
    sys.path.insert(0, str(ROOT / "scripts"))
    from import_legacy_v04 import import_legacy
    stats = import_legacy(db, legacy, "DEMO-NORTHFIELD")
    assert stats == {"patients": 2, "skipped": 0, "observations": 3, "passport_events": 1}
    assert legacy.read_bytes() == before  # original file untouched (opened read-only)
    assert import_legacy(db, legacy, "DEMO-NORTHFIELD")["skipped"] == 2  # idempotent
    p = db.execute(select(Patient).where(Patient.mrn == "V04-RA-1001")).scalars().first()
    assert p and p.data_origin == "synthetic"


def test_v04_original_seed_is_broken():
    """Documents the defect found in the v0.4 prototype (reported to the product owner)."""
    src = (ROOT / "legacy" / "app_v04.py").read_text()
    row = src[src.index('("RA-1001","2026-12-01 08:00"'):].split("\n")[0]
    assert row.count(",") + 1 - 1 == 17  # 17 values vs 16 placeholders


def test_operational_and_quality_analytics(login):
    ops = login("admin.kapoor").get("/api/admin/analytics/operational").json()
    assert ops["census"]["WARD"] >= 12 and ops["wards"] and "notes" in ops
    q = login("quality.iyer").get("/api/quality/metrics?specialty=Orthopaedics").json()
    assert q["episodes"] >= 3 and all(m in q["metrics"] for m in ("complications", "length_of_stay_days", "alert_burden", "data_completeness"))
    assert q["data_origin"].get("synthetic")
    assert login("quality.iyer").get("/api/quality/metrics?age_group=0–17").json()["episodes"] >= 2


def test_deidentified_export(login, db):
    r = login("quality.iyer").get("/api/quality/export.csv")
    body = r.text
    assert r.status_code == 200 and body.startswith("# RECOVER AI de-identified export")
    assert "RA-10" not in body and "Synthetic Patient" not in body and "Rows excluded" in body
    header = body.splitlines()[1].split(",")
    assert "surgery_month" in header and "mrn" not in header and "age_group" in header and "age" not in header
    # export IDs are not stable across exports
    r2 = login("quality.iyer").get("/api/quality/export.csv").text
    assert body.splitlines()[2].split(",")[0] != r2.splitlines()[2].split(",")[0]
    assert db.execute(select(AuditLog).where(AuditLog.action == "data.export")).first()


def test_governance_two_person_rule(login):
    from recover_ai.content.rulesets import ADULT_DEMO_RULES
    meera, arjun = login("consultant.meera"), login("consultant.arjun")
    bad = meera.post("/api/governance/rulesets", json={"code": "PAED-REVIEW", "population": "paediatric", "rules": {"age_bands": []}, "change_note": "Attempt without ranges"})
    assert bad.status_code == 400
    p = meera.post("/api/governance/rulesets", json={"code": "ADULT-REVIEW", "population": "adult", "rules": ADULT_DEMO_RULES,
                                                     "change_note": "Re-approval for test of governance workflow"}).json()
    assert p["status"] == "pending_approval" and p["version"] == 2
    assert meera.post(f"/api/governance/rulesets/{p['id']}/decision", json={"decision": "approve", "note": "self-approval attempt"}).status_code == 403
    ok = arjun.post(f"/api/governance/rulesets/{p['id']}/decision", json={"decision": "approve", "note": "Approved by committee (synthetic)"}).json()
    assert ok["status"] == "active"
    rs = meera.get("/api/governance/rulesets").json()
    assert [r["status"] for r in rs if r["code"] == "ADULT-REVIEW"] == ["active", "retired"]


def test_background_sweep_runs():
    from recover_ai.jobs import sweep_once
    assert "tasks_created" in sweep_once()


def test_openapi_documents_all_routers(app):
    from fastapi.testclient import TestClient
    spec = TestClient(app).get("/api/openapi.json").json()
    tags = {t for p in spec["paths"].values() for op in p.values() for t in op.get("tags", [])}
    assert {"auth", "clinical", "patient & caregiver", "hospital administration", "clinical governance",
            "quality & research", "platform administration", "interoperability"} <= tags
    assert len(spec["paths"]) > 70
