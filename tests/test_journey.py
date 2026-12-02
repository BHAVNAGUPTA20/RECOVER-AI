"""Definition-of-done journey (steps 1–20) executed end-to-end through the API with synthetic data."""
from sqlalchemy import select

from conftest import PW, enc_id
from recover_ai.models import AuditLog


def test_definition_of_done_journey(app, login, db):
    from fastapi.testclient import TestClient
    sysadm = login("sysadmin")
    # 1. a hospital is created (platform admin) and its administrator creates departments and wards
    r = sysadm.post("/api/sysadmin/tenants", json={"code": "DEMO-HILLVIEW", "name": "Hillview Hospital (FICTIONAL)", "city": "Shimla",
                                                   "state": "HP", "admin_username": "admin.hillview", "admin_display_name": "Hill Admin",
                                                   "admin_temporary_password": PW})
    assert r.status_code == 200, r.text
    hill = login("admin.hillview")
    assert hill.get("/api/auth/me").json()["must_change_password"]
    d = hill.post("/api/admin/departments", json={"name": "General Surgery", "specialty": "General & abdominal surgery"}).json()["id"]
    assert hill.post("/api/admin/wards", json={"name": "Hill Ward 1", "care_setting": "WARD", "beds": 10, "department_id": d}).status_code == 200
    assert len(hill.get("/api/governance/pathways").json()) == 8  # templates seeded for the new tenant
    adm = login("admin.kapoor")
    assert adm.post("/api/admin/departments", json={"name": "Vascular Surgery", "specialty": "Vascular"}).status_code == 200

    # 2–4. users log in with different roles; nurse sees assigned patients and outstanding assessments
    nurse = login("nurse.asha")
    wl = nurse.get("/api/worklist").json()["items"]
    assert len([p for p in wl if p["ward"] == "Surgical Ward A" and p["care_setting"] == "WARD"]) >= 12
    assert wl[0]["priority_tier"] <= wl[-1]["priority_tier"]
    assert any(p["overdue_minutes"] for p in wl) and nurse.get("/api/tasks?scope=role").json()

    # 5. nurse records an assessment for Case 2
    eid, pid = enc_id(db, "RA-1002")
    out = nurse.post(f"/api/encounters/{eid}/observations", json={"hr": 116, "sbp": 106, "dbp": 64, "spo2": 94, "rr": 23, "temp": 38.3,
                                                                  "pain_score": 7, "mobility_level": 1, "oral_intake": 1}).json()
    assert {p["rule_id"] for p in out["review_prompts"]} >= {"TR-HR-RISE", "SO-TEMP-HIGH"}
    assert any(t["target_role"] == "resident" for t in out["tasks_created"])

    # 6–7. resident sees the update, reviews the trend and documents an assessment, escalating to consultant
    res = login("resident.rohan")
    rec = res.get(f"/api/encounters/{eid}/record").json()
    assert rec["observations"][-1]["hr"] == 116
    summ = res.get(f"/api/encounters/{eid}/summary").json()
    assert summ["facts"] and summ["provider"] == "deterministic" and "diagnosis" in summ["text"]
    n = res.post(f"/api/encounters/{eid}/notes", json={"assessment": "Rising HR and temperature trend reviewed at bedside.",
                                                       "plan": "Discussed with consultant.", "sign": True,
                                                       "concerns_reviewed": ["Heart rate rising across recorded observations"]}).json()
    assert n["status"] == "signed" and n["tasks_closed"] >= 1
    assert res.post(f"/api/encounters/{eid}/escalate", json={"to_role": "consultant", "reason": "Persisting trend, please review"}).status_code == 200

    # 8–9. consultant sees the queue and trajectory, signs a review and countersigns
    con = login("consultant.meera")
    q = con.get("/api/tasks?scope=role").json()
    assert any(t["category"] == "escalation" for t in q) and any(t["category"] == "consultant_review" for t in q)
    rec = con.get(f"/api/encounters/{eid}/record").json()
    assert any(f["module"] == "trend" for f in rec["engine"]["flags"])
    note = next(x for x in rec["notes"] if x["type"] == "resident_review")
    assert con.post(f"/api/notes/{note['id']}/countersign").status_code == 200
    s = con.post(f"/api/encounters/{eid}/notes", json={"assessment": "Reviewed. Plan documented.", "sign": True}).json()
    assert s["status"] == "signed"
    assert not [t for t in con.get("/api/tasks?scope=role").json() if t["encounter_id"] == eid and t["category"] == "escalation"]

    # 10. PACU → ward transfer requires a signed structured handover
    peid, _ = enc_id(db, "RA-1008")
    wards = nurse.get("/api/wards").json()
    ward_a = next(w["id"] for w in wards if w["name"] == "Surgical Ward A")
    draft = nurse.post(f"/api/encounters/{peid}/handovers/draft?handover_type=PACU_TO_WARD").json()
    assert "Draft generated from documented facts only" in draft["recommendation"]
    assert nurse.post(f"/api/encounters/{peid}/transfer", json={"to_setting": "WARD", "ward_id": ward_a, "handover_id": "x"}).status_code == 400
    h = nurse.post(f"/api/encounters/{peid}/handovers", json={**{k: draft[k] for k in ("situation", "background", "assessment", "recommendation")},
                                                             "handover_type": "PACU_TO_WARD", "sign": True}).json()
    assert nurse.post(f"/api/encounters/{peid}/transfer", json={"to_setting": "WARD", "ward_id": ward_a, "handover_id": h["id"]}).json()["care_setting"] == "WARD"

    # 11. discharge through an independent clinician-approved process
    aeid, apid = enc_id(db, "RA-1007")
    checklist = {c["code"]: True for c in res.get(f"/api/encounters/{aeid}/record").json()["pathway"]["discharge_checklist"]}
    assert res.put(f"/api/encounters/{aeid}/discharge", json={"checklist": {**checklist, "follow_up": False}, "ready_for_approval": True}).status_code == 200
    bad = con.post(f"/api/encounters/{aeid}/discharge/approve", json={"approval_note": "Fit for discharge"})
    assert bad.status_code == 400 and "incomplete" in bad.text.lower()
    res.put(f"/api/encounters/{aeid}/discharge", json={"checklist": checklist, "ready_for_approval": True,
                                                        "instructions_en": "Walk daily. Call if fever.", "instructions_hi": "रोज़ चलें।"})
    ok = con.post(f"/api/encounters/{aeid}/discharge/approve", json={"approval_note": "Clinically reviewed; discharge on pathway",
                                                                     "acknowledge_open_concerns": "none"})
    assert ok.status_code == 200 and ok.json()["care_setting"] == "HOME"

    # 12–13. patient opens the companion and reports symptoms from home
    pat = login("patient.anita")
    me = pat.get("/api/me/recovery").json()
    assert me["encounter"]["care_setting"] == "HOME" and me["checkin_enabled"] and me["discharge_instructions"]["en"]
    assert me["appointments"]
    ck = pat.post("/api/me/checkin", json={"pain_score": 6, "fever_reported": True, "wound_status": "discharge", "wound_pain_increasing": True}).json()
    msg = ck["message"].lower()
    assert ck["routed_for_review"] and ck["contacts"] and "emergency" in msg and "do not wait" in msg
    assert not any(w in msg for w in ("you are safe", "nothing to worry", "normal", "self-treat"))

    # 14. authorised clinical team receives the review task (resident + consultant)
    assert any(t["category"] == "post_discharge_review" and t["encounter_id"] == aeid for t in res.get("/api/tasks?scope=role").json())
    assert any(t["category"] == "post_discharge_review" and t["encounter_id"] == aeid for t in con.get("/api/tasks?scope=role").json())

    # 15. Recovery Passport records the complete journey
    pp = con.get(f"/api/encounters/{aeid}/record").json()["passport"]
    types = [e["type"] for e in pp]
    for t in ("surgery", "pacu_arrival", "transfer", "discharge", "home_checkin"):
        assert t in types
    assert [e["type"] for e in con.get(f"/api/encounters/{peid}/record").json()["passport"]][-1] == "transfer"

    # 16. administrator sees operational analytics
    ops = adm.get("/api/admin/analytics/operational").json()
    assert ops["census"]["HOME"] >= 5 and ops["clinical_review"]["awaiting_review"] >= 1 and ops["wards"]

    # 17. quality officer reviews outcomes
    qm = login("quality.iyer").get("/api/quality/metrics").json()
    assert qm["episodes"] >= 27 and qm["metrics"]["complications"]["numerator"] >= 1

    # 18. ABDM integration architecture in mock mode (ABHA, care context, HIE-CM consent, HIP transfer)
    st = con.get("/api/integrations/status").json()
    assert st["abdm"]["stage"] == "mock_mode" and not st["abdm"]["live_calls_enabled"]
    tx = res.post(f"/api/integrations/abdm/patients/{apid}/abha/request-otp", json={"abha_address": "demo.anita@sbx"}).json()
    assert res.post(f"/api/integrations/abdm/patients/{apid}/abha/verify", json={"txn_id": tx["txn_id"], "otp": "123456"}).json()["verified"]
    res.post(f"/api/integrations/abdm/encounters/{aeid}/link-care-context")
    cr = res.post(f"/api/integrations/abdm/patients/{apid}/consent-requests", json={}).json()
    assert res.post(f"/api/integrations/abdm/consent-requests/{cr['id']}/transfer").status_code == 403  # not yet granted
    assert pat.post(f"/api/me/abdm/consent-requests/{cr['id']}/decide", json={"decision": "GRANTED"}).json()["status"] == "GRANTED"
    hi = res.post(f"/api/integrations/abdm/consent-requests/{cr['id']}/transfer").json()
    assert hi["bundles"][0]["type"] == "document" and "SIMULATED" in hi["encryption"]

    # 19. synthetic FHIR exchange (export + HMIS import)
    b = con.get(f"/api/integrations/fhir/encounters/{aeid}").json()
    assert b["resourceType"] == "Bundle" and any(e["resource"]["resourceType"] == "Observation" for e in b["entry"])
    imp = adm.post("/api/integrations/hmis/import", json={"episode": 1}).json()
    assert imp["status"] == "imported"

    # 20. audit trail records important events and the chain verifies
    actions = {a for (a,) in db.execute(select(AuditLog.action)).all()}
    for a in ("auth.login", "observation.create", "note.sign", "note.countersign", "handover.create", "encounter.transfer",
              "discharge.approve", "portal.checkin", "abdm.consent_decision", "abdm.health_information_transfer", "fhir.export",
              "ehr.import", "tenant.create", "org.department_create", "patient.record_view"):
        assert a in actions, a
    assert adm.get("/api/admin/audit/verify").json()["valid"]
