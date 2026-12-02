"""SQLAlchemy data model for RECOVER AI.

Grouped as: organisation & identity, clinical record, workflow, governance,
privacy (DPDP), audit, and interoperability (ABDM / FHIR / HMIS).
Every patient-linked table carries ``tenant_id`` so tenant isolation can be
enforced in every query.
"""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text,
                        UniqueConstraint, event)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from ..core.security import EncryptedText


def uid() -> str:
    return uuid.uuid4().hex


def utcnow() -> datetime:
    """Naive UTC timestamp (stored consistently across SQLite and PostgreSQL)."""
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Base(DeclarativeBase):
    type_annotation_map = {dict[str, Any]: JSON, list[Any]: JSON}


# =====================================================================
# Organisation and identity
# =====================================================================
class Tenant(Base):
    __tablename__ = "tenants"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    code: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    facility_type: Mapped[str] = mapped_column(String(60), default="Tertiary teaching hospital")
    city: Mapped[Optional[str]] = mapped_column(String(80))
    state: Mapped[Optional[str]] = mapped_column(String(80))
    hfr_id: Mapped[Optional[str]] = mapped_column(String(40))
    hfr_status: Mapped[str] = mapped_column(String(30), default="not_linked")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    data_origin: Mapped[str] = mapped_column(String(20), default="synthetic")
    escalation_contacts: Mapped[list[Any]] = mapped_column(JSON, default=list)
    retention_policy: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Department(Base):
    __tablename__ = "departments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    name: Mapped[str] = mapped_column(String(120))
    specialty: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Ward(Base):
    __tablename__ = "wards"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"))
    name: Mapped[str] = mapped_column(String(120))
    care_setting: Mapped[str] = mapped_column(String(20))  # PACU | WARD | DAYCARE
    beds: Mapped[int] = mapped_column(Integer, default=20)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class User(Base):
    __tablename__ = "users"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[Optional[str]] = mapped_column(ForeignKey("tenants.id"), index=True)
    username: Mapped[str] = mapped_column(String(80), unique=True)
    display_name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(30), index=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    must_change_password: Mapped[bool] = mapped_column(Boolean, default=False)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"))
    governance_lead: Mapped[bool] = mapped_column(Boolean, default=False)
    patient_id: Mapped[Optional[str]] = mapped_column(ForeignKey("patients.id"))
    hpr_id: Mapped[Optional[str]] = mapped_column(String(40))
    hpr_status: Mapped[str] = mapped_column(String(30), default="not_verified")
    failed_logins: Mapped[int] = mapped_column(Integer, default=0)
    locked_until: Mapped[Optional[datetime]] = mapped_column(DateTime)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_login_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    deactivated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class WardAssignment(Base):
    __tablename__ = "ward_assignments"
    __table_args__ = (UniqueConstraint("user_id", "ward_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    ward_id: Mapped[str] = mapped_column(ForeignKey("wards.id"), index=True)


class AuthSession(Base):
    __tablename__ = "auth_sessions"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)  # sha256 digest of token
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    ip: Mapped[Optional[str]] = mapped_column(String(64))
    user_agent: Mapped[Optional[str]] = mapped_column(String(255))


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    used_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_by: Mapped[Optional[str]] = mapped_column(String(32))


class DemoOutbox(Base):
    """Stand-in for an email/SMS gateway in demo mode (e.g. password reset links)."""
    __tablename__ = "demo_outbox"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    recipient_user_id: Mapped[Optional[str]] = mapped_column(String(32))
    channel: Mapped[str] = mapped_column(String(20), default="email")
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# =====================================================================
# Clinical record
# =====================================================================
class Patient(Base):
    __tablename__ = "patients"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    mrn: Mapped[str] = mapped_column(String(40), index=True)  # hospital pseudonymous identifier
    display_label: Mapped[str] = mapped_column(EncryptedText)  # encrypted at application level
    age_years: Mapped[int] = mapped_column(Integer)
    sex: Mapped[str] = mapped_column(String(12), default="unknown")
    contact_phone: Mapped[Optional[str]] = mapped_column(EncryptedText)
    preferred_language: Mapped[str] = mapped_column(String(8), default="en")
    abha_address: Mapped[Optional[str]] = mapped_column(String(120))
    abha_number_masked: Mapped[Optional[str]] = mapped_column(String(32))
    abha_linked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    abha_link_mode: Mapped[Optional[str]] = mapped_column(String(20))
    data_origin: Mapped[str] = mapped_column(String(20), default="synthetic")
    scenario: Mapped[Optional[str]] = mapped_column(String(160))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    __table_args__ = (UniqueConstraint("tenant_id", "mrn"),)

    @property
    def is_paediatric(self) -> bool:
        return self.age_years < 18


class Encounter(Base):
    """A surgical recovery episode, from PACU arrival to follow-up completion."""
    __tablename__ = "encounters"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    department_id: Mapped[Optional[str]] = mapped_column(ForeignKey("departments.id"))
    ward_id: Mapped[Optional[str]] = mapped_column(ForeignKey("wards.id"), index=True)
    procedure: Mapped[str] = mapped_column(String(200))
    specialty: Mapped[str] = mapped_column(String(80))
    pathway_code: Mapped[str] = mapped_column(String(40))
    anaesthesia_type: Mapped[Optional[str]] = mapped_column(String(80))
    asa_class: Mapped[Optional[str]] = mapped_column(String(10))
    preop_context: Mapped[Optional[str]] = mapped_column(Text)
    intraop_summary: Mapped[Optional[str]] = mapped_column(Text)
    surgery_at: Mapped[datetime] = mapped_column(DateTime)
    care_setting: Mapped[str] = mapped_column(String(20), index=True)  # PACU | WARD | HOME | CLOSED
    setting_since: Mapped[Optional[datetime]] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="active")
    consultant_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    resident_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    primary_nurse_id: Mapped[Optional[str]] = mapped_column(ForeignKey("users.id"))
    obs_interval_override_min: Mapped[Optional[int]] = mapped_column(Integer)
    care_plan_notes: Mapped[Optional[str]] = mapped_column(Text)
    care_plan_approved_by: Mapped[Optional[str]] = mapped_column(String(32))
    care_plan_approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    discharged_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    closed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)

    patient: Mapped[Patient] = relationship(lazy="joined")


class CareTeamMember(Base):
    __tablename__ = "care_team_members"
    __table_args__ = (UniqueConstraint("encounter_id", "user_id"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    team_role: Mapped[str] = mapped_column(String(30))
    added_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Observation(Base):
    """One assessment / check-in. Physiological, functional and symptom fields are all
    optional: absent values are stored as NULL and never interpreted as normal."""
    __tablename__ = "observations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    entered_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    recorded_by: Mapped[Optional[str]] = mapped_column(String(32))
    source: Mapped[str] = mapped_column(String(30))  # nurse|resident|consultant|patient|caregiver|ehr_import|legacy_import|seed
    care_setting: Mapped[str] = mapped_column(String(20))
    # physiology
    hr: Mapped[Optional[float]] = mapped_column(Float)
    sbp: Mapped[Optional[float]] = mapped_column(Float)
    dbp: Mapped[Optional[float]] = mapped_column(Float)
    spo2: Mapped[Optional[float]] = mapped_column(Float)
    rr: Mapped[Optional[float]] = mapped_column(Float)
    temp: Mapped[Optional[float]] = mapped_column(Float)
    o2_therapy: Mapped[Optional[bool]] = mapped_column(Boolean)
    # pain and symptoms
    pain_score: Mapped[Optional[int]] = mapped_column(Integer)
    pain_tool: Mapped[Optional[str]] = mapped_column(String(20))  # NRS | FLACC | FACES
    pain_interferes_mobility: Mapped[Optional[bool]] = mapped_column(Boolean)
    ponv: Mapped[Optional[int]] = mapped_column(Integer)  # 0 none,1 nausea,2 vomited once,3 persistent vomiting
    # function
    mobility_level: Mapped[Optional[int]] = mapped_column(Integer)  # 0 bed,1 sitting out,2 walking with help,3 independent
    oral_intake: Mapped[Optional[int]] = mapped_column(Integer)  # 0 nil,1 sips,2 reduced,3 adequate
    sleep_quality: Mapped[Optional[int]] = mapped_column(Integer)  # 0 poor .. 3 good
    # wound and red-flag symptoms
    wound_status: Mapped[Optional[str]] = mapped_column(String(20))  # clean|ooze|discharge|bleeding|not_assessed
    bleeding: Mapped[Optional[bool]] = mapped_column(Boolean)
    breathless: Mapped[Optional[bool]] = mapped_column(Boolean)
    confusion: Mapped[Optional[bool]] = mapped_column(Boolean)
    fever_reported: Mapped[Optional[bool]] = mapped_column(Boolean)
    wound_pain_increasing: Mapped[Optional[bool]] = mapped_column(Boolean)
    chest_pain: Mapped[Optional[bool]] = mapped_column(Boolean)
    calf_pain: Mapped[Optional[bool]] = mapped_column(Boolean)
    # intake / output
    intake_ml: Mapped[Optional[int]] = mapped_column(Integer)
    urine_output_ml: Mapped[Optional[int]] = mapped_column(Integer)
    drain_output_ml: Mapped[Optional[int]] = mapped_column(Integer)
    notes: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="final")  # final|amended|entered_in_error
    amends_id: Mapped[Optional[str]] = mapped_column(String(32))
    amendment_reason: Mapped[Optional[str]] = mapped_column(Text)


class ClinicalNote(Base):
    __tablename__ = "clinical_notes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    author_id: Mapped[str] = mapped_column(ForeignKey("users.id"))
    author_role: Mapped[str] = mapped_column(String(30))
    note_type: Mapped[str] = mapped_column(String(30))  # nursing|resident_review|consultant_review|escalation
    assessment: Mapped[str] = mapped_column(Text)
    plan: Mapped[Optional[str]] = mapped_column(Text)
    concerns_reviewed: Mapped[list[Any]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="draft")  # draft|signed
    signed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    countersigned_by: Mapped[Optional[str]] = mapped_column(String(32))
    countersigned_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    linked_task_ids: Mapped[list[Any]] = mapped_column(JSON, default=list)
    ai_synthesis_viewed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[Optional[str]] = mapped_column(ForeignKey("encounters.id"), index=True)
    patient_id: Mapped[Optional[str]] = mapped_column(ForeignKey("patients.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[Optional[str]] = mapped_column(Text)
    category: Mapped[str] = mapped_column(String(40))
    target_role: Mapped[str] = mapped_column(String(30))
    assigned_to: Mapped[Optional[str]] = mapped_column(String(32))
    priority: Mapped[str] = mapped_column(String(20), default="routine")  # urgent_review|routine
    status: Mapped[str] = mapped_column(String(20), default="open")  # open|acknowledged|done|cancelled
    due_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_by: Mapped[str] = mapped_column(String(40))  # user id or "engine"
    source_key: Mapped[Optional[str]] = mapped_column(String(200), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    acknowledged_by: Mapped[Optional[str]] = mapped_column(String(32))
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    completed_by: Mapped[Optional[str]] = mapped_column(String(32))
    completion_note: Mapped[Optional[str]] = mapped_column(Text)


class Handover(Base):
    __tablename__ = "handovers"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    handover_type: Mapped[str] = mapped_column(String(30))  # PACU_TO_WARD | SHIFT | CLINICIAN
    situation: Mapped[str] = mapped_column(Text)
    background: Mapped[str] = mapped_column(Text)
    assessment: Mapped[str] = mapped_column(Text)
    recommendation: Mapped[str] = mapped_column(Text)
    source_facts: Mapped[list[Any]] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(20), default="draft")
    author_id: Mapped[str] = mapped_column(String(32))
    signed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    received_by: Mapped[Optional[str]] = mapped_column(String(32))
    received_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class PassportEvent(Base):
    __tablename__ = "passport_events"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    encounter_id: Mapped[Optional[str]] = mapped_column(ForeignKey("encounters.id"), index=True)
    occurred_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    phase: Mapped[str] = mapped_column(String(20))
    event_type: Mapped[str] = mapped_column(String(40))
    title: Mapped[str] = mapped_column(String(200))
    detail: Mapped[Optional[str]] = mapped_column(Text)
    actor_id: Mapped[Optional[str]] = mapped_column(String(32))
    actor_role: Mapped[Optional[str]] = mapped_column(String(30))
    patient_visible: Mapped[bool] = mapped_column(Boolean, default=True)


class MilestoneRecord(Base):
    __tablename__ = "milestone_records"
    __table_args__ = (UniqueConstraint("encounter_id", "milestone_code"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    milestone_code: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20))  # achieved|not_applicable
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    recorded_by: Mapped[Optional[str]] = mapped_column(String(32))
    note: Mapped[Optional[str]] = mapped_column(Text)


class Investigation(Base):
    __tablename__ = "investigations"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    name: Mapped[str] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="requested")  # requested|resulted|reviewed
    requested_by: Mapped[str] = mapped_column(String(32))
    requested_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    result_summary: Mapped[Optional[str]] = mapped_column(Text)
    resulted_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(32))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class DischargeRecord(Base):
    __tablename__ = "discharge_records"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), unique=True)
    checklist: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    instructions_en: Mapped[Optional[str]] = mapped_column(Text)
    instructions_hi: Mapped[Optional[str]] = mapped_column(Text)
    prepared_by: Mapped[Optional[str]] = mapped_column(String(32))
    prepared_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    approved_by: Mapped[Optional[str]] = mapped_column(String(32))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    approval_note: Mapped[Optional[str]] = mapped_column(Text)
    open_concerns_acknowledged: Mapped[Optional[str]] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="in_preparation")  # in_preparation|ready_for_approval|approved


class Appointment(Base):
    __tablename__ = "appointments"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    encounter_id: Mapped[Optional[str]] = mapped_column(ForeignKey("encounters.id"))
    scheduled_at: Mapped[datetime] = mapped_column(DateTime)
    kind: Mapped[str] = mapped_column(String(120))
    location: Mapped[Optional[str]] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(20), default="scheduled")  # scheduled|completed|missed|cancelled


class ClinicalOutcome(Base):
    __tablename__ = "clinical_outcomes"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"), index=True)
    outcome_type: Mapped[str] = mapped_column(String(40))  # complication|unplanned_icu|readmission|reoperation
    description: Mapped[str] = mapped_column(Text)
    occurred_at: Mapped[datetime] = mapped_column(DateTime)
    recorded_by: Mapped[str] = mapped_column(String(32))
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


# =====================================================================
# Clinical governance
# =====================================================================
class Pathway(Base):
    __tablename__ = "pathways"
    __table_args__ = (UniqueConstraint("tenant_id", "code", "version"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    specialty: Mapped[str] = mapped_column(String(80))
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30))  # draft|pending_approval|active|retired
    demo_only: Mapped[bool] = mapped_column(Boolean, default=True)
    definition: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_by: Mapped[Optional[str]] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    approved_by: Mapped[Optional[str]] = mapped_column(String(32))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    change_note: Mapped[Optional[str]] = mapped_column(Text)


class RuleSet(Base):
    __tablename__ = "rule_sets"
    __table_args__ = (UniqueConstraint("tenant_id", "code", "version"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    population: Mapped[str] = mapped_column(String(20))  # adult|paediatric
    version: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[str] = mapped_column(String(30))  # draft|pending_approval|active|retired
    demo_only: Mapped[bool] = mapped_column(Boolean, default=True)
    rules: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_by: Mapped[Optional[str]] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    approved_by: Mapped[Optional[str]] = mapped_column(String(32))
    approved_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    change_note: Mapped[Optional[str]] = mapped_column(Text)


# =====================================================================
# Privacy and data protection (DPDP Act 2023 / DPDP Rules 2025 support)
# =====================================================================
class PrivacyNotice(Base):
    __tablename__ = "privacy_notices"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    version: Mapped[str] = mapped_column(String(20))
    language: Mapped[str] = mapped_column(String(8))
    title: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    legal_review_status: Mapped[str] = mapped_column(String(40), default="template_pending_legal_review")


class ProcessingPurpose(Base):
    __tablename__ = "processing_purposes"
    __table_args__ = (UniqueConstraint("tenant_id", "code"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    code: Mapped[str] = mapped_column(String(40))
    name: Mapped[str] = mapped_column(String(160))
    name_hi: Mapped[Optional[str]] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    description_hi: Mapped[Optional[str]] = mapped_column(Text)
    lawful_basis: Mapped[str] = mapped_column(String(60))  # consent | to_be_determined_by_legal_review
    requires_consent: Mapped[bool] = mapped_column(Boolean, default=True)
    data_categories: Mapped[list[Any]] = mapped_column(JSON, default=list)
    retention: Mapped[Optional[str]] = mapped_column(String(200))


class ConsentRecord(Base):
    __tablename__ = "consent_records"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    purpose_code: Mapped[str] = mapped_column(String(40))
    data_categories: Mapped[list[Any]] = mapped_column(JSON, default=list)
    notice_version: Mapped[str] = mapped_column(String(20))
    given_by_user_id: Mapped[Optional[str]] = mapped_column(String(32))
    given_by_relationship: Mapped[str] = mapped_column(String(30), default="self")  # self|guardian|staff_recorded
    method: Mapped[str] = mapped_column(String(30), default="app")
    status: Mapped[str] = mapped_column(String(20), default="active")
    given_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    withdrawn_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    withdrawn_by: Mapped[Optional[str]] = mapped_column(String(32))
    withdrawal_reason: Mapped[Optional[str]] = mapped_column(Text)
    guardian_verification: Mapped[Optional[dict[str, Any]]] = mapped_column(JSON)


class CaregiverLink(Base):
    __tablename__ = "caregiver_links"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    caregiver_user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    relationship_label: Mapped[str] = mapped_column(String(60))
    is_guardian: Mapped[bool] = mapped_column(Boolean, default=False)
    scopes: Mapped[list[Any]] = mapped_column(JSON, default=list)
    granted_by_user_id: Mapped[Optional[str]] = mapped_column(String(32))
    granted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    revoked_by: Mapped[Optional[str]] = mapped_column(String(32))
    verification_status: Mapped[str] = mapped_column(String(30), default="not_required")  # verified|pending|not_required
    verification_method: Mapped[Optional[str]] = mapped_column(String(120))
    verified_by: Mapped[Optional[str]] = mapped_column(String(32))
    verified_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class DataRightsRequest(Base):
    __tablename__ = "data_rights_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    requested_by: Mapped[str] = mapped_column(String(32))
    request_type: Mapped[str] = mapped_column(String(30))  # access|correction|erasure|grievance|nomination
    details: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), default="received")  # received|in_review|completed|rejected
    response: Mapped[Optional[str]] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    due_by: Mapped[Optional[datetime]] = mapped_column(DateTime)
    handled_by: Mapped[Optional[str]] = mapped_column(String(32))
    handled_at: Mapped[Optional[datetime]] = mapped_column(DateTime)


class BreachIncident(Base):
    __tablename__ = "breach_incidents"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    discovered_at: Mapped[datetime] = mapped_column(DateTime)
    reported_by: Mapped[str] = mapped_column(String(32))
    severity: Mapped[str] = mapped_column(String(20), default="unassessed")
    affected_estimate: Mapped[Optional[int]] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(30), default="open")  # open|contained|board_notified|closed
    containment_actions: Mapped[Optional[str]] = mapped_column(Text)
    principals_notified_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    board_intimated_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    board_report_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    timeline: Mapped[list[Any]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class BreakGlassAccess(Base):
    __tablename__ = "break_glass_access"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    user_id: Mapped[str] = mapped_column(ForeignKey("users.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    justification: Mapped[str] = mapped_column(Text)
    granted_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    reviewed_by: Mapped[Optional[str]] = mapped_column(String(32))
    reviewed_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    review_outcome: Mapped[Optional[str]] = mapped_column(String(40))
    review_note: Mapped[Optional[str]] = mapped_column(Text)


# =====================================================================
# Audit (append-only, hash-chained)
# =====================================================================
class AuditLog(Base):
    __tablename__ = "audit_log"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tenant_id: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, index=True)
    actor_id: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    actor_role: Mapped[Optional[str]] = mapped_column(String(30))
    action: Mapped[str] = mapped_column(String(60), index=True)
    resource_type: Mapped[Optional[str]] = mapped_column(String(40))
    resource_id: Mapped[Optional[str]] = mapped_column(String(64))
    patient_id: Mapped[Optional[str]] = mapped_column(String(32), index=True)
    outcome: Mapped[str] = mapped_column(String(20), default="success")
    detail: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    ip: Mapped[Optional[str]] = mapped_column(String(64))
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64))


@event.listens_for(AuditLog, "before_update")
def _audit_no_update(mapper, connection, target):  # pragma: no cover - exercised in tests
    raise PermissionError("Audit records are append-only")


@event.listens_for(AuditLog, "before_delete")
def _audit_no_delete(mapper, connection, target):  # pragma: no cover
    raise PermissionError("Audit records are append-only")


# =====================================================================
# Interoperability
# =====================================================================
class IntegrationConfig(Base):
    __tablename__ = "integration_configs"
    __table_args__ = (UniqueConstraint("tenant_id", "system"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    system: Mapped[str] = mapped_column(String(30))  # ABDM | HMIS | LIS | REGISTRATION | MONITORING
    mode: Mapped[str] = mapped_column(String(20), default="mock")
    lifecycle_stage: Mapped[str] = mapped_column(String(40), default="mock_mode")
    milestones: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class ExchangeLog(Base):
    __tablename__ = "exchange_log"
    __table_args__ = (UniqueConstraint("tenant_id", "idempotency_key"),)
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    system: Mapped[str] = mapped_column(String(30))
    direction: Mapped[str] = mapped_column(String(10))  # inbound|outbound
    operation: Mapped[str] = mapped_column(String(60))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    patient_id: Mapped[Optional[str]] = mapped_column(String(32))
    status: Mapped[str] = mapped_column(String(20))  # success|failed|duplicate|rejected
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    payload_digest: Mapped[Optional[str]] = mapped_column(String(64))
    error: Mapped[Optional[str]] = mapped_column(Text)
    actor_id: Mapped[Optional[str]] = mapped_column(String(32))
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)


class AbdmCareContext(Base):
    __tablename__ = "abdm_care_contexts"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    encounter_id: Mapped[str] = mapped_column(ForeignKey("encounters.id"))
    reference: Mapped[str] = mapped_column(String(80))
    display: Mapped[str] = mapped_column(String(200))
    hi_types: Mapped[list[Any]] = mapped_column(JSON, default=list)
    linked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    mode: Mapped[str] = mapped_column(String(20), default="mock")


class AbdmConsentRequest(Base):
    """Mock HIE-CM consent request / artefact. In mock mode the consent manager is
    simulated inside RECOVER AI; in sandbox/production this state comes from the
    ABDM gateway callbacks and is never created locally."""
    __tablename__ = "abdm_consent_requests"
    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=uid)
    tenant_id: Mapped[str] = mapped_column(ForeignKey("tenants.id"), index=True)
    patient_id: Mapped[str] = mapped_column(ForeignKey("patients.id"), index=True)
    requester_name: Mapped[str] = mapped_column(String(160))
    requester_type: Mapped[str] = mapped_column(String(10), default="HIU")
    purpose_code: Mapped[str] = mapped_column(String(20))  # CAREMGT | BTG | PUBHLTH | ...
    hi_types: Mapped[list[Any]] = mapped_column(JSON, default=list)
    date_from: Mapped[datetime] = mapped_column(DateTime)
    date_to: Mapped[datetime] = mapped_column(DateTime)
    expires_at: Mapped[datetime] = mapped_column(DateTime)
    status: Mapped[str] = mapped_column(String(20), default="REQUESTED")
    artefact_id: Mapped[Optional[str]] = mapped_column(String(40))
    requested_by: Mapped[Optional[str]] = mapped_column(String(32))
    requested_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime)
    decided_by: Mapped[Optional[str]] = mapped_column(String(32))
    mode: Mapped[str] = mapped_column(String(20), default="mock")
