"""FHIR mapping, ABDM mock adapters and HMIS import (validation, idempotency, retry, duplicates)."""
import pytest
from fhir.resources.R4B.bundle import Bundle

from conftest import enc_id
from recover_ai.integrations.abdm.abha_adapter import AbhaError, MockAbhaAdapter
from recover_ai.integrations.abdm.hpr_adapter import verify_hpr
from recover_ai.integrations.abdm.sandbox_config import lifecycle
from recover_ai.integrations.ehr.base import PermanentIntegrationError, RetryPolicy, map_code
from recover_ai.integrations.ehr.mock_hmis import MockHmisAdapter


def test_generic_bundle_is_valid_fhir_with_loinc(login, db):
    eid, _ = enc_id(db, "RA-1002")
    b = login("consultant.meera").get(f"/api/integrations/fhir/encounters/{eid}").json()
    Bundle.model_validate(b)  # structural FHIR validation (R4B models)
    obs = [e["resource"] for e in b["entry"] if e["resource"]["resourceType"] == "Observation"]
    codes = {c["code"] for o in obs for c in o["code"].get("coding", [])}
    assert {"8867-4", "8310-5", "59408-5", "9279-1", "85354-9"} <= codes
    kinds = {e["resource"]["resourceType"] for e in b["entry"]}
    assert {"Patient", "Organization", "Encounter", "Procedure", "CarePlan", "CareTeam", "Practitioner", "Provenance"} <= kinds
    assert all(e["fullUrl"].startswith("urn:uuid:") and len(e["fullUrl"]) == 45 for e in b["entry"])


def test_abdm_document_bundle_profiles_and_references(login, db):
    eid, _ = enc_id(db, "RA-1004")
    b = login("consultant.meera").get(f"/api/integrations/fhir/encounters/{eid}?profile=abdm").json()
    Bundle.model_validate(b)
    assert b["type"] == "document" and b["meta"]["profile"][0].endswith("/DocumentBundle")
    comp = b["entry"][0]["resource"]
    assert comp["resourceType"] == "Composition" and comp["type"]["coding"][0]["code"] == "373942005"
    assert comp["meta"]["profile"][0] == "https://nrces.in/ndhm/fhir/r4/StructureDefinition/DischargeSummaryRecord"
    full = {e["fullUrl"] for e in b["entry"]}
    refs = []

    def walk(x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k == "reference":
                    refs.append(v)
                else:
                    walk(v)
        elif isinstance(x, list):
            for i in x:
                walk(i)
    walk(b)
    assert refs and all(r in full for r in refs)  # every reference resolves inside the bundle
    pat = next(e["resource"] for e in b["entry"] if e["resource"]["resourceType"] == "Patient")
    assert any(i["value"] == "demo.vikram@sbx" for i in pat["identifier"])


def test_fhir_export_permissions(login, db):
    eid, _ = enc_id(db, "RA-1002")
    assert login("nurse.asha").get(f"/api/integrations/fhir/encounters/{eid}").status_code == 403
    assert login("nurse.coastal").get(f"/api/integrations/fhir/encounters/{eid}").status_code == 403


def test_abdm_status_never_claims_connection(monkeypatch):
    lc = lifecycle({})
    assert lc["stage"] == "mock_mode" and not lc["live_calls_enabled"]
    from recover_ai.core import config
    monkeypatch.setattr(config.get_settings(), "abdm_mode", "sandbox")
    assert lifecycle({})["stage"] == "sandbox_config_pending"
    for k, v in {"GATEWAY_URL": "https://example.invalid", "CLIENT_ID": "id", "CLIENT_SECRET": "s", "HIP_ID": "h"}.items():
        monkeypatch.setenv(f"RECOVER_ABDM_SANDBOX_{k}", v)
    assert lifecycle({})["stage"] == "sandbox_config_pending"  # credentials alone are not a connection
    assert lifecycle({"gateway_session_verified_at": "2026-12-01"})["stage"] == "sandbox_connected"
    monkeypatch.setattr(config.get_settings(), "abdm_mode", "production")
    assert lifecycle({"gateway_session_verified_at": "x"})["stage"] == "certification_pending"


def test_mock_abha_and_hpr():
    a = MockAbhaAdapter()
    with pytest.raises(AbhaError):
        a.request_link_otp("12345678901234")  # never accepts Aadhaar/ABHA numbers in demo
    t = a.request_link_otp("demo.test@sbx")
    with pytest.raises(AbhaError):
        a.verify_link_otp(t["txn_id"], "000000")
    t = a.request_link_otp("demo.test@sbx")
    out = a.verify_link_otp(t["txn_id"], "123456")
    assert out["abha_number_masked"].startswith("XX-") and out["mode"] == "mock"
    assert verify_hpr("DEMO-HPR-71-0001")["status"] == "verified_mock"


def test_retry_policy_and_terminology():
    calls = []
    out, attempts = RetryPolicy(attempts=3, base_delay=0).run(lambda: MockHmisAdapter(fail_first=0).fetch("ot_list"), sleep=calls.append)
    assert attempts == 1
    ad = MockHmisAdapter(fail_first=2)
    _, attempts = RetryPolicy(attempts=3, base_delay=0).run(lambda: ad.fetch("ot_list"), sleep=calls.append)
    assert attempts == 3
    with pytest.raises(PermanentIntegrationError):
        bad = MockHmisAdapter(fail_first=5)
        RetryPolicy(attempts=3, base_delay=0).run(lambda: bad.fetch("ot_list"), sleep=calls.append)
    assert map_code("https://synthetic-hmis.example/hmis-codes", "VS-PULSE") == "hr" and map_code("http://loinc.org", "8310-5") == "temp"


def test_hmis_import_idempotent_duplicate_and_retry(login):
    adm = login("admin.kapoor")
    first = adm.post("/api/integrations/hmis/import", json={"episode": 2, "simulate_transient_failures": 2}).json()
    assert first["status"] == "imported" and first["attempts"] == 3 and first["observation_sets"] == 1
    again = adm.post("/api/integrations/hmis/import", json={"episode": 2}).json()
    assert again["status"] == "idempotent_replay"
    dup = adm.post("/api/integrations/hmis/import", json={"episode": 2, "idempotency_key": "new-key"}).json()
    assert dup["status"] == "duplicate"
    log = adm.get("/api/integrations/status").json()["exchange_log"]
    assert {l["status"] for l in log} >= {"success", "duplicate"}
    assert login("nurse.asha").post("/api/integrations/hmis/import", json={"episode": 1}).status_code == 403


def test_hmis_import_rejects_invalid_bundle(db):
    from recover_ai.integrations.ehr.importer import import_episode
    from recover_ai.models import Tenant, User
    from sqlalchemy import select
    t = db.execute(select(Tenant).where(Tenant.code == "DEMO-NORTHFIELD")).scalars().first()
    u = db.execute(select(User).where(User.username == "admin.kapoor")).scalars().first()
    with pytest.raises(PermanentIntegrationError):
        import_episode(db, t, {"resourceType": "Bundle", "type": "collection", "entry": []}, "bad-1", u)
