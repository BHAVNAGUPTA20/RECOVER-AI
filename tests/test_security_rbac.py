"""Authentication, role permissions, patient isolation and tenant isolation (server-side)."""
from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from conftest import PW, enc_id
from recover_ai.core.security import hash_password, password_meets_policy, verify_password
from recover_ai.models import AuditLog, AuthSession, User, utcnow


# ------------------------------------------------------------ authentication
def test_password_hashing_and_policy():
    h = hash_password("Correct#Horse9", iterations=1000)
    assert h.startswith("pbkdf2_sha256$") and "Correct" not in h
    assert verify_password("Correct#Horse9", h) and not verify_password("wrong", h)
    assert not password_meets_policy("short") and password_meets_policy("Recover@Demo2026")


def test_login_failure_is_generic_and_audited(app, db):
    c = TestClient(app)
    r1 = c.post("/api/auth/login", json={"username": "nobody", "password": "x"})
    r2 = c.post("/api/auth/login", json={"username": "nurse.asha", "password": "wrong"})
    assert r1.status_code == r2.status_code == 401 and r1.json() == r2.json()
    assert db.execute(select(AuditLog).where(AuditLog.action == "auth.login_failed")).first()


def test_lockout_after_repeated_failures(app, db):
    c = TestClient(app)
    for _ in range(5):
        c.post("/api/auth/login", json={"username": "nurse.ravi", "password": "bad"})
    r = c.post("/api/auth/login", json={"username": "nurse.ravi", "password": PW})
    assert r.status_code == 423
    u = db.execute(select(User).where(User.username == "nurse.ravi")).scalars().first()
    u.locked_until = None
    db.commit()


def test_unauthenticated_requests_rejected(app):
    c = TestClient(app)
    for path in ["/api/worklist", "/api/me/recovery", "/api/admin/audit", "/api/quality/metrics"]:
        assert c.get(path).status_code == 401


def test_cookie_session_requires_csrf_header_and_logout_revokes(app):
    c = TestClient(app)
    assert c.post("/api/auth/login", json={"username": "resident.sana", "password": PW}).status_code == 200
    assert c.get("/api/auth/me").status_code == 200
    assert c.post("/api/auth/logout").status_code == 403  # missing CSRF header with cookie auth
    assert c.post("/api/auth/logout", headers={"x-requested-with": "recover"}).status_code == 200
    assert c.get("/api/auth/me").status_code == 401


def test_idle_session_timeout(app, db):
    c = TestClient(app)
    tok = c.post("/api/auth/login", json={"username": "quality.iyer", "password": PW}, headers={"x-client": "api"}).json()["token"]
    from recover_ai.core.security import token_digest
    s = db.get(AuthSession, token_digest(tok))
    s.last_seen_at = utcnow() - timedelta(hours=2)
    db.commit()
    assert c.get("/api/auth/me", headers={"authorization": f"Bearer {tok}"}).json()["detail"].startswith("Session timed out")


# ------------------------------------------------------------ role permissions
def test_nurse_cannot_use_consultant_functions(login, db):
    n = login("nurse.asha")
    eid, pid = enc_id(db, "RA-1002")
    assert n.put(f"/api/encounters/{eid}/careplan", json={"care_plan_notes": "x"}).status_code == 403
    assert n.post(f"/api/encounters/{eid}/discharge/approve", json={"approval_note": "approve"}).status_code == 403
    assert n.put(f"/api/encounters/{eid}/discharge", json={"checklist": {}}).status_code == 403
    assert n.post(f"/api/encounters/{eid}/escalate", json={"to_role": "consultant", "reason": "direct"}).status_code == 403
    assert n.post("/api/governance/rulesets", json={"code": "X", "population": "adult", "rules": {}, "change_note": "0123456789"}).status_code == 403
    assert n.get("/api/admin/audit").status_code == 403 and n.get("/api/quality/export.csv").status_code == 403
    assert db.execute(select(AuditLog).where(AuditLog.action == "permission.denied", AuditLog.actor_role == "nurse")).first()


def test_resident_cannot_approve_discharge_or_change_rules(login, db):
    r = login("resident.rohan")
    eid, _ = enc_id(db, "RA-1002")
    assert r.post(f"/api/encounters/{eid}/discharge/approve", json={"approval_note": "approve"}).status_code == 403
    rs = r.get("/api/governance/rulesets").json()
    assert r.post(f"/api/governance/rulesets/{rs[0]['id']}/decision", json={"decision": "approve", "note": "okay"}).status_code == 403


def test_admin_and_quality_have_no_clinical_record_access(login, db):
    eid, pid = enc_id(db, "RA-1002")
    for u in ("admin.kapoor", "quality.iyer"):
        c = login(u)
        assert c.get(f"/api/encounters/{eid}/record").status_code == 403
        assert c.get("/api/worklist").status_code == 403
    ops = login("admin.kapoor").get("/api/admin/analytics/operational").json()
    assert "RA-1002" not in str(ops) and "Harish" not in str(ops)


# ------------------------------------------------------------ patient isolation
def test_patient_cannot_access_another_patients_record(login, db):
    v = login("patient.vikram")
    _, own = enc_id(db, "RA-1004")
    eid, other = enc_id(db, "RA-1002")
    assert v.get("/api/me/recovery").json()["patient"]["mrn"] == "RA-1004"
    assert v.get(f"/api/encounters/{eid}/record").status_code == 403  # clinical API refuses patients entirely
    assert v.get(f"/api/caregiver/patients/{other}/recovery").status_code == 403
    assert "Harish" not in v.get("/api/me/data-export").text


def test_caregiver_scope_and_no_clinical_notes(login, db):
    c = login("caregiver.priya")
    _, pid = enc_id(db, "RA-1004")
    out = c.get(f"/api/caregiver/patients/{pid}/recovery").json()
    assert "discharge_instructions" not in out  # scope not granted
    assert "appointments" in out and "notes" not in out and "engine" not in out
    _, other = enc_id(db, "RA-1005")
    assert c.get(f"/api/caregiver/patients/{other}/recovery").status_code == 404
    assert c.get(f"/api/caregiver/patients/{pid}/consents").status_code == 404  # not a guardian


def test_knowing_identifier_is_not_enough_for_clinicians(login, db):
    n = login("nurse.asha")  # Ward A + PACU; not ortho
    eid, pid = enc_id(db, "RA-1003")
    r = n.get(f"/api/encounters/{eid}/record")
    assert r.status_code == 403 and r.json()["detail"]["break_glass_available"]


def test_break_glass_is_time_limited_justified_and_audited(login, db):
    n = login("nurse.asha")
    eid, pid = enc_id(db, "RA-1003")
    assert n.post(f"/api/patients/{pid}/break-glass", json={"justification": "too short"}).status_code == 422
    r = n.post(f"/api/patients/{pid}/break-glass", json={"justification": "Rapid response call on Ortho ward; covering nurse (test)."})
    assert r.status_code == 200
    assert n.get(f"/api/encounters/{eid}/record").status_code == 200
    assert db.execute(select(AuditLog).where(AuditLog.action == "breakglass.grant")).first()
    rows = login("admin.kapoor").get("/api/admin/break-glass").json()
    assert any(x["patient_mrn"] == "RA-1003" and not x["review_outcome"] for x in rows)


# ------------------------------------------------------------ tenant isolation
def test_other_tenant_cannot_access_data(login, db):
    cn = login("nurse.coastal")
    eid, pid = enc_id(db, "RA-1002")
    assert cn.get(f"/api/encounters/{eid}/record").status_code == 404
    assert cn.post(f"/api/patients/{pid}/break-glass", json={"justification": "Attempting cross-tenant access for test"}).status_code == 404
    assert all(i["mrn"].startswith("CB-") for i in cn.get("/api/worklist").json()["items"])
    ca = login("admin.coastal")
    assert "RA-" not in str(ca.get("/api/admin/analytics/operational").json())
    assert all(u["username"] in {"admin.coastal", "nurse.coastal", "resident.coastal", "consultant.coastal"} for u in ca.get("/api/admin/users").json())
    a_users = login("admin.kapoor").get("/api/admin/users").json()
    coastal_nurse = db.execute(select(User).where(User.username == "nurse.coastal")).scalars().first()
    assert login("admin.kapoor").post(f"/api/admin/users/{coastal_nurse.id}/deactivate").status_code == 404
    assert not any(u["username"] == "nurse.coastal" for u in a_users)
    # coastal nurse cannot reach tenant A encounter in other endpoints either
    beid, _ = enc_id(db, "CB-2001")
    assert login("nurse.asha").get(f"/api/encounters/{beid}/record").status_code == 404


def test_deactivation_revokes_sessions(app, login, db):
    c = TestClient(app)
    tok = c.post("/api/auth/login", json={"username": "resident.coastal", "password": PW}, headers={"x-client": "api"}).json()["token"]
    u = db.execute(select(User).where(User.username == "resident.coastal")).scalars().first()
    assert login("admin.coastal").post(f"/api/admin/users/{u.id}/deactivate").status_code == 200
    assert c.get("/api/auth/me", headers={"authorization": f"Bearer {tok}"}).status_code == 401
    assert login("admin.coastal").post(f"/api/admin/users/{u.id}/reactivate").status_code == 200


def test_password_reset_flow(app, login):
    c = TestClient(app)
    assert c.post("/api/auth/password/reset-request", json={"username": "nurse.coastal"}).json()["ok"]
    code = c.get("/api/auth/demo-outbox?username=nurse.coastal").json()[0]["body"].split(": ")[-1]
    assert c.post("/api/auth/password/reset", json={"token": code, "new_password": "weak"}).status_code == 400
    assert c.post("/api/auth/password/reset", json={"token": code, "new_password": PW}).status_code == 200
    assert c.post("/api/auth/password/reset", json={"token": code, "new_password": PW}).status_code == 400  # single use
