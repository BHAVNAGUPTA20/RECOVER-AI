"""Row-level patient access control (server-side).

Knowing a patient identifier never grants access. A request succeeds only if:
  * patient and user are in the same tenant (else 404 — existence is not revealed), and
  * patient role  → the user's own linked record;
  * caregiver     → an active, unrevoked CaregiverLink with the required scope;
  * clinical role → care-team membership, assignment to the patient's current ward,
                     or an unexpired break-glass grant (justified + audited);
  * all other roles → no row-level clinical access.
"""
from __future__ import annotations

from typing import Optional

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.rbac import CLINICAL_ROLES
from ..models import (BreakGlassAccess, CareTeamMember, CaregiverLink, Encounter, Patient, User,
                      WardAssignment, utcnow)
from . import audit

CAREGIVER_SCOPES = {
    "recovery_checklist": "See the recovery checklist and milestones",
    "report_symptoms": "Report symptoms and observations on the patient's behalf",
    "appointments": "See follow-up appointments",
    "discharge_instructions": "See discharge instructions",
    "mobility_support": "Record mobility assistance",
    "manage_consents": "Manage consents (lawful guardian only)",
}


def current_encounter(db: Session, patient_id: str) -> Optional[Encounter]:
    return db.execute(
        select(Encounter).where(Encounter.patient_id == patient_id)
        .order_by(Encounter.status.asc(), Encounter.surgery_at.desc())
    ).scalars().first()


def active_break_glass(db: Session, user: User, patient_id: str) -> Optional[BreakGlassAccess]:
    return db.execute(
        select(BreakGlassAccess).where(
            BreakGlassAccess.user_id == user.id, BreakGlassAccess.patient_id == patient_id,
            BreakGlassAccess.expires_at > utcnow())
    ).scalars().first()


def clinical_relationship(db: Session, user: User, patient: Patient) -> Optional[str]:
    encs = db.execute(select(Encounter).where(Encounter.patient_id == patient.id)).scalars().all()
    enc_ids = [e.id for e in encs]
    if enc_ids and db.execute(select(CareTeamMember.id).where(
            CareTeamMember.user_id == user.id, CareTeamMember.encounter_id.in_(enc_ids))).first():
        return "care_team"
    ward_ids = {e.ward_id for e in encs if e.ward_id and e.status == "active" and e.care_setting in {"PACU", "WARD"}}
    if ward_ids and db.execute(select(WardAssignment.id).where(
            WardAssignment.user_id == user.id, WardAssignment.ward_id.in_(ward_ids))).first():
        return "ward_assignment"
    if active_break_glass(db, user, patient.id):
        return "break_glass"
    return None


def caregiver_link(db: Session, user: User, patient_id: str) -> Optional[CaregiverLink]:
    return db.execute(select(CaregiverLink).where(
        CaregiverLink.caregiver_user_id == user.id, CaregiverLink.patient_id == patient_id,
        CaregiverLink.revoked_at.is_(None))).scalars().first()


def get_patient_for(db: Session, user: User, patient_id: str, *, scope: Optional[str] = None,
                    ip: Optional[str] = None, audit_action: str = "patient.access") -> tuple[Patient, str]:
    """Load a patient and verify access. Returns (patient, basis). Raises 404/403. Audits outcome."""
    patient = db.get(Patient, patient_id)
    if patient is None or patient.tenant_id != user.tenant_id:
        audit.record(db, "patient.access_denied", user=user, resource_type="patient", resource_id=patient_id,
                     outcome="denied", detail={"reason": "not_found_or_other_tenant"}, ip=ip, commit=True)
        raise HTTPException(status_code=404, detail="Patient not found")
    basis: Optional[str] = None
    if user.role == "patient":
        basis = "self" if user.patient_id == patient.id else None
    elif user.role == "caregiver":
        link = caregiver_link(db, user, patient.id)
        if link and (scope is None or scope in (link.scopes or [])):
            guardian_ok = link.is_guardian and link.verification_status == "verified"
            if scope != "manage_consents" or guardian_ok:
                basis = "caregiver_link"
    elif user.role in CLINICAL_ROLES:
        basis = clinical_relationship(db, user, patient)
    if basis is None:
        audit.record(db, "patient.access_denied", user=user, resource_type="patient", resource_id=patient.id,
                     patient_id=patient.id, outcome="denied", detail={"scope": scope}, ip=ip, commit=True)
        if user.role in CLINICAL_ROLES:
            raise HTTPException(status_code=403, detail={
                "message": "You are not in this patient's care team or assigned ward.",
                "break_glass_available": True})
        raise HTTPException(status_code=404, detail="Patient not found")
    audit.record(db, audit_action, user=user, resource_type="patient", resource_id=patient.id,
                 patient_id=patient.id, detail={"basis": basis, "scope": scope}, ip=ip)
    return patient, basis


def accessible_encounters(db: Session, user: User) -> list[Encounter]:
    """Encounters a clinical user may see on worklists (care team + ward + break-glass)."""
    if user.role not in CLINICAL_ROLES:
        return []
    team = select(CareTeamMember.encounter_id).where(CareTeamMember.user_id == user.id)
    wards = select(WardAssignment.ward_id).where(WardAssignment.user_id == user.id)
    bg = select(BreakGlassAccess.patient_id).where(BreakGlassAccess.user_id == user.id,
                                                   BreakGlassAccess.expires_at > utcnow())
    q = select(Encounter).where(
        Encounter.tenant_id == user.tenant_id,
        (Encounter.id.in_(team))
        | ((Encounter.ward_id.in_(wards)) & (Encounter.status == "active") & (Encounter.care_setting.in_(["PACU", "WARD"])))
        | (Encounter.patient_id.in_(bg)))
    return list(db.execute(q).scalars().unique())
