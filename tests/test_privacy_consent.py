"""DPDP-oriented consent, rights and guardian workflows."""
from sqlalchemy import select

from conftest import enc_id
from recover_ai.models import CaregiverLink, ConsentRecord


def _active(c, code):
    return next((h for h in c["history"] if h["purpose_code"] == code and h["status"] == "active"), None)


def test_consent_record_contains_required_fields(login):
    v = login("patient.vikram")
    c = v.get("/api/me/consents").json()
    rec = _active(c, "remote_monitoring")
    assert rec and rec["given_at"] and rec["notice_version"] == "1.0" and rec["data_categories"] and rec["given_by_relationship"] == "self"
    assert any(p["lawful_basis"] == "to_be_determined_by_legal_review" for p in c["purposes"])


def test_withdrawing_caregiver_sharing_revokes_links(login, db):
    v = login("patient.vikram")
    c = v.get("/api/me/consents").json()
    out = v.post(f"/api/me/consents/{_active(c, 'caregiver_sharing')['id']}/withdraw", json={"reason": "test"}).json()
    assert "Caregiver access revoked" in out["effects"]
    _, pid = enc_id(db, "RA-1004")
    assert login("caregiver.priya").get(f"/api/caregiver/patients/{pid}/recovery").status_code == 404
    # re-grant consent + link
    assert v.post("/api/me/consents", json={"purpose_code": "caregiver_sharing", "notice_version": "1.0"}).status_code == 200
    r = v.post("/api/me/caregivers", json={"caregiver_username": "caregiver.priya", "relationship_label": "Spouse",
                                           "scopes": ["recovery_checklist", "appointments", "report_symptoms"]})
    assert r.status_code == 200
    assert v.post("/api/me/caregivers", json={"caregiver_username": "caregiver.priya", "relationship_label": "Friend",
                                              "scopes": ["manage_consents"]}).status_code == 400


def test_withdrawing_remote_monitoring_blocks_checkins(login):
    p = login("patient.vikram")
    c = p.get("/api/me/consents").json()
    p.post(f"/api/me/consents/{_active(c, 'remote_monitoring')['id']}/withdraw", json={})
    assert p.post("/api/me/checkin", json={"pain_score": 2}).status_code == 403
    p.post("/api/me/consents", json={"purpose_code": "remote_monitoring", "notice_version": "1.0"})
    assert p.post("/api/me/checkin", json={"pain_score": 2}).status_code == 200


def test_child_consent_requires_verified_guardian(login, db):
    _, pid = enc_id(db, "RA-1005")
    g = login("guardian.neha")
    c = g.get(f"/api/caregiver/patients/{pid}/consents").json()
    assert c["purposes"]
    r = g.post(f"/api/caregiver/patients/{pid}/consents", json={"purpose_code": "research_deidentified", "notice_version": "1.0"})
    assert r.status_code == 200
    rec = db.execute(select(ConsentRecord).where(ConsentRecord.id == r.json()["id"])).scalars().first()
    assert rec.given_by_relationship == "guardian" and rec.guardian_verification["verification_status"] == "verified"
    # unverified guardian loses consent authority
    link = db.execute(select(CaregiverLink).where(CaregiverLink.patient_id == pid)).scalars().first()
    link.verification_status = "pending"
    db.commit()
    assert g.get(f"/api/caregiver/patients/{pid}/consents").status_code == 404
    link.verification_status = "verified"
    db.commit()


def test_caregiver_bedside_report_for_child(login, db):
    _, pid = enc_id(db, "RA-1005")
    r = login("guardian.neha").post(f"/api/caregiver/patients/{pid}/checkin", json={"pain_score": 4, "pain_tool": "FACES", "ponv": 1})
    assert r.status_code == 200


def test_rights_requests_and_data_export(login):
    p = login("patient.vikram")
    r = p.post("/api/me/rights-requests", json={"request_type": "erasure", "details": "Please erase my app data"}).json()
    assert r["status"] == "received" and r["due_by"]
    mine = p.get("/api/me/rights-requests").json()
    assert any("retention" in (x["response"] or "") for x in mine if x["type"] == "erasure")
    exp = p.get("/api/me/data-export")
    assert exp.status_code == 200 and '"hospital_id": "RA-1004"' in exp.text
    adm = login("admin.kapoor")
    req = next(x for x in adm.get("/api/admin/rights-requests").json() if x["type"] == "erasure")
    assert adm.post(f"/api/admin/rights-requests/{req['id']}", json={"status": "completed", "response": "App data erased; medical record retained as required."}).status_code == 200


def test_breach_workflow_tracks_72_hours(login):
    adm = login("admin.kapoor")
    b = adm.post("/api/admin/breaches", json={"title": "Test incident (synthetic)", "description": "Synthetic tabletop exercise",
                                              "discovered_at": "2026-12-01T10:00:00"}).json()
    assert b["detailed_report_deadline"].startswith("2026-12-04T10:00")
    for step in ("contain", "intimate_board", "notify_principals", "board_report", "close"):
        b = adm.post(f"/api/admin/breaches/{b['id']}/step", json={"step": step, "note": "done"}).json()
    assert b["status"] == "closed" and len(b["timeline"]) == 6


def test_abdm_consent_denied_blocks_transfer(login, db):
    _, pid = enc_id(db, "RA-1004")
    v = login("patient.vikram")
    req = next(r for r in v.get("/api/me/abdm/consent-requests").json() if r["status"] == "REQUESTED")
    v.post(f"/api/me/abdm/consent-requests/{req['id']}/decide", json={"decision": "DENIED"})
    assert login("resident.rohan").post(f"/api/integrations/abdm/consent-requests/{req['id']}/transfer").status_code == 403
    assert v.post(f"/api/me/abdm/consent-requests/{req['id']}/decide", json={"decision": "GRANTED"}).status_code == 409
