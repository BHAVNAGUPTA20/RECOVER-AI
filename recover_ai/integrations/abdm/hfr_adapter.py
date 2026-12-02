"""Health Facility Registry (HFR) linkage. Mock accepts IDs prefixed 'DEMO-HFR-'."""
from __future__ import annotations

from ...core.config import get_settings


def verify_hfr(hfr_id: str) -> dict:
    if get_settings().abdm_mode != "mock":
        return {"status": "not_verified", "mode": get_settings().abdm_mode,
                "message": "HFR linkage requires ABDM onboarding; not enabled in this build."}
    ok = hfr_id.startswith("DEMO-HFR-") and len(hfr_id) >= 12
    return {"status": "linked_mock" if ok else "rejected_mock", "mode": "mock",
            "message": "DEMO MODE — simulated facility registry lookup" if ok else "DEMO MODE accepts only IDs starting 'DEMO-HFR-'"}
