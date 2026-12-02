"""Role-based access control: the single source of truth for permissions.

Permissions are checked on the server for every request (``require(...)`` in
``api/deps.py``). Row-level patient access is enforced separately in
``services/access.py`` (care-team / ward / self / caregiver scope / break-glass).
"""
from __future__ import annotations

ROLES = {
    "nurse": "Nurse",
    "resident": "Resident / junior doctor",
    "consultant": "Consultant / attending",
    "patient": "Patient",
    "caregiver": "Caregiver / guardian",
    "hospital_admin": "Hospital administrator",
    "quality_officer": "Quality / research officer",
    "system_admin": "System administrator",
}

CLINICAL_ROLES = {"nurse", "resident", "consultant"}

PERMISSIONS: dict[str, str] = {
    "patient.read_clinical": "Read the clinical record of patients in the user's care relationship",
    "observation.create": "Record observations and assessments",
    "observation.amend": "Amend an observation (original retained; reason required)",
    "nursing.assessment": "Complete structured nursing assessments",
    "note.nursing": "Write nursing notes",
    "note.resident_review": "Write resident clinical review notes",
    "note.consultant_review": "Write and sign consultant reviews",
    "note.countersign": "Countersign resident reviews",
    "task.work": "View and update clinical tasks",
    "escalate.to_resident": "Escalate a concern to the resident team",
    "escalate.to_consultant": "Escalate a concern to the consultant",
    "handover.write": "Create and sign structured handovers",
    "encounter.transfer": "Transfer a patient between care settings with signed handover",
    "milestone.record": "Record recovery milestones",
    "investigation.manage": "Track investigations",
    "discharge.prepare": "Prepare discharge checklist",
    "discharge.approve": "Approve discharge (independent clinician decision)",
    "careplan.edit": "Edit consultant-approved care-plan orders (e.g. observation frequency)",
    "outcome.record": "Record postoperative outcomes (complications, ICU, readmission)",
    "summary.generate": "Generate fact-based summaries / SBAR drafts",
    "governance.propose": "Propose clinical pathway / rule-set versions",
    "governance.approve": "Approve clinical pathway / rule-set versions (governance lead)",
    "breakglass.request": "Request time-limited emergency access with justification",
    "self.portal": "Use the patient recovery companion for own record",
    "caregiver.portal": "Use the caregiver view for linked patients within granted scopes",
    "consent.manage_own": "Give or withdraw own consents and manage caregiver sharing",
    "rights.request": "Submit data-principal rights requests and grievances",
    "abdm.consent_decide": "Approve or deny ABDM consent requests (mock HIE-CM)",
    "analytics.operational": "View operational analytics (aggregate, minimum necessary)",
    "quality.read": "View quality and outcome analytics",
    "quality.export": "Export de-identified quality datasets",
    "org.manage": "Manage departments and wards",
    "user.manage": "Provision, deactivate and reset users within the tenant",
    "privacy.manage": "Handle data-rights requests, grievances and breach workflow",
    "breakglass.review": "Review emergency-access events",
    "audit.read_tenant": "Read the tenant audit trail (read-only)",
    "audit.read_all": "Read the platform audit trail and verify the hash chain",
    "tenant.manage": "Create and configure hospital tenants",
    "integration.read": "View integration status",
    "integration.manage": "Configure integrations and run demo exchanges",
    "fhir.export": "Export a patient's record as a FHIR bundle",
    "abdm.request": "Raise ABDM (mock) consent requests / link care contexts",
}

_CLINICAL_COMMON = {
    "patient.read_clinical", "observation.create", "observation.amend", "task.work",
    "handover.write", "encounter.transfer", "milestone.record", "summary.generate",
    "breakglass.request",
}

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "nurse": _CLINICAL_COMMON | {"nursing.assessment", "note.nursing", "escalate.to_resident"},
    "resident": _CLINICAL_COMMON | {
        "note.resident_review", "escalate.to_consultant", "investigation.manage",
        "discharge.prepare", "outcome.record", "fhir.export", "abdm.request",
    },
    "consultant": _CLINICAL_COMMON | {
        "note.consultant_review", "note.countersign", "escalate.to_consultant", "investigation.manage",
        "discharge.prepare", "discharge.approve", "careplan.edit", "outcome.record",
        "governance.propose", "fhir.export", "abdm.request", "integration.read",
    },
    "patient": {"self.portal", "consent.manage_own", "rights.request", "abdm.consent_decide"},
    "caregiver": {"caregiver.portal"},
    "hospital_admin": {
        "analytics.operational", "org.manage", "user.manage", "privacy.manage", "breakglass.review",
        "audit.read_tenant", "integration.read", "integration.manage",
    },
    "quality_officer": {"quality.read", "quality.export", "analytics.operational"},
    "system_admin": {"tenant.manage", "user.manage", "audit.read_all", "audit.read_tenant",
                     "integration.read", "integration.manage"},
}


def has_permission(user, permission: str) -> bool:
    if user is None or not user.is_active:
        return False
    perms = ROLE_PERMISSIONS.get(user.role, set())
    if permission == "governance.approve":
        return user.role == "consultant" and bool(user.governance_lead)
    return permission in perms


def permissions_for(user) -> list[str]:
    perms = set(ROLE_PERMISSIONS.get(user.role, set()))
    if user.role == "consultant" and user.governance_lead:
        perms.add("governance.approve")
    return sorted(perms)


def permission_matrix() -> dict:
    return {
        "roles": ROLES,
        "permissions": PERMISSIONS,
        "matrix": {role: sorted(perms | ({"governance.approve (governance lead only)"} if role == "consultant" else set()))
                   for role, perms in ROLE_PERMISSIONS.items()},
    }
