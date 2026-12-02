"""ABDM environment configuration and evidence-based lifecycle status.

Sandbox and production settings are read from SEPARATE environment variables so
a sandbox credential can never be used against production by accident. The
status shown in the UI is derived from configuration and recorded evidence —
it is never set to 'connected' without a verified gateway session.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from ...core.config import get_settings

STAGES = [
    ("mock_mode", "Mock mode (DEMO)", "In-process simulation with synthetic data. No ABDM system is contacted."),
    ("sandbox_config_pending", "Sandbox configuration pending", "Sandbox client credentials / HIP-HIU registration not yet configured or not verified."),
    ("sandbox_connected", "Sandbox connected", "A gateway session with the ABDM sandbox has been verified."),
    ("integration_testing", "Integration testing", "Milestone test cases (M1 ABHA, M2 HIP, M3 HIU) in progress in the sandbox."),
    ("certification_pending", "Certification pending", "Milestones passed; functional approval, WASA / security audit and NHA approval pending."),
    ("production_enabled", "Production enabled", "Certified and approved for production. Requires production credentials issued by NHA."),
]


@dataclass
class AbdmEnvironment:
    name: str
    gateway_url: str
    client_id: str
    client_secret: str
    cm_id: str
    hip_id: str
    hiu_id: str

    @property
    def credentials_present(self) -> bool:
        return all([self.gateway_url, self.client_id, self.client_secret, self.hip_id])

    def redacted(self) -> dict[str, Any]:
        return {"name": self.name, "gateway_url": self.gateway_url or None, "client_id": (self.client_id[:4] + "…") if self.client_id else None,
                "client_secret": "configured" if self.client_secret else None, "cm_id": self.cm_id or None,
                "hip_id": self.hip_id or None, "hiu_id": self.hiu_id or None}


def _env(prefix: str, name: str) -> AbdmEnvironment:
    g = lambda k: os.environ.get(f"{prefix}_{k}", "")  # noqa: E731
    return AbdmEnvironment(name=name, gateway_url=g("GATEWAY_URL"), client_id=g("CLIENT_ID"), client_secret=g("CLIENT_SECRET"),
                           cm_id=g("CM_ID") or ("sbx" if name == "sandbox" else ""), hip_id=g("HIP_ID"), hiu_id=g("HIU_ID"))


def sandbox_env() -> AbdmEnvironment:
    return _env("RECOVER_ABDM_SANDBOX", "sandbox")


def production_env() -> AbdmEnvironment:
    return _env("RECOVER_ABDM_PROD", "production")


def lifecycle(evidence: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compute the honest lifecycle stage from mode + configuration + recorded evidence."""
    evidence = evidence or {}
    mode = get_settings().abdm_mode
    sb = sandbox_env()
    blockers: list[str] = []
    if mode == "mock":
        stage = "mock_mode"
        blockers.append("Register on the ABDM sandbox and configure RECOVER_ABDM_SANDBOX_* variables")
    elif mode == "sandbox":
        if not sb.credentials_present:
            stage = "sandbox_config_pending"
            blockers.append("Sandbox credentials incomplete (gateway URL, client ID/secret, HIP ID)")
        elif not evidence.get("gateway_session_verified_at"):
            stage = "sandbox_config_pending"
            blockers.append("Credentials present but no verified gateway session — run the connectivity check")
        else:
            ms = evidence.get("milestones", {})
            if all(ms.get(m) == "approved" for m in ("M1", "M2", "M3")):
                stage = "certification_pending"
                blockers.append("Functional approval, WASA / safe-to-host certificate and NHA production approval required")
            elif any(ms.get(m) for m in ("M1", "M2", "M3")):
                stage = "integration_testing"
            else:
                stage = "sandbox_connected"
    else:  # production requested
        cert = evidence.get("certification", {})
        if not (cert.get("nha_approval") and cert.get("security_audit") and production_env().credentials_present):
            stage = "certification_pending"
            blockers.append("Production mode requested but certification evidence / production credentials are missing — production calls stay disabled")
        else:
            stage = "production_enabled"
    idx = [s[0] for s in STAGES].index(stage)
    return {"mode": mode, "stage": stage,
            "stages": [{"code": c, "label": l, "description": d, "state": "done" if i < idx else ("current" if i == idx else "pending")}
                       for i, (c, l, d) in enumerate(STAGES)],
            "blockers": blockers, "sandbox": sb.redacted(), "production": production_env().redacted(),
            "live_calls_enabled": stage in {"sandbox_connected", "integration_testing", "certification_pending"} and mode == "sandbox"
                                  or stage == "production_enabled"}
