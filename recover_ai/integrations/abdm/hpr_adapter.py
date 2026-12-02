"""Healthcare Professional Registry (HPR) verification. Mock accepts IDs prefixed
'DEMO-HPR-'; sandbox/production require ABDM onboarding."""
from __future__ import annotations

from ...core.config import get_settings


def verify_hpr(hpr_id: str) -> dict:
    if get_settings().abdm_mode != "mock":
        return {"status": "not_verified", "mode": get_settings().abdm_mode,
                "message": "HPR verification requires ABDM sandbox onboarding; not enabled in this build."}
    ok = hpr_id.startswith("DEMO-HPR-") and len(hpr_id) >= 12
    return {"status": "verified_mock" if ok else "rejected_mock", "mode": "mock",
            "message": "DEMO MODE — simulated registry lookup" if ok else "DEMO MODE accepts only IDs starting 'DEMO-HPR-'"}
