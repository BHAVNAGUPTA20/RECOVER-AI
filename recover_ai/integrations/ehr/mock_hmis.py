"""Synthetic hospital systems for DEMO MODE: HMIS (registration + OT list),
LIS (lab results) and a bedside-monitoring gateway. All data is fictional."""
from __future__ import annotations

from datetime import timedelta
from typing import Any

from ...models import utcnow
from .base import HospitalSystemAdapter, TransientIntegrationError

HMIS_CODES = "https://synthetic-hmis.example/hmis-codes"


def _incoming(n: int) -> dict[str, Any]:
    now = utcnow().replace(microsecond=0)
    pid, eid = f"hmis-pt-{n}", f"hmis-enc-{n}"
    surg = now - timedelta(hours=1, minutes=10 * n)
    procs = {1: ("Laparoscopic appendicectomy", "GEN-LAP", "General & abdominal surgery", 31, "female"),
             2: ("Total knee arthroplasty", "ORTHO-ARTHRO", "Orthopaedics", 69, "male")}
    proc, pathway, spec, age, sex = procs[n]
    obs = []
    for i, (code, val) in enumerate([("VS-PULSE", 84 + n), ("VS-SBP", 128), ("VS-DBP", 76), ("VS-SPO2", 97), ("VS-RESP", 16), ("VS-TEMP", 36.7), ("PAIN-NRS", 3)]):
        obs.append({"resourceType": "Observation", "id": f"{eid}-o{i}", "status": "final",
                    "code": {"coding": [{"system": HMIS_CODES, "code": code}]},
                    "subject": {"reference": f"Patient/{pid}"}, "encounter": {"reference": f"Encounter/{eid}"},
                    "effectiveDateTime": (surg + timedelta(minutes=20)).isoformat() + "Z",
                    "valueQuantity": {"value": val}})
    return {"resourceType": "Bundle", "type": "collection", "id": f"hmis-bundle-{n}",
            "meta": {"tag": [{"system": "https://recover.ai/fhir/tags", "code": "synthetic"}]},
            "entry": [
                {"resource": {"resourceType": "Patient", "id": pid, "gender": sex,
                              "identifier": [{"system": "https://synthetic-hmis.example/mrn", "value": f"HMIS-{7000 + n}"}],
                              "name": [{"text": f"Synthetic HMIS Patient {n}"}],
                              "extension": [{"url": "https://recover.ai/fhir/age-years", "valueInteger": age}]}},
                {"resource": {"resourceType": "Encounter", "id": eid, "status": "in-progress",
                              "class": {"system": "http://terminology.hl7.org/CodeSystem/v3-ActCode", "code": "IMP"},
                              "subject": {"reference": f"Patient/{pid}"}, "period": {"start": surg.isoformat() + "Z"},
                              "extension": [{"url": "https://recover.ai/fhir/pathway", "valueString": pathway},
                                            {"url": "https://recover.ai/fhir/procedure", "valueString": proc},
                                            {"url": "https://recover.ai/fhir/specialty", "valueString": spec},
                                            {"url": "https://recover.ai/fhir/anaesthesia", "valueString": "General anaesthesia"}]}},
                *({"resource": o} for o in obs),
            ]}


class MockHmisAdapter(HospitalSystemAdapter):
    system = "HMIS"

    def __init__(self, fail_first: int = 0):
        self._fail = fail_first

    def fetch(self, operation: str, **params) -> dict[str, Any]:
        if self._fail > 0:
            self._fail -= 1
            raise TransientIntegrationError("Simulated HMIS timeout")
        if operation == "ot_list":
            return {"resourceType": "Bundle", "type": "searchset",
                    "entry": [{"resource": {"resourceType": "Encounter", "id": f"hmis-enc-{n}", "status": "in-progress"}} for n in (1, 2)]}
        if operation == "episode":
            return _incoming(int(params["n"]))
        raise ValueError(operation)


class MockLisAdapter(HospitalSystemAdapter):
    system = "LIS"

    def fetch(self, operation: str, **params) -> dict[str, Any]:
        return {"resourceType": "DiagnosticReport", "status": "final", "code": {"text": params.get("test", "Full blood count")},
                "conclusion": "SYNTHETIC RESULT — values for demonstration only.", "issued": utcnow().isoformat() + "Z"}


class MockMonitoringGateway(HospitalSystemAdapter):
    system = "MONITORING"

    def fetch(self, operation: str, **params) -> dict[str, Any]:
        return {"resourceType": "Bundle", "type": "collection", "entry": [], "note": "No monitoring interface configured (mock)."}
