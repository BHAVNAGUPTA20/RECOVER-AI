"""E. Missing and overdue assessment detection. Absent data is surfaced
explicitly and is never interpreted as normal."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Optional

from .explain import WORKFLOW
from .types import PARAM_LABELS, Flag

STAFF_SOURCES = {"nurse", "resident", "consultant", "seed", "ehr_import", "legacy_import", "device"}


def schedule(obs: list[dict], pathway: dict, care_setting: str, setting_since: Optional[datetime],
             surgery_at: datetime, override_min: Optional[int]) -> tuple[Optional[int], Optional[datetime], Optional[datetime]]:
    """Return (interval_min, last_assessment_at, next_due_at) for the current care setting."""
    if care_setting not in {"PACU", "WARD", "HOME"}:
        return None, None, None
    interval = override_min or pathway.get("observation_interval_min", {}).get(care_setting)
    if not interval:
        return None, None, None
    since = setting_since or surgery_at
    relevant = [o for o in obs if o["recorded_at"] >= since and
                (care_setting == "HOME" or o.get("source") in STAFF_SOURCES)]
    last = relevant[-1]["recorded_at"] if relevant else None
    anchor = last or since
    return interval, last, anchor + timedelta(minutes=interval)


def evaluate(obs: list[dict], pathway: dict, care_setting: str, setting_since, surgery_at, now: datetime,
             override_min: Optional[int], grace_min: int = 0, paediatric: bool = False):
    flags: list[Flag] = []
    interval, last, next_due = schedule(obs, pathway, care_setting, setting_since, surgery_at, override_min)
    overdue_min = None
    if next_due is not None and now > next_due + timedelta(minutes=grace_min):
        overdue_min = int((now - next_due).total_seconds() // 60)
        what = "Home recovery check-in" if care_setting == "HOME" else "Scheduled observation"
        flags.append(Flag(
            id=f"DG-OVERDUE:{care_setting}:{(last or setting_since or surgery_at).isoformat()}", module="data", kind="data_gap",
            title=f"{what} overdue by {overdue_min} min" if overdue_min < 180 else f"{what} overdue by {overdue_min // 60} h",
            rule_id="DG-OVERDUE", ruleset="DATA-COMPLETENESS v1",
            latest={"value": None, "at": last.isoformat() if last else None, "source": None},
            rationale=(f"Care-plan interval for {care_setting} is every {interval} min. "
                       f"Last assessment: {last.isoformat(timespec='minutes') if last else 'none recorded in this setting'}. "
                       f"Next was due {next_due.isoformat(timespec='minutes')}."),
            missing_information=["No assessment recorded since the scheduled time — current status is unknown"],
            recommended_workflow=WORKFLOW["data"], route_to=["nurse"],
        ))
    # completeness of the most recent staff assessment in hospital settings
    if care_setting in {"PACU", "WARD"}:
        staff = [o for o in obs if o.get("source") in STAFF_SOURCES]
        if staff:
            latest = staff[-1]
            required = pathway.get("required_observations", [])
            missing = [p for p in required if latest.get(p) is None]
            if missing:
                flags.append(Flag(
                    id=f"DG-INCOMPLETE:{latest['id']}", module="data", kind="data_gap",
                    title="Latest assessment incomplete: " + ", ".join(PARAM_LABELS.get(p, (p,))[0] for p in missing),
                    rule_id="DG-INCOMPLETE", ruleset="DATA-COMPLETENESS v1",
                    rationale="Pathway requires these parameters at each assessment; they were not recorded.",
                    missing_information=[f"{PARAM_LABELS.get(p, (p,))[0]} not recorded" for p in missing],
                    recommended_workflow=WORKFLOW["data"], route_to=["nurse"],
                ))
        else:
            flags.append(Flag(
                id=f"DG-NONE:{care_setting}", module="data", kind="data_gap",
                title="No clinical assessment recorded in this episode", rule_id="DG-NONE", ruleset="DATA-COMPLETENESS v1",
                rationale="No staff-recorded observation exists for this encounter.",
                missing_information=["All physiological parameters"], recommended_workflow=WORKFLOW["data"], route_to=["nurse"],
            ))
    return flags, interval, next_due, overdue_min
