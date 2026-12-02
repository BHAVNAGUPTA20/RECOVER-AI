"""Bridge between the database and the pure Recover Intelligence Engine, plus
task generation, passport events and shared clinical write operations."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..content.pathways import PATHWAY_INDEX
from ..intelligence import EngineInput, EngineResult, RuleSetRef, evaluate
from ..models import (Encounter, MilestoneRecord, Observation, PassportEvent, Pathway, Patient, RuleSet, Task,
                      User, Ward, utcnow)

OBS_FIELDS = [
    "hr", "sbp", "dbp", "spo2", "rr", "temp", "o2_therapy", "pain_score", "pain_tool", "pain_interferes_mobility",
    "ponv", "mobility_level", "oral_intake", "sleep_quality", "wound_status", "bleeding", "breathless", "confusion",
    "fever_reported", "wound_pain_increasing", "chest_pain", "calf_pain", "intake_ml", "urine_output_ml",
    "drain_output_ml", "notes",
]

SETTING_LABEL = {"PACU": "PACU", "WARD": "Ward", "HOME": "Home recovery", "CLOSED": "Follow-up complete"}


def obs_to_dict(o: Observation) -> dict[str, Any]:
    d = {f: getattr(o, f) for f in OBS_FIELDS}
    d.update(id=o.id, recorded_at=o.recorded_at, source=o.source, care_setting=o.care_setting,
             recorded_by=o.recorded_by, status=o.status, entered_at=o.entered_at, amends_id=o.amends_id,
             amendment_reason=o.amendment_reason)
    return d


def obs_public(o: Observation) -> dict[str, Any]:
    d = obs_to_dict(o)
    for k in ("recorded_at", "entered_at"):
        d[k] = d[k].isoformat() if d[k] else None
    return d


# ------------------------------------------------------------------ governance content
def active_rulesets(db: Session, tenant_id: str) -> tuple[Optional[RuleSetRef], Optional[RuleSetRef]]:
    rows = db.execute(select(RuleSet).where(RuleSet.tenant_id == tenant_id, RuleSet.status == "active")).scalars().all()
    adult = next((r for r in rows if r.population == "adult"), None)
    paed = next((r for r in rows if r.population == "paediatric"), None)
    conv = lambda r: RuleSetRef(r.code, r.version, r.status, r.population, r.demo_only, r.rules) if r else None  # noqa: E731
    return conv(adult), conv(paed)


def pathway_definition(db: Session, tenant_id: str, code: str) -> dict:
    row = db.execute(select(Pathway).where(Pathway.tenant_id == tenant_id, Pathway.code == code,
                                           Pathway.status == "active")).scalars().first()
    if row:
        d = dict(row.definition)
        d.update(code=row.code, name=row.name, version=row.version, governance_status=row.status, demo_only=row.demo_only)
        return d
    d = dict(PATHWAY_INDEX.get(code) or PATHWAY_INDEX["GEN-ABD-MAJOR"])
    d.update(version=0, governance_status="template_not_adopted", demo_only=True)
    return d


# ------------------------------------------------------------------ engine
def final_observations(db: Session, encounter_id: str) -> list[Observation]:
    return list(db.execute(select(Observation).where(Observation.encounter_id == encounter_id,
                                                     Observation.status == "final")
                           .order_by(Observation.recorded_at)).scalars())


def run_engine(db: Session, enc: Encounter, now: Optional[datetime] = None) -> EngineResult:
    now = now or utcnow()
    adult, paed = active_rulesets(db, enc.tenant_id)
    records = {m.milestone_code: {"status": m.status, "recorded_at": m.recorded_at.isoformat()}
               for m in db.execute(select(MilestoneRecord).where(MilestoneRecord.encounter_id == enc.id)).scalars()}
    return evaluate(EngineInput(
        now=now, age_years=enc.patient.age_years, care_setting=enc.care_setting, setting_since=enc.setting_since,
        surgery_at=enc.surgery_at, pathway=pathway_definition(db, enc.tenant_id, enc.pathway_code),
        observations=[obs_to_dict(o) for o in final_observations(db, enc.id)], milestone_records=records,
        adult_ruleset=adult, paediatric_ruleset=paed, obs_interval_override_min=enc.obs_interval_override_min,
    ))


# ------------------------------------------------------------------ tasks
def _assignee(enc: Encounter, role: str) -> Optional[str]:
    return {"nurse": enc.primary_nurse_id, "resident": enc.resident_id, "consultant": enc.consultant_id}.get(role)


def _ensure_task(db: Session, enc: Encounter, key: str, **kw) -> Optional[Task]:
    if db.execute(select(Task.id).where(Task.tenant_id == enc.tenant_id, Task.source_key == key)).first():
        return None
    t = Task(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id, source_key=key,
             created_by="engine", assigned_to=_assignee(enc, kw["target_role"]), **kw)
    db.add(t)
    return t


def sync_tasks(db: Session, enc: Encounter, result: EngineResult) -> list[Task]:
    """Idempotently convert engine output into routed work items."""
    created: list[Task] = []
    if enc.status != "active":
        return created
    now = utcnow()
    review = [f for f in result.flags if f.module in {"single_observation", "trend", "symptom"} and f.kind == "review_prompt"]
    if review:
        anchor = max((f.latest or {}).get("at") or "" for f in review)
        t = _ensure_task(db, enc, f"review:{enc.id}:{anchor}", title=f"Clinical review: {len(review)} review prompt(s)",
                         detail="\n".join(f"• {f.title}" for f in review), category="clinical_review",
                         target_role="resident", priority="urgent_review" if any(f.urgent_routing for f in review) else "routine",
                         due_at=now + timedelta(minutes=30))
        if t:
            created.append(t)
    for f in result.flags:
        if f.module == "post_discharge":
            for role in ("resident", "consultant"):
                t = _ensure_task(db, enc, f"pd:{role}:{f.id}", title="Post-discharge report: clinical review required",
                                 detail=f"{f.title}\n{f.rationale}", category="post_discharge_review",
                                 target_role=role, priority="urgent_review", due_at=now + timedelta(minutes=60))
                if t:
                    created.append(t)
        elif f.rule_id == "DG-OVERDUE":
            t = _ensure_task(db, enc, f"overdue:{f.id}", title=f.title, detail=f.rationale, category="observation_due",
                             target_role="nurse", priority="routine", due_at=now)
            if t:
                created.append(t)
        elif f.rule_id == "DG-INCOMPLETE":
            t = _ensure_task(db, enc, f"incomplete:{f.id}", title=f.title, detail=f.rationale, category="data_gap",
                             target_role="nurse", priority="routine")
            if t:
                created.append(t)
    func = [f for f in result.flags if f.module in {"functional", "pathway"}]
    if func:
        t = _ensure_task(db, enc, f"functional:{enc.id}:POD{result.pod}:{len(func)}",
                         title="Functional recovery review", detail="\n".join(f"• {f.title}" for f in func),
                         category="functional_review", target_role="resident", priority="routine")
        if t:
            created.append(t)
    # auto-resolve overdue tasks once a new assessment exists
    if not any(f.rule_id == "DG-OVERDUE" for f in result.flags):
        for t in db.execute(select(Task).where(Task.encounter_id == enc.id, Task.category == "observation_due",
                                               Task.status.in_(["open", "acknowledged"]))).scalars():
            t.status, t.completed_at, t.completed_by = "done", now, "engine"
            t.completion_note = "Resolved automatically: an assessment has been recorded."
    db.flush()
    return created


def close_review_tasks(db: Session, enc: Encounter, user: User, note_id: str) -> int:
    roles = {"resident": ["resident"], "consultant": ["resident", "consultant"]}.get(user.role, [])
    n = 0
    for t in db.execute(select(Task).where(
            Task.encounter_id == enc.id, Task.target_role.in_(roles),
            Task.category.in_(["clinical_review", "post_discharge_review", "functional_review", "escalation", "consultant_review"]),
            Task.status.in_(["open", "acknowledged"]))).scalars():
        t.status, t.completed_at, t.completed_by = "done", utcnow(), user.id
        t.completion_note = f"Addressed by signed review note {note_id}"
        n += 1
    return n


# ------------------------------------------------------------------ passport
def passport(db: Session, enc: Encounter, event_type: str, title: str, detail: str = "", *, user: Optional[User] = None,
             patient_visible: bool = True, at: Optional[datetime] = None) -> PassportEvent:
    e = PassportEvent(tenant_id=enc.tenant_id, patient_id=enc.patient_id, encounter_id=enc.id,
                      occurred_at=at or utcnow(), phase=enc.care_setting, event_type=event_type, title=title,
                      detail=detail, actor_id=user.id if user else None, actor_role=user.role if user else "system",
                      patient_visible=patient_visible)
    db.add(e)
    return e


# ------------------------------------------------------------------ writes
def record_observation(db: Session, enc: Encounter, data: dict[str, Any], *, source: str, user: Optional[User],
                       recorded_at: Optional[datetime] = None) -> Observation:
    clean = {k: v for k, v in data.items() if k in OBS_FIELDS}
    o = Observation(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id,
                    recorded_at=recorded_at or utcnow(), recorded_by=user.id if user else None, source=source,
                    care_setting=enc.care_setting, **clean)
    db.add(o)
    db.flush()
    return o


def encounter_card(db: Session, enc: Encounter, result: EngineResult, open_tasks: int = 0) -> dict[str, Any]:
    p: Patient = enc.patient
    ward = db.get(Ward, enc.ward_id) if enc.ward_id else None
    obs = final_observations(db, enc.id)
    last = obs[-1] if obs else None
    rd = result.to_dict()
    return {
        "encounter_id": enc.id, "patient_id": p.id, "mrn": p.mrn, "label": p.display_label, "age": p.age_years,
        "sex": p.sex, "paediatric": p.is_paediatric, "procedure": enc.procedure, "specialty": enc.specialty,
        "pathway_code": enc.pathway_code, "care_setting": enc.care_setting, "setting_label": SETTING_LABEL.get(enc.care_setting),
        "ward": ward.name if ward else None, "pod": result.pod, "status": enc.status,
        "last_assessment_at": last.recorded_at.isoformat() if last else None,
        "last_assessment_source": last.source if last else None,
        "next_due_at": result.next_due_at, "overdue_minutes": result.overdue_minutes,
        "priority_tier": result.priority_tier, "priority_reason": result.priority_reason,
        "flag_titles": [f.title for f in result.flags if f.kind != "information"][:6],
        "counts": rd["counts"], "open_tasks": open_tasks, "scenario": p.scenario, "data_origin": p.data_origin,
        "consultant_id": enc.consultant_id, "resident_id": enc.resident_id, "primary_nurse_id": enc.primary_nurse_id,
        "latest": {k: getattr(last, k) for k in ("hr", "sbp", "spo2", "rr", "temp", "pain_score")} if last else {},
    }
