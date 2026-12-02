"""Operational (hospital administrator) and quality/outcome analytics.

Operational analytics return aggregate counts only (minimum necessary). Quality
metrics show numerator, denominator and missing counts for every figure and
label the data origin. Nothing here estimates savings or outcome improvement.
"""
from __future__ import annotations

import csv
import hashlib
import io
import statistics
from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..models import (Appointment, ClinicalOutcome, ConsentRecord, Department, DischargeRecord, Encounter,
                      Observation, Task, User, Ward, WardAssignment, utcnow)
from .clinical import pathway_definition, run_engine

REVIEW_CATS = ["clinical_review", "post_discharge_review", "escalation", "functional_review", "consultant_review"]


def _median(xs):
    return round(statistics.median(xs), 1) if xs else None


def _rate(num, den):
    return {"numerator": num, "denominator": den, "pct": round(100.0 * num / den, 1) if den else None}


def operational(db: Session, tenant_id: str, department_id: Optional[str] = None) -> dict[str, Any]:
    now = utcnow()
    q = select(Encounter).where(Encounter.tenant_id == tenant_id)
    if department_id:
        q = q.where(Encounter.department_id == department_id)
    encs = db.execute(q).scalars().all()
    active = [e for e in encs if e.status == "active"]
    census = {s: sum(1 for e in active if e.care_setting == s) for s in ("PACU", "WARD", "HOME")}
    discharged_30 = sum(1 for e in encs if e.discharged_at and e.discharged_at >= now - timedelta(days=30))
    enc_ids = [e.id for e in encs]
    tasks = db.execute(select(Task).where(Task.tenant_id == tenant_id, Task.encounter_id.in_(enc_ids))).scalars().all() if enc_ids else []
    open_t = [t for t in tasks if t.status in {"open", "acknowledged"}]
    overdue_now, behind, ms_ach, ms_due, by_ward = 0, 0, 0, 0, {}
    home_recent = 0
    for e in active:
        r = run_engine(db, e, now)
        if r.overdue_minutes:
            overdue_now += 1
        due = [m for m in r.milestones if m.status in {"achieved", "behind"} or (m.status == "due_today")]
        ms_due += len([m for m in r.milestones if m.status in {"achieved", "behind"}])
        ms_ach += len([m for m in r.milestones if m.status == "achieved"])
        behind += 1 if any(m.status == "behind" for m in due) else 0
        if e.care_setting == "HOME":
            last = db.execute(select(Observation.recorded_at).where(Observation.encounter_id == e.id, Observation.source.in_(["patient", "caregiver"]))
                              .order_by(Observation.recorded_at.desc())).scalars().first()
            if last and last >= now - timedelta(hours=24):
                home_recent += 1
        if e.care_setting in {"PACU", "WARD"} and e.ward_id:
            w = by_ward.setdefault(e.ward_id, {"patients": 0, "overdue": 0, "awaiting_review": 0})
            w["patients"] += 1
            w["overdue"] += 1 if r.overdue_minutes else 0
            w["awaiting_review"] += sum(1 for t in open_t if t.encounter_id == e.id and t.category in REVIEW_CATS)
    ward_rows = []
    for w in db.execute(select(Ward).where(Ward.tenant_id == tenant_id)).scalars():
        if department_id and w.department_id != department_id:
            continue
        nurses = db.execute(select(WardAssignment).join(User, User.id == WardAssignment.user_id)
                            .where(WardAssignment.ward_id == w.id, User.role == "nurse", User.is_active.is_(True))).scalars().all()
        stats = by_ward.get(w.id, {"patients": 0, "overdue": 0, "awaiting_review": 0})
        ward_rows.append({"ward": w.name, "setting": w.care_setting, "beds": w.beds, **stats, "nurses_assigned": len(nurses),
                          "patients_per_assigned_nurse": round(stats["patients"] / len(nurses), 1) if nurses else None})
    obs_done = [(t.completed_at - t.created_at).total_seconds() / 60 for t in tasks
                if t.category == "observation_due" and t.completed_at]
    review_done = [(t.completed_at - t.created_at).total_seconds() / 60 for t in tasks
                   if t.category in {"clinical_review", "post_discharge_review"} and t.completed_at and t.completed_by != "engine"]
    dis = db.execute(select(DischargeRecord).where(DischargeRecord.tenant_id == tenant_id, DischargeRecord.encounter_id.in_(enc_ids))).scalars().all() if enc_ids else []
    return {
        "generated_at": now.isoformat(), "scope": "department" if department_id else "hospital",
        "census": {**census, "total_active": len(active), "discharged_last_30_days": discharged_30},
        "assessments": {"pending_tasks": sum(1 for t in open_t if t.category == "observation_due"),
                        "patients_overdue_now": overdue_now,
                        "median_minutes_overdue_task_to_completion": _median(obs_done), "n_completed": len(obs_done)},
        "clinical_review": {"awaiting_review": sum(1 for t in open_t if t.category in REVIEW_CATS),
                            "urgent_awaiting": sum(1 for t in open_t if t.priority == "urgent_review"),
                            "median_minutes_prompt_to_review": _median(review_done), "n_reviewed": len(review_done)},
        "milestones": {**_rate(ms_ach, ms_due), "patients_with_any_behind": behind},
        "home_followup": {**_rate(home_recent, census["HOME"]), "label": "Home patients with a check-in in the last 24 h"},
        "discharge_workflow": {s: sum(1 for d in dis if d.status == s) for s in ("in_preparation", "ready_for_approval", "approved")},
        "wards": ward_rows,
        "notes": ["Aggregate counts only; no clinical notes or identifiers are included.",
                  "Timing metrics are computed from task timestamps in this system and depend on documentation practice."],
    }


# ------------------------------------------------------------------ quality
def _age_group(a: int) -> str:
    return "0–17" if a < 18 else ("18–64" if a < 65 else "65+")


def cohort(db: Session, tenant_id: str, f: dict[str, Any]) -> list[Encounter]:
    q = select(Encounter).where(Encounter.tenant_id == tenant_id)
    if f.get("specialty"):
        q = q.where(Encounter.specialty == f["specialty"])
    if f.get("pathway"):
        q = q.where(Encounter.pathway_code == f["pathway"])
    if f.get("care_setting"):
        q = q.where(Encounter.care_setting == f["care_setting"])
    if f.get("date_from"):
        q = q.where(Encounter.surgery_at >= f["date_from"])
    if f.get("date_to"):
        q = q.where(Encounter.surgery_at <= f["date_to"])
    rows = db.execute(q).scalars().all()
    if f.get("age_group"):
        rows = [e for e in rows if _age_group(e.patient.age_years) == f["age_group"]]
    if f.get("pod_max") is not None:
        now = utcnow()
        rows = [e for e in rows if (now.date() - e.surgery_at.date()).days <= int(f["pod_max"])]
    return rows


def episode_row(db: Session, e: Encounter) -> dict[str, Any]:
    obs = db.execute(select(Observation).where(Observation.encounter_id == e.id, Observation.status == "final")
                     .order_by(Observation.recorded_at)).scalars().all()
    outs = db.execute(select(ClinicalOutcome).where(ClinicalOutcome.encounter_id == e.id)).scalars().all()
    tasks = db.execute(select(Task).where(Task.encounter_id == e.id)).scalars().all()
    appts = db.execute(select(Appointment).where(Appointment.encounter_id == e.id)).scalars().all()
    pw = pathway_definition(db, e.tenant_id, e.pathway_code)
    res = run_engine(db, e)
    req = pw.get("required_observations", [])
    staff = [o for o in obs if o.source not in {"patient", "caregiver"}]
    complete = sum(1 for o in staff if all(getattr(o, p) is not None for p in req))
    pains = [o.pain_score for o in obs if o.pain_score is not None]
    end = e.discharged_at or utcnow()
    days = max((end - e.surgery_at).total_seconds() / 86400, 0.5)
    ms = [m for m in res.milestones if m.status != "not_applicable"]

    on_time = 0
    for m in ms:
        if m.status == "achieved" and m.achieved_at:
            at = datetime.fromisoformat(m.achieved_at)
            if (at.date() - e.surgery_at.date()).days <= m.expected_by_pod:
                on_time += 1
    due_ms = [m for m in ms if m.status in {"achieved", "behind"}]
    past_appts = [a for a in appts if a.scheduled_at <= utcnow()]
    gaps = []
    interval = (pw.get("observation_interval_min") or {}).get("WARD")
    ward_staff = [o for o in staff if o.care_setting == "WARD"]
    for a, b in zip(ward_staff, ward_staff[1:]):
        gaps.append((b.recorded_at - a.recorded_at).total_seconds() / 60)
    return {
        "encounter_id": e.id, "patient_id": e.patient_id, "data_origin": e.patient.data_origin, "age": e.patient.age_years,
        "age_group": _age_group(e.patient.age_years), "sex": e.patient.sex, "specialty": e.specialty, "pathway": e.pathway_code,
        "care_setting": e.care_setting, "surgery_at": e.surgery_at,
        "los_days": round((e.discharged_at - e.surgery_at).total_seconds() / 86400, 1) if e.discharged_at else None,
        "complication": any(o.outcome_type == "complication" for o in outs),
        "unplanned_icu": any(o.outcome_type == "unplanned_icu" for o in outs),
        "readmission": any(o.outcome_type == "readmission" for o in outs),
        "max_pain": max(pains) if pains else None, "any_pain_ge7": any(p >= 7 for p in pains) if pains else None,
        "milestones_due": len(due_ms), "milestones_achieved": sum(1 for m in due_ms if m.status == "achieved"),
        "milestones_on_time": on_time,
        "patient_checkins": sum(1 for o in obs if o.source in {"patient", "caregiver"}),
        "mean_sleep_quality": round(statistics.mean([o.sleep_quality for o in obs if o.sleep_quality is not None]), 2)
        if any(o.sleep_quality is not None for o in obs) else None,
        "followups_due": len(past_appts), "followups_completed": sum(1 for a in past_appts if a.status == "completed"),
        "staff_assessments": len(staff), "complete_assessments": complete,
        "ward_gaps_within_schedule": sum(1 for g in gaps if interval and g <= interval * 1.25), "ward_gaps": len(gaps),
        "review_prompt_tasks": sum(1 for t in tasks if t.created_by == "engine" and t.category in {"clinical_review", "post_discharge_review"}),
        "episode_days": round(days, 2), "observations": len(obs),
    }


def quality(db: Session, tenant_id: str, f: dict[str, Any]) -> dict[str, Any]:
    rows = [episode_row(db, e) for e in cohort(db, tenant_id, f)]
    n = len(rows)
    disc = [r for r in rows if r["los_days"] is not None]
    pain_rows = [r for r in rows if r["max_pain"] is not None]
    origin = {k: sum(1 for r in rows if r["data_origin"] == k) for k in {r["data_origin"] for r in rows}}
    sum_ = lambda k: sum(r[k] for r in rows)  # noqa: E731
    by_spec: dict[str, dict] = {}
    for r in rows:
        s = by_spec.setdefault(r["specialty"], {"episodes": 0, "complications": 0, "milestones_due": 0, "milestones_achieved": 0})
        s["episodes"] += 1
        s["complications"] += int(r["complication"])
        s["milestones_due"] += r["milestones_due"]
        s["milestones_achieved"] += r["milestones_achieved"]
    pain_by_pod: dict[int, list] = {}
    for e in cohort(db, tenant_id, f):
        for o in db.execute(select(Observation).where(Observation.encounter_id == e.id, Observation.status == "final",
                                                      Observation.pain_score.is_not(None))).scalars():
            pain_by_pod.setdefault((o.recorded_at.date() - e.surgery_at.date()).days, []).append(o.pain_score)
    return {
        "filters": {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in f.items() if v not in (None, "")},
        "episodes": n, "data_origin": origin,
        "data_notice": "All records in this environment are SYNTHETIC. Figures describe demonstration data and are not institutional performance.",
        "metrics": {
            "complications": _rate(sum(r["complication"] for r in rows), n),
            "unplanned_icu": _rate(sum(r["unplanned_icu"] for r in rows), n),
            "readmission": _rate(sum(r["readmission"] for r in rows), n),
            "length_of_stay_days": {"median": _median([r["los_days"] for r in disc]), "n": len(disc), "missing": n - len(disc),
                                    "missing_reason": "not yet discharged"},
            "milestone_completion": _rate(sum_("milestones_achieved"), sum_("milestones_due")),
            "pathway_adherence_on_time": _rate(sum_("milestones_on_time"), sum_("milestones_due")),
            "pain_burden": {"median_max_pain": _median([r["max_pain"] for r in pain_rows]),
                            "episodes_with_pain_ge7": _rate(sum(1 for r in pain_rows if r["any_pain_ge7"]), len(pain_rows)),
                            "missing": n - len(pain_rows)},
            "patient_reported": {"episodes_with_checkins": _rate(sum(1 for r in rows if r["patient_checkins"]), n),
                                 "median_sleep_quality_0_3": _median([r["mean_sleep_quality"] for r in rows if r["mean_sleep_quality"] is not None])},
            "follow_up_completion": _rate(sum_("followups_completed"), sum_("followups_due")),
            "assessment_timeliness": _rate(sum_("ward_gaps_within_schedule"), sum_("ward_gaps")),
            "data_completeness": _rate(sum_("complete_assessments"), sum_("staff_assessments")),
            "alert_burden": {"review_prompt_tasks": sum_("review_prompt_tasks"), "episode_days": round(sum_("episode_days"), 1),
                             "per_10_patient_days": round(10 * sum_("review_prompt_tasks") / sum_("episode_days"), 2) if rows else None},
        },
        "by_specialty": [{"specialty": k, **v} for k, v in sorted(by_spec.items())],
        "pain_by_pod": [{"pod": k, "median": _median(v), "n": len(v)} for k, v in sorted(pain_by_pod.items()) if k <= 14],
        "definitions": {
            "assessment_timeliness": "Share of consecutive ward staff assessments whose gap was within 125% of the pathway interval.",
            "data_completeness": "Share of staff assessments recording every pathway-required parameter.",
            "pathway_adherence_on_time": "Milestones achieved on or before the template's expected postoperative day.",
            "alert_burden": "Engine-generated review tasks per 10 patient-days (one task per new assessment with prompts).",
        },
    }


EXPORT_FIELDS = ["export_id", "data_origin", "age_group", "sex", "specialty", "pathway", "care_setting", "surgery_month",
                 "los_days", "complication", "unplanned_icu", "readmission", "max_pain", "milestones_due", "milestones_achieved",
                 "milestones_on_time", "patient_checkins", "followups_due", "followups_completed", "staff_assessments",
                 "complete_assessments", "review_prompt_tasks"]


def export_csv(db: Session, tenant_id: str, f: dict[str, Any], salt: str) -> tuple[str, int, int]:
    rows, excluded = [], 0
    for e in cohort(db, tenant_id, f):
        consent = db.execute(select(ConsentRecord.id).where(ConsentRecord.patient_id == e.patient_id,
                                                            ConsentRecord.purpose_code == "research_deidentified",
                                                            ConsentRecord.status == "active")).first()
        if not consent:
            excluded += 1
            continue
        r = episode_row(db, e)
        r["export_id"] = hashlib.sha256((salt + e.id).encode()).hexdigest()[:16]
        r["surgery_month"] = e.surgery_at.strftime("%Y-%m")
        rows.append({k: r.get(k) for k in EXPORT_FIELDS})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=EXPORT_FIELDS)
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue(), len(rows), excluded


def departments(db: Session, tenant_id: str):
    return db.execute(select(Department).where(Department.tenant_id == tenant_id)).scalars().all()
