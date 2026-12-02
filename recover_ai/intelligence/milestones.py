"""F. Recovery milestone tracking and G. procedure-specific pathway comparison."""
from __future__ import annotations

from datetime import datetime

from .explain import WORKFLOW
from .types import Flag, MilestoneState


def _check(o: dict, check: dict) -> bool:
    v = o.get(check["field"])
    if v is None:
        return False
    if "gte" in check:
        return v >= check["gte"]
    if "lte" in check:
        return v <= check["lte"]
    if "eq" in check:
        return v == check["eq"]
    return False


def postoperative_day(surgery_at: datetime, now: datetime) -> int:
    return max(0, (now.date() - surgery_at.date()).days)


def track(pathway: dict, obs: list[dict], records: dict[str, dict], pod: int) -> list[MilestoneState]:
    states = []
    for m in pathway.get("milestones", []):
        rec = records.get(m["code"])
        status, at, evidence = None, None, None
        if rec and rec.get("status") == "not_applicable":
            status = "not_applicable"
            evidence = "Marked not applicable by clinical team"
        elif rec and rec.get("status") == "achieved":
            status, at = "achieved", rec.get("recorded_at")
            evidence = "Recorded by clinical team"
        elif m.get("check"):
            hit = next((o for o in obs if _check(o, m["check"])), None)
            if hit:
                status, at = "achieved", hit["recorded_at"].isoformat()
                evidence = f"Observation recorded by {hit.get('source')}"
        if status is None:
            exp = m["expected_by_pod"]
            status = "behind" if pod > exp else ("due_today" if pod == exp else "upcoming")
        states.append(MilestoneState(code=m["code"], label=m["label"], label_hi=m.get("label_hi", m["label"]),
                                     category=m["category"], expected_by_pod=m["expected_by_pod"],
                                     status=status, achieved_at=at if isinstance(at, str) or at is None else at.isoformat(),
                                     evidence=evidence))
    return states


def compare(pathway: dict, states: list[MilestoneState], pod: int, care_setting: str) -> list[Flag]:
    if care_setting == "CLOSED":
        return []
    behind = [s for s in states if s.status == "behind"]
    if not behind:
        return []
    return [Flag(
        id=f"PW-BEHIND:{pod}:{','.join(s.code for s in behind)}", module="pathway", kind="review_prompt",
        title=f"{len(behind)} recovery milestone(s) behind pathway template", rule_id="PW-BEHIND",
        ruleset=f"PATHWAY {pathway['code']}",
        supporting=[{"value": s.label, "at": None, "source": f"expected by POD {s.expected_by_pod}"} for s in behind],
        rationale=(f"On postoperative day {pod}, these milestones are not yet recorded as achieved although the "
                   f"'{pathway['name']}' template expects them earlier: " + "; ".join(f"{s.label} (POD {s.expected_by_pod})" for s in behind) + "."),
        missing_information=["Milestones may be achieved but not yet documented"],
        recommended_workflow=WORKFLOW["pathway"], route_to=["nurse", "resident"],
    )]
