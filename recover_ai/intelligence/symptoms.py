"""D. Symptom burden analysis: persistent PONV, new red-flag symptoms and a rising
count of reported symptoms between assessments."""
from __future__ import annotations

from .explain import WORKFLOW
from .types import Flag, RuleSetRef, point

SYMPTOM_FIELDS = {
    "breathless": "Breathlessness", "bleeding": "Bleeding", "confusion": "New confusion",
    "fever_reported": "Fever reported", "wound_pain_increasing": "Increasing wound pain",
    "chest_pain": "Chest pain", "calf_pain": "Calf pain / swelling",
}
IN_HOSPITAL_RED_FLAGS = {"breathless", "bleeding", "confusion", "chest_pain"}


def symptom_list(o: dict) -> list[str]:
    out = [label for k, label in SYMPTOM_FIELDS.items() if o.get(k)]
    if (o.get("ponv") or 0) >= 1:
        out.append("Nausea / vomiting")
    if o.get("wound_status") in {"discharge", "bleeding", "ooze"}:
        out.append(f"Wound: {o['wound_status']}")
    return out


def evaluate(obs: list[dict], rs: RuleSetRef | None, care_setting: str) -> list[Flag]:
    if not obs:
        return []
    cfg = (rs.rules.get("symptom") if rs else None) or {"ponv_persistent_level": 3, "burden_rise": 2}
    ref = rs.ref if rs else "SYMPTOM-CORE v1"
    latest = obs[-1]
    flags: list[Flag] = []
    if care_setting != "HOME":  # at home, red flags are handled by the post-discharge module
        present = [k for k in IN_HOSPITAL_RED_FLAGS if latest.get(k)]
        if present:
            flags.append(Flag(
                id=f"SY-REDFLAG:{latest['id']}", module="symptom", kind="review_prompt",
                title="Symptom(s) reported requiring clinical review: " + ", ".join(SYMPTOM_FIELDS[k] for k in present),
                rule_id="SY-REDFLAG", ruleset=ref, latest={"value": [SYMPTOM_FIELDS[k] for k in present],
                                                         "at": latest["recorded_at"].isoformat(), "source": latest.get("source")},
                rationale="Symptom(s) configured for clinical review were recorded in the latest assessment.",
                recommended_workflow=WORKFLOW["symptom"], urgent_routing=True,
            ))
        if (latest.get("ponv") or 0) >= cfg["ponv_persistent_level"]:
            flags.append(Flag(
                id=f"SY-PONV:{latest['id']}", module="symptom", kind="review_prompt",
                title="Persistent nausea / vomiting recorded", rule_id="SY-PONV", ruleset=ref, parameter="ponv",
                latest=point(latest, "ponv"),
                rationale="Latest assessment records persistent vomiting.", recommended_workflow=WORKFLOW["symptom"],
            ))
    if len(obs) >= 2:
        prev = obs[-2]
        a, b = symptom_list(prev), symptom_list(latest)
        if len(b) - len(a) >= cfg["burden_rise"]:
            flags.append(Flag(
                id=f"SY-BURDEN:{latest['id']}", module="symptom", kind="review_prompt",
                title="Symptom burden increased since previous assessment", rule_id="SY-BURDEN", ruleset=ref,
                latest={"value": b, "at": latest["recorded_at"].isoformat(), "source": latest.get("source")},
                previous={"value": a, "at": prev["recorded_at"].isoformat(), "source": prev.get("source")},
                direction="rising",
                rationale=f"Number of reported symptoms rose from {len(a)} to {len(b)} (threshold +{cfg['burden_rise']}).",
                recommended_workflow=WORKFLOW["symptom"],
            ))
    return flags
