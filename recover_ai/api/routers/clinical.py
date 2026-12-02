"""Clinical workspace API for nurses, residents and consultants."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import get_settings
from ...core.db import get_db
from ...core.rbac import has_permission
from ...models import (Appointment, BreakGlassAccess, CareTeamMember, ClinicalNote, ClinicalOutcome, DischargeRecord,
                       Encounter, Handover, Investigation, MilestoneRecord, Observation, PassportEvent, Task, User,
                       Ward, utcnow)
from ...services import audit
from ...services.access import accessible_encounters, get_patient_for
from ...services.clinical import (SETTING_LABEL, close_review_tasks, encounter_card, obs_public,
                                  passport, pathway_definition, record_observation, run_engine, sync_tasks)
from ...services.summaries import draft_sbar, synthesis
from ..deps import client_ip, current_user, require, require_any

router = APIRouter(prefix="/api", tags=["clinical"])


def _enc(db: Session, user: User, eid: str, request: Request, action="patient.access") -> Encounter:
    enc = db.get(Encounter, eid)
    if enc is None or enc.tenant_id != user.tenant_id:
        raise HTTPException(404, "Encounter not found")
    get_patient_for(db, user, enc.patient_id, ip=client_ip(request), audit_action=action)
    return enc


def _user_name(db: Session, uid: Optional[str]) -> Optional[str]:
    if not uid or uid == "engine":
        return "Recover engine" if uid == "engine" else None
    u = db.get(User, uid)
    return u.display_name if u else None


def task_out(db: Session, t: Task) -> dict[str, Any]:
    enc = db.get(Encounter, t.encounter_id) if t.encounter_id else None
    return {
        "id": t.id, "title": t.title, "detail": t.detail, "category": t.category, "target_role": t.target_role,
        "assigned_to": t.assigned_to, "assigned_name": _user_name(db, t.assigned_to), "priority": t.priority,
        "status": t.status, "due_at": t.due_at.isoformat() if t.due_at else None,
        "created_at": t.created_at.isoformat(), "created_by": _user_name(db, t.created_by) or t.created_by,
        "encounter_id": t.encounter_id, "patient_id": t.patient_id,
        "patient_mrn": enc.patient.mrn if enc else None, "patient_label": enc.patient.display_label if enc else None,
        "care_setting": enc.care_setting if enc else None, "completion_note": t.completion_note,
        "completed_at": t.completed_at.isoformat() if t.completed_at else None,
    }


# ------------------------------------------------------------------ worklist & tasks
@router.get("/worklist")
def worklist(request: Request, user: User = Depends(require("patient.read_clinical")), db: Session = Depends(get_db),
             include_closed: bool = False):
    encs = accessible_encounters(db, user)
    cards = []
    for enc in encs:
        if enc.status != "active" and not include_closed:
            continue
        res = run_engine(db, enc)
        sync_tasks(db, enc, res)
        open_tasks = db.execute(select(Task).where(Task.encounter_id == enc.id, Task.status.in_(["open", "acknowledged"]))).scalars().all()
        card = encounter_card(db, enc, res, len(open_tasks))
        card["my_role_tasks"] = sum(1 for t in open_tasks if t.target_role == user.role)
        card["urgent_tasks"] = sum(1 for t in open_tasks if t.priority == "urgent_review")
        card["unsigned_resident_reviews"] = db.execute(select(ClinicalNote.id).where(
            ClinicalNote.encounter_id == enc.id, ClinicalNote.note_type == "resident_review",
            ClinicalNote.status == "signed", ClinicalNote.countersigned_by.is_(None))).first() is not None
        card["relationship"] = "assigned" if user.id in {enc.primary_nurse_id, enc.resident_id, enc.consultant_id} else "ward/team"
        cards.append(card)
    db.commit()
    cards.sort(key=lambda c: (c["priority_tier"], -(c["overdue_minutes"] or 0), c["mrn"]))
    audit.record(db, "worklist.view", user=user, detail={"count": len(cards)}, ip=client_ip(request), commit=True)
    return {"items": cards, "ordering": "Ordered by flag category (not a risk score), then overdue time.",
            "generated_at": utcnow().isoformat()}


@router.get("/tasks")
def tasks(scope: Literal["mine", "role", "all"] = "role", status: Literal["open", "done", "all"] = "open",
          user: User = Depends(require("task.work")), db: Session = Depends(get_db)):
    enc_ids = [e.id for e in accessible_encounters(db, user)]
    q = select(Task).where(Task.tenant_id == user.tenant_id, Task.encounter_id.in_(enc_ids))
    if status == "open":
        q = q.where(Task.status.in_(["open", "acknowledged"]))
    elif status == "done":
        q = q.where(Task.status.in_(["done", "cancelled"]))
    if scope == "mine":
        q = q.where(Task.assigned_to == user.id)
    elif scope == "role":
        q = q.where(Task.target_role == user.role)
    rows = db.execute(q.order_by(Task.priority.desc(), Task.due_at)).scalars().all()
    return [task_out(db, t) for t in rows]


class TaskUpdateIn(BaseModel):
    note: Optional[str] = Field(default=None, max_length=2000)


def _task_for(db, user, tid, request) -> Task:
    t = db.get(Task, tid)
    if t is None or t.tenant_id != user.tenant_id:
        raise HTTPException(404, "Task not found")
    if t.patient_id:
        get_patient_for(db, user, t.patient_id, ip=client_ip(request))
    return t


@router.post("/tasks/{tid}/acknowledge")
def ack_task(tid: str, request: Request, user: User = Depends(require("task.work")), db: Session = Depends(get_db)):
    t = _task_for(db, user, tid, request)
    t.status, t.acknowledged_at, t.acknowledged_by = "acknowledged", utcnow(), user.id
    audit.record(db, "task.acknowledge", user=user, resource_type="task", resource_id=t.id, patient_id=t.patient_id)
    db.commit()
    return task_out(db, t)


@router.post("/tasks/{tid}/complete")
def complete_task(tid: str, body: TaskUpdateIn, request: Request, user: User = Depends(require("task.work")),
                  db: Session = Depends(get_db)):
    t = _task_for(db, user, tid, request)
    if t.category in {"clinical_review", "post_discharge_review", "consultant_review"} and t.target_role != user.role:
        raise HTTPException(403, "This review task must be completed by the targeted role")
    if t.category in {"clinical_review", "post_discharge_review", "consultant_review"} and not (body.note or "").strip():
        raise HTTPException(400, "Document the review outcome to complete a review task")
    t.status, t.completed_at, t.completed_by, t.completion_note = "done", utcnow(), user.id, body.note
    audit.record(db, "task.complete", user=user, resource_type="task", resource_id=t.id, patient_id=t.patient_id)
    db.commit()
    return task_out(db, t)


# ------------------------------------------------------------------ full record
def build_record(db: Session, enc: Encounter, user: User) -> dict[str, Any]:
    res = run_engine(db, enc)
    sync_tasks(db, enc, res)
    db.commit()
    p = enc.patient
    all_obs = db.execute(select(Observation).where(Observation.encounter_id == enc.id).order_by(Observation.recorded_at)).scalars().all()
    notes = db.execute(select(ClinicalNote).where(ClinicalNote.encounter_id == enc.id).order_by(ClinicalNote.created_at.desc())).scalars().all()
    visible_notes = [n for n in notes if n.status == "signed" or n.author_id == user.id]
    handovers = db.execute(select(Handover).where(Handover.encounter_id == enc.id).order_by(Handover.created_at.desc())).scalars().all()
    tasks_ = db.execute(select(Task).where(Task.encounter_id == enc.id).order_by(Task.created_at.desc())).scalars().all()
    inv = db.execute(select(Investigation).where(Investigation.encounter_id == enc.id)).scalars().all()
    dis = db.execute(select(DischargeRecord).where(DischargeRecord.encounter_id == enc.id)).scalars().first()
    pp = db.execute(select(PassportEvent).where(PassportEvent.patient_id == p.id).order_by(PassportEvent.occurred_at)).scalars().all()
    team = db.execute(select(CareTeamMember).where(CareTeamMember.encounter_id == enc.id)).scalars().all()
    outcomes = db.execute(select(ClinicalOutcome).where(ClinicalOutcome.encounter_id == enc.id)).scalars().all()
    appts = db.execute(select(Appointment).where(Appointment.encounter_id == enc.id).order_by(Appointment.scheduled_at)).scalars().all()
    ward = db.get(Ward, enc.ward_id) if enc.ward_id else None
    pathway = pathway_definition(db, enc.tenant_id, enc.pathway_code)
    return {
        "patient": {"id": p.id, "mrn": p.mrn, "label": p.display_label, "age": p.age_years, "sex": p.sex,
                    "paediatric": p.is_paediatric, "abha_linked": bool(p.abha_address), "data_origin": p.data_origin,
                    "scenario": p.scenario, "preferred_language": p.preferred_language},
        "encounter": {
            "id": enc.id, "procedure": enc.procedure, "specialty": enc.specialty, "pathway_code": enc.pathway_code,
            "anaesthesia_type": enc.anaesthesia_type, "asa_class": enc.asa_class, "preop_context": enc.preop_context,
            "intraop_summary": enc.intraop_summary, "surgery_at": enc.surgery_at.isoformat(), "care_setting": enc.care_setting,
            "setting_label": SETTING_LABEL.get(enc.care_setting), "setting_since": enc.setting_since.isoformat() if enc.setting_since else None,
            "status": enc.status, "ward": ward.name if ward else None, "ward_id": enc.ward_id,
            "consultant": _user_name(db, enc.consultant_id), "resident": _user_name(db, enc.resident_id),
            "primary_nurse": _user_name(db, enc.primary_nurse_id), "obs_interval_override_min": enc.obs_interval_override_min,
            "care_plan_notes": enc.care_plan_notes, "care_plan_approved_by": _user_name(db, enc.care_plan_approved_by),
            "care_plan_approved_at": enc.care_plan_approved_at.isoformat() if enc.care_plan_approved_at else None,
            "discharged_at": enc.discharged_at.isoformat() if enc.discharged_at else None,
        },
        "pathway": {"code": pathway["code"], "name": pathway["name"], "version": pathway.get("version"),
                    "governance_status": pathway.get("governance_status"), "demo_only": pathway.get("demo_only"),
                    "observation_interval_min": pathway.get("observation_interval_min"),
                    "discharge_checklist": pathway.get("discharge_checklist"), "pain_tools": pathway.get("pain_tools", ["NRS"]),
                    "escalation_route": pathway.get("escalation_route"), "required_observations": pathway.get("required_observations")},
        "engine": res.to_dict(),
        "observations": [dict(obs_public(o), recorded_by_name=_user_name(db, o.recorded_by)) for o in all_obs],
        "notes": [{"id": n.id, "type": n.note_type, "author": _user_name(db, n.author_id), "author_role": n.author_role,
                   "author_id": n.author_id, "assessment": n.assessment, "plan": n.plan, "status": n.status,
                   "concerns_reviewed": n.concerns_reviewed, "signed_at": n.signed_at.isoformat() if n.signed_at else None,
                   "countersigned_by": _user_name(db, n.countersigned_by),
                   "created_at": n.created_at.isoformat()} for n in visible_notes],
        "handovers": [{"id": h.id, "type": h.handover_type, "situation": h.situation, "background": h.background,
                       "assessment": h.assessment, "recommendation": h.recommendation, "status": h.status,
                       "author": _user_name(db, h.author_id), "signed_at": h.signed_at.isoformat() if h.signed_at else None,
                       "received_by": _user_name(db, h.received_by), "created_at": h.created_at.isoformat()} for h in handovers],
        "tasks": [task_out(db, t) for t in tasks_],
        "investigations": [{"id": i.id, "name": i.name, "status": i.status, "requested_at": i.requested_at.isoformat(),
                            "requested_by": _user_name(db, i.requested_by), "result_summary": i.result_summary,
                            "reviewed_by": _user_name(db, i.reviewed_by)} for i in inv],
        "discharge": ({"status": dis.status, "checklist": dis.checklist, "prepared_by": _user_name(db, dis.prepared_by),
                       "approved_by": _user_name(db, dis.approved_by), "approved_at": dis.approved_at.isoformat() if dis.approved_at else None,
                       "instructions_en": dis.instructions_en, "instructions_hi": dis.instructions_hi,
                       "approval_note": dis.approval_note, "open_concerns_acknowledged": dis.open_concerns_acknowledged} if dis else None),
        "passport": [{"id": e.id, "at": e.occurred_at.isoformat(), "phase": e.phase, "type": e.event_type, "title": e.title,
                      "detail": e.detail, "actor_role": e.actor_role, "actor": _user_name(db, e.actor_id)} for e in pp],
        "care_team": [{"user": _user_name(db, m.user_id), "team_role": m.team_role} for m in team],
        "outcomes": [{"type": o.outcome_type, "description": o.description, "occurred_at": o.occurred_at.isoformat(),
                      "recorded_by": _user_name(db, o.recorded_by)} for o in outcomes],
        "appointments": [{"id": a.id, "at": a.scheduled_at.isoformat(), "kind": a.kind, "location": a.location, "status": a.status} for a in appts],
        "permissions": {k: has_permission(user, k) for k in [
            "observation.create", "nursing.assessment", "note.nursing", "note.resident_review", "note.consultant_review",
            "note.countersign", "escalate.to_resident", "escalate.to_consultant", "handover.write", "encounter.transfer",
            "discharge.prepare", "discharge.approve", "careplan.edit", "investigation.manage", "outcome.record",
            "milestone.record", "fhir.export", "abdm.request"]},
    }


@router.get("/encounters/{eid}/record")
def record(eid: str, request: Request, user: User = Depends(require("patient.read_clinical")), db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request, action="patient.record_view")
    return build_record(db, enc, user)


@router.get("/patients/{pid}/current-encounter")
def current_enc(pid: str, request: Request, user: User = Depends(require("patient.read_clinical")), db: Session = Depends(get_db)):
    get_patient_for(db, user, pid, ip=client_ip(request))
    enc = db.execute(select(Encounter).where(Encounter.patient_id == pid).order_by(Encounter.surgery_at.desc())).scalars().first()
    if not enc:
        raise HTTPException(404, "No encounter")
    db.commit()
    return {"encounter_id": enc.id}


@router.get("/encounters/{eid}/summary")
def summary(eid: str, request: Request, user: User = Depends(require("summary.generate")), db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    out = synthesis(db, enc)
    audit.record(db, "summary.generated", user=user, resource_type="encounter", resource_id=enc.id,
                 patient_id=enc.patient_id, detail={"provider": out["provider"]}, commit=True)
    return out


# ------------------------------------------------------------------ observations
class ObservationIn(BaseModel):
    hr: Optional[float] = Field(None, ge=20, le=260)
    sbp: Optional[float] = Field(None, ge=30, le=280)
    dbp: Optional[float] = Field(None, ge=10, le=200)
    spo2: Optional[float] = Field(None, ge=40, le=100)
    rr: Optional[float] = Field(None, ge=2, le=80)
    temp: Optional[float] = Field(None, ge=30, le=43.5)
    o2_therapy: Optional[bool] = None
    pain_score: Optional[int] = Field(None, ge=0, le=10)
    pain_tool: Optional[Literal["NRS", "FLACC", "FACES"]] = None
    pain_interferes_mobility: Optional[bool] = None
    ponv: Optional[int] = Field(None, ge=0, le=3)
    mobility_level: Optional[int] = Field(None, ge=0, le=3)
    oral_intake: Optional[int] = Field(None, ge=0, le=3)
    sleep_quality: Optional[int] = Field(None, ge=0, le=3)
    wound_status: Optional[Literal["clean", "ooze", "discharge", "bleeding", "not_assessed"]] = None
    bleeding: Optional[bool] = None
    breathless: Optional[bool] = None
    confusion: Optional[bool] = None
    fever_reported: Optional[bool] = None
    wound_pain_increasing: Optional[bool] = None
    chest_pain: Optional[bool] = None
    calf_pain: Optional[bool] = None
    intake_ml: Optional[int] = Field(None, ge=0, le=10000)
    urine_output_ml: Optional[int] = Field(None, ge=0, le=10000)
    drain_output_ml: Optional[int] = Field(None, ge=0, le=10000)
    notes: Optional[str] = Field(None, max_length=2000)
    milestones_achieved: list[str] = Field(default_factory=list)


@router.post("/encounters/{eid}/observations")
def add_observation(eid: str, body: ObservationIn, request: Request, user: User = Depends(require("observation.create")),
                    db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    if enc.status != "active":
        raise HTTPException(409, "Encounter is closed")
    data = body.model_dump(exclude={"milestones_achieved"})
    if all(v is None for v in data.values()):
        raise HTTPException(400, "Record at least one value")
    o = record_observation(db, enc, data, source=user.role, user=user)
    for code in body.milestones_achieved:
        _set_milestone(db, enc, code, "achieved", user)
    res = run_engine(db, enc)
    created = sync_tasks(db, enc, res)
    audit.record(db, "observation.create", user=user, resource_type="observation", resource_id=o.id, patient_id=enc.patient_id,
                 ip=client_ip(request))
    db.commit()
    prompts = [f.to_dict() for f in res.flags if f.kind == "review_prompt"]
    return {"observation": obs_public(o), "review_prompts": prompts, "tasks_created": [task_out(db, t) for t in created],
            "next_due_at": res.next_due_at}


class AmendIn(ObservationIn):
    reason: str = Field(min_length=5, max_length=500)


@router.post("/observations/{oid}/amend")
def amend_observation(oid: str, body: AmendIn, request: Request, user: User = Depends(require("observation.amend")),
                      db: Session = Depends(get_db)):
    old = db.get(Observation, oid)
    if old is None or old.tenant_id != user.tenant_id:
        raise HTTPException(404, "Observation not found")
    enc = _enc(db, user, old.encounter_id, request)
    if old.status != "final":
        raise HTTPException(409, "Only the current version of an observation can be amended")
    if old.source in {"patient", "caregiver"}:
        raise HTTPException(403, "Patient- or caregiver-reported entries cannot be altered by staff; add a new assessment instead")
    data = {k: getattr(old, k) for k in ObservationIn.model_fields if k != "milestones_achieved"}
    data.update({k: v for k, v in body.model_dump(exclude={"reason", "milestones_achieved"}).items() if v is not None})
    new = record_observation(db, enc, data, source=old.source, user=user, recorded_at=old.recorded_at)
    new.amends_id, new.amendment_reason = old.id, body.reason
    old.status = "amended"
    audit.record(db, "observation.amend", user=user, resource_type="observation", resource_id=new.id,
                 patient_id=enc.patient_id, detail={"amends": old.id, "reason": body.reason}, ip=client_ip(request))
    db.commit()
    return {"observation": obs_public(new), "superseded": old.id}


# ------------------------------------------------------------------ notes, escalation
class NoteIn(BaseModel):
    assessment: str = Field(min_length=3, max_length=8000)
    plan: Optional[str] = Field(None, max_length=8000)
    concerns_reviewed: list[str] = Field(default_factory=list)
    sign: bool = False
    ai_synthesis_viewed: bool = False


NOTE_PERM = {"nurse": ("nursing", "note.nursing"), "resident": ("resident_review", "note.resident_review"),
             "consultant": ("consultant_review", "note.consultant_review")}


@router.post("/encounters/{eid}/notes")
def add_note(eid: str, body: NoteIn, request: Request, user: User = Depends(require_any("note.nursing", "note.resident_review", "note.consultant_review")),
             db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    note_type, perm = NOTE_PERM[user.role]
    n = ClinicalNote(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id, author_id=user.id,
                     author_role=user.role, note_type=note_type, assessment=body.assessment, plan=body.plan,
                     concerns_reviewed=body.concerns_reviewed, ai_synthesis_viewed=body.ai_synthesis_viewed)
    db.add(n)
    db.flush()
    audit.record(db, "note.create", user=user, resource_type="note", resource_id=n.id, patient_id=enc.patient_id)
    closed = 0
    if body.sign:
        closed = _sign(db, enc, n, user)
    db.commit()
    return {"id": n.id, "status": n.status, "tasks_closed": closed}


def _sign(db: Session, enc: Encounter, n: ClinicalNote, user: User) -> int:
    n.status, n.signed_at = "signed", utcnow()
    closed = close_review_tasks(db, enc, user, n.id) if user.role in {"resident", "consultant"} else 0
    label = {"nursing": "Nursing note signed", "resident_review": "Resident clinical review signed",
             "consultant_review": "Consultant review signed"}[n.note_type]
    passport(db, enc, "clinical_review", label, n.assessment[:240], user=user, patient_visible=False)
    if n.note_type == "resident_review" and enc.consultant_id:
        db.add(Task(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id,
                    title="Resident review awaiting consultant oversight / countersignature",
                    detail=n.assessment[:500], category="consultant_review", target_role="consultant",
                    assigned_to=enc.consultant_id, priority="routine", created_by=user.id, source_key=f"countersign:{n.id}"))
    audit.record(db, "note.sign", user=user, resource_type="note", resource_id=n.id, patient_id=enc.patient_id,
                 detail={"tasks_closed": closed})
    return closed


@router.post("/notes/{nid}/sign")
def sign_note(nid: str, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    n = db.get(ClinicalNote, nid)
    if n is None or n.tenant_id != user.tenant_id or n.author_id != user.id:
        raise HTTPException(404, "Draft not found")
    if n.status == "signed":
        raise HTTPException(409, "Already signed")
    enc = _enc(db, user, n.encounter_id, request)
    closed = _sign(db, enc, n, user)
    db.commit()
    return {"id": n.id, "status": n.status, "tasks_closed": closed}


@router.post("/notes/{nid}/countersign")
def countersign(nid: str, request: Request, user: User = Depends(require("note.countersign")), db: Session = Depends(get_db)):
    n = db.get(ClinicalNote, nid)
    if n is None or n.tenant_id != user.tenant_id or n.note_type != "resident_review" or n.status != "signed":
        raise HTTPException(404, "Signed resident review not found")
    enc = _enc(db, user, n.encounter_id, request)
    n.countersigned_by, n.countersigned_at = user.id, utcnow()
    for t in db.execute(select(Task).where(Task.source_key == f"countersign:{n.id}", Task.status != "done")).scalars():
        t.status, t.completed_at, t.completed_by, t.completion_note = "done", utcnow(), user.id, "Countersigned"
    passport(db, enc, "clinical_review", "Consultant countersigned resident review", user=user, patient_visible=False)
    audit.record(db, "note.countersign", user=user, resource_type="note", resource_id=n.id, patient_id=enc.patient_id)
    db.commit()
    return {"ok": True}


class EscalateIn(BaseModel):
    to_role: Literal["resident", "consultant"]
    reason: str = Field(min_length=5, max_length=2000)
    urgent: bool = True


@router.post("/encounters/{eid}/escalate")
def escalate(eid: str, body: EscalateIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    perm = "escalate.to_resident" if body.to_role == "resident" else "escalate.to_consultant"
    if not has_permission(user, perm):
        audit.record(db, "permission.denied", user=user, outcome="denied", detail={"required": [perm]}, commit=True)
        raise HTTPException(403, f"Your role ({user.role}) cannot escalate to {body.to_role}")
    enc = _enc(db, user, eid, request)
    t = Task(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id,
             title=f"Escalation from {user.role}: clinical review requested", detail=body.reason, category="escalation",
             target_role=body.to_role, assigned_to=enc.resident_id if body.to_role == "resident" else enc.consultant_id,
             priority="urgent_review" if body.urgent else "routine", created_by=user.id,
             due_at=utcnow() + timedelta(minutes=30 if body.urgent else 240))
    db.add(t)
    db.add(ClinicalNote(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id, author_id=user.id,
                        author_role=user.role, note_type="escalation", assessment=f"Escalated to {body.to_role}: {body.reason}",
                        status="signed", signed_at=utcnow()))
    passport(db, enc, "escalation", f"Concern escalated to {body.to_role}", body.reason[:240], user=user, patient_visible=False)
    audit.record(db, "escalation.create", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"to": body.to_role})
    db.commit()
    return task_out(db, t)


# ------------------------------------------------------------------ handover & transfer
class HandoverIn(BaseModel):
    handover_type: Literal["PACU_TO_WARD", "SHIFT", "CLINICIAN"]
    situation: str = Field(min_length=3)
    background: str = Field(min_length=3)
    assessment: str = Field(min_length=3)
    recommendation: str = Field(min_length=3)
    sign: bool = False


@router.post("/encounters/{eid}/handovers/draft")
def handover_draft(eid: str, request: Request, handover_type: str = Query("SHIFT"),
                   user: User = Depends(require("handover.write")), db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    d = draft_sbar(db, enc, handover_type, user)
    audit.record(db, "handover.draft_generated", user=user, resource_type="encounter", resource_id=enc.id,
                 patient_id=enc.patient_id, commit=True)
    return d


@router.post("/encounters/{eid}/handovers")
def create_handover(eid: str, body: HandoverIn, request: Request, user: User = Depends(require("handover.write")),
                    db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    facts = draft_sbar(db, enc, body.handover_type, user)["source_facts"]
    h = Handover(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id, handover_type=body.handover_type,
                 situation=body.situation, background=body.background, assessment=body.assessment,
                 recommendation=body.recommendation, source_facts=facts, author_id=user.id)
    db.add(h)
    db.flush()
    if body.sign:
        h.status, h.signed_at = "signed", utcnow()
        passport(db, enc, "handover", f"Structured handover signed ({body.handover_type.replace('_', ' ').lower()})",
                 user=user, patient_visible=body.handover_type == "PACU_TO_WARD")
    audit.record(db, "handover.create", user=user, resource_type="handover", resource_id=h.id, patient_id=enc.patient_id,
                 detail={"signed": body.sign})
    db.commit()
    return {"id": h.id, "status": h.status}


@router.post("/handovers/{hid}/receive")
def receive_handover(hid: str, request: Request, user: User = Depends(require("handover.write")), db: Session = Depends(get_db)):
    h = db.get(Handover, hid)
    if h is None or h.tenant_id != user.tenant_id or h.status != "signed":
        raise HTTPException(404, "Signed handover not found")
    _enc(db, user, h.encounter_id, request)
    if h.author_id == user.id:
        raise HTTPException(400, "The receiving clinician must be different from the author")
    h.received_by, h.received_at = user.id, utcnow()
    audit.record(db, "handover.receive", user=user, resource_type="handover", resource_id=h.id, patient_id=h.patient_id)
    db.commit()
    return {"ok": True}


class TransferIn(BaseModel):
    to_setting: Literal["WARD"]
    ward_id: str
    handover_id: str


@router.post("/encounters/{eid}/transfer")
def transfer(eid: str, body: TransferIn, request: Request, user: User = Depends(require("encounter.transfer")),
             db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    if enc.care_setting != "PACU":
        raise HTTPException(409, "Only PACU → ward transfer is supported here")
    h = db.get(Handover, body.handover_id)
    if h is None or h.encounter_id != enc.id or h.status != "signed" or h.handover_type != "PACU_TO_WARD":
        raise HTTPException(400, "A signed PACU-to-ward structured handover is required before transfer")
    ward = db.get(Ward, body.ward_id)
    if ward is None or ward.tenant_id != enc.tenant_id or ward.care_setting != "WARD":
        raise HTTPException(400, "Choose a valid ward in this hospital")
    prev = db.get(Ward, enc.ward_id) if enc.ward_id else None
    enc.care_setting, enc.ward_id, enc.setting_since = "WARD", ward.id, utcnow()
    passport(db, enc, "transfer", f"Transferred from {prev.name if prev else 'PACU'} to {ward.name}",
             "Structured PACU-to-ward handover signed before transfer.", user=user)
    audit.record(db, "encounter.transfer", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"to_ward": ward.name, "handover": h.id})
    db.commit()
    return {"ok": True, "care_setting": enc.care_setting, "ward": ward.name}


@router.get("/wards")
def wards(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id": w.id, "name": w.name, "care_setting": w.care_setting, "department_id": w.department_id, "beds": w.beds}
            for w in db.execute(select(Ward).where(Ward.tenant_id == user.tenant_id).order_by(Ward.name)).scalars()]


# ------------------------------------------------------------------ milestones, investigations, outcomes
def _set_milestone(db, enc, code, status, user):
    m = db.execute(select(MilestoneRecord).where(MilestoneRecord.encounter_id == enc.id,
                                                 MilestoneRecord.milestone_code == code)).scalars().first()
    if m is None:
        m = MilestoneRecord(tenant_id=enc.tenant_id, encounter_id=enc.id, milestone_code=code, status=status, recorded_by=user.id)
        db.add(m)
    else:
        m.status, m.recorded_by, m.recorded_at = status, user.id, utcnow()
    pw = pathway_definition(db, enc.tenant_id, enc.pathway_code)
    label = next((x["label"] for x in pw.get("milestones", []) if x["code"] == code), code)
    if status == "achieved":
        passport(db, enc, "milestone", f"Milestone achieved: {label}", user=user)


class MilestoneIn(BaseModel):
    code: str
    status: Literal["achieved", "not_applicable"]


@router.post("/encounters/{eid}/milestones")
def milestone(eid: str, body: MilestoneIn, request: Request, user: User = Depends(require("milestone.record")),
              db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    pw = pathway_definition(db, enc.tenant_id, enc.pathway_code)
    if body.code not in {m["code"] for m in pw.get("milestones", [])}:
        raise HTTPException(400, "Unknown milestone for this pathway")
    _set_milestone(db, enc, body.code, body.status, user)
    audit.record(db, "milestone.record", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail=body.model_dump())
    db.commit()
    return {"ok": True}


class InvestigationIn(BaseModel):
    name: str = Field(min_length=2, max_length=160)


class InvestigationUpdate(BaseModel):
    status: Literal["resulted", "reviewed"]
    result_summary: Optional[str] = Field(None, max_length=2000)


@router.post("/encounters/{eid}/investigations")
def add_inv(eid: str, body: InvestigationIn, request: Request, user: User = Depends(require("investigation.manage")),
            db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    i = Investigation(tenant_id=enc.tenant_id, encounter_id=enc.id, name=body.name, requested_by=user.id)
    db.add(i)
    audit.record(db, "investigation.track", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"name": body.name})
    db.commit()
    return {"id": i.id}


@router.patch("/investigations/{iid}")
def upd_inv(iid: str, body: InvestigationUpdate, request: Request, user: User = Depends(require("investigation.manage")),
            db: Session = Depends(get_db)):
    i = db.get(Investigation, iid)
    if i is None or i.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    enc = _enc(db, user, i.encounter_id, request)
    i.status = body.status
    if body.result_summary:
        i.result_summary, i.resulted_at = body.result_summary, utcnow()
    if body.status == "reviewed":
        i.reviewed_by, i.reviewed_at = user.id, utcnow()
    audit.record(db, "investigation.update", user=user, resource_type="investigation", resource_id=i.id, patient_id=enc.patient_id)
    db.commit()
    return {"ok": True}


class OutcomeIn(BaseModel):
    outcome_type: Literal["complication", "unplanned_icu", "readmission", "reoperation"]
    description: str = Field(min_length=3, max_length=2000)
    occurred_at: Optional[datetime] = None


@router.post("/encounters/{eid}/outcomes")
def add_outcome(eid: str, body: OutcomeIn, request: Request, user: User = Depends(require("outcome.record")),
                db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    o = ClinicalOutcome(tenant_id=enc.tenant_id, encounter_id=enc.id, outcome_type=body.outcome_type,
                        description=body.description, occurred_at=body.occurred_at or utcnow(), recorded_by=user.id)
    db.add(o)
    passport(db, enc, "outcome", f"Outcome recorded: {body.outcome_type.replace('_', ' ')}", user=user, patient_visible=False)
    audit.record(db, "outcome.record", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"type": body.outcome_type})
    db.commit()
    return {"id": o.id}


# ------------------------------------------------------------------ care plan (consultant only)
class CarePlanIn(BaseModel):
    obs_interval_override_min: Optional[int] = Field(None, ge=5, le=1440)
    care_plan_notes: Optional[str] = Field(None, max_length=4000)


@router.put("/encounters/{eid}/careplan")
def careplan(eid: str, body: CarePlanIn, request: Request, user: User = Depends(require("careplan.edit")),
             db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    before = {"interval": enc.obs_interval_override_min, "notes": enc.care_plan_notes}
    enc.obs_interval_override_min, enc.care_plan_notes = body.obs_interval_override_min, body.care_plan_notes
    enc.care_plan_approved_by, enc.care_plan_approved_at = user.id, utcnow()
    passport(db, enc, "care_plan", "Care plan updated by consultant", body.care_plan_notes or "", user=user, patient_visible=False)
    audit.record(db, "careplan.update", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"before": before, "after": body.model_dump()})
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ discharge
class DischargePrepIn(BaseModel):
    checklist: dict[str, bool]
    instructions_en: Optional[str] = Field(None, max_length=6000)
    instructions_hi: Optional[str] = Field(None, max_length=6000)
    ready_for_approval: bool = False


@router.put("/encounters/{eid}/discharge")
def prepare_discharge(eid: str, body: DischargePrepIn, request: Request, user: User = Depends(require("discharge.prepare")),
                      db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    if enc.care_setting not in {"WARD", "PACU"} or enc.status != "active":
        raise HTTPException(409, "Discharge preparation applies to inpatients only")
    d = db.execute(select(DischargeRecord).where(DischargeRecord.encounter_id == enc.id)).scalars().first()
    if d is None:
        d = DischargeRecord(tenant_id=enc.tenant_id, encounter_id=enc.id)
        db.add(d)
    if d.status == "approved":
        raise HTTPException(409, "Discharge already approved")
    d.checklist, d.prepared_by, d.prepared_at = body.checklist, user.id, utcnow()
    d.instructions_en, d.instructions_hi = body.instructions_en, body.instructions_hi
    d.status = "ready_for_approval" if body.ready_for_approval else "in_preparation"
    if body.ready_for_approval and enc.consultant_id:
        db.add(Task(tenant_id=enc.tenant_id, encounter_id=enc.id, patient_id=enc.patient_id,
                    title="Discharge prepared — awaiting consultant decision", category="discharge", target_role="consultant",
                    assigned_to=enc.consultant_id, priority="routine", created_by=user.id,
                    source_key=f"discharge:{enc.id}:{utcnow().isoformat()}"))
    audit.record(db, "discharge.prepare", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"ready": body.ready_for_approval})
    db.commit()
    return {"status": d.status}


class DischargeApproveIn(BaseModel):
    approval_note: str = Field(min_length=5, max_length=4000)
    acknowledge_open_concerns: Optional[str] = Field(None, max_length=2000)


@router.post("/encounters/{eid}/discharge/approve")
def approve_discharge(eid: str, body: DischargeApproveIn, request: Request, user: User = Depends(require("discharge.approve")),
                      db: Session = Depends(get_db)):
    enc = _enc(db, user, eid, request)
    d = db.execute(select(DischargeRecord).where(DischargeRecord.encounter_id == enc.id)).scalars().first()
    if d is None or d.status != "ready_for_approval":
        raise HTTPException(409, "Discharge must be prepared and marked ready before approval")
    pw = pathway_definition(db, enc.tenant_id, enc.pathway_code)
    incomplete = [c["label"] for c in pw.get("discharge_checklist", []) if not d.checklist.get(c["code"])]
    if incomplete:
        raise HTTPException(400, {"message": "Discharge checklist incomplete", "incomplete": incomplete})
    res = run_engine(db, enc)
    open_prompts = [f.title for f in res.flags if f.kind == "review_prompt"]
    open_urgent = db.execute(select(Task.id).where(Task.encounter_id == enc.id, Task.priority == "urgent_review",
                                                   Task.status.in_(["open", "acknowledged"]))).all()
    if (open_prompts or open_urgent) and not (body.acknowledge_open_concerns or "").strip():
        raise HTTPException(400, {"message": "Open review prompts or urgent tasks exist. Document how they were considered.",
                                  "open_prompts": open_prompts, "open_urgent_tasks": len(open_urgent)})
    now = utcnow()
    d.status, d.approved_by, d.approved_at, d.approval_note = "approved", user.id, now, body.approval_note
    d.open_concerns_acknowledged = body.acknowledge_open_concerns
    enc.care_setting, enc.setting_since, enc.discharged_at = "HOME", now, now
    for fu in pw.get("follow_up", []):
        db.add(Appointment(tenant_id=enc.tenant_id, patient_id=enc.patient_id, encounter_id=enc.id,
                           scheduled_at=(now + timedelta(days=fu["day"])).replace(hour=4, minute=30, second=0, microsecond=0),
                           kind=fu["kind"], location="Surgical outpatient department"))
    for t in db.execute(select(Task).where(Task.encounter_id == enc.id, Task.category.in_(["discharge", "observation_due", "data_gap"]),
                                           Task.status.in_(["open", "acknowledged"]))).scalars():
        t.status, t.completed_at, t.completed_by, t.completion_note = "done", now, user.id, "Closed at discharge"
    passport(db, enc, "discharge", "Discharged home after clinician-approved discharge",
             f"Approved by {user.display_name}. Home recovery check-ins begin.", user=user)
    audit.record(db, "discharge.approve", user=user, resource_type="encounter", resource_id=enc.id, patient_id=enc.patient_id,
                 detail={"acknowledged_concerns": bool(body.acknowledge_open_concerns)})
    db.commit()
    return {"ok": True, "care_setting": enc.care_setting}


# ------------------------------------------------------------------ break-glass
class BreakGlassIn(BaseModel):
    justification: str = Field(min_length=20, max_length=2000)


@router.post("/patients/{pid}/break-glass")
def break_glass(pid: str, body: BreakGlassIn, request: Request, user: User = Depends(require("breakglass.request")),
                db: Session = Depends(get_db)):
    from ...models import Patient
    p = db.get(Patient, pid)
    if p is None or p.tenant_id != user.tenant_id:
        raise HTTPException(404, "Patient not found")
    g = BreakGlassAccess(tenant_id=user.tenant_id, user_id=user.id, patient_id=pid, justification=body.justification,
                         expires_at=utcnow() + timedelta(minutes=get_settings().break_glass_minutes))
    db.add(g)
    audit.record(db, "breakglass.grant", user=user, resource_type="patient", resource_id=pid, patient_id=pid,
                 detail={"justification": body.justification, "expires_at": g.expires_at.isoformat()}, ip=client_ip(request))
    db.commit()
    return {"id": g.id, "expires_at": g.expires_at.isoformat(),
            "notice": "Emergency access granted, logged and queued for privacy review."}


@router.get("/patients/search")
def search(mrn: str = Query(min_length=3), user: User = Depends(require("breakglass.request")), db: Session = Depends(get_db)):
    """Exact-match lookup by hospital ID for break-glass. Returns no clinical data."""
    from ...models import Patient
    p = db.execute(select(Patient).where(Patient.tenant_id == user.tenant_id, Patient.mrn == mrn.strip())).scalars().first()
    audit.record(db, "patient.lookup", user=user, detail={"mrn": mrn, "found": bool(p)}, commit=True)
    return {"found": bool(p), "patient_id": p.id if p else None}
