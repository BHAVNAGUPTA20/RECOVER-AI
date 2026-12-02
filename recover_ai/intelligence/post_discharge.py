"""H. Post-discharge symptom review: any configured red-flag symptom in a home
report routes the patient to human clinical review (urgent routing)."""
from __future__ import annotations

from datetime import timedelta

from .explain import WORKFLOW
from .types import Flag

RED_FLAG_LABELS = {
    "fever_reported": "Fever", "wound_discharge": "New wound discharge", "bleeding": "Bleeding",
    "breathless": "Breathlessness", "wound_pain_increasing": "Increasing wound pain",
    "unable_oral": "Unable to keep fluids down", "persistent_vomiting": "Persistent vomiting",
    "confusion": "Confusion", "chest_pain": "Chest pain", "calf_pain": "Calf pain / swelling",
    "severe_pain": "Severe pain (8/10 or more)",
}


def red_flags_in(o: dict) -> list[str]:
    derived = {
        "fever_reported": bool(o.get("fever_reported")) or (o.get("temp") is not None and o["temp"] >= 38.0),
        "wound_discharge": o.get("wound_status") == "discharge",
        "bleeding": bool(o.get("bleeding")) or o.get("wound_status") == "bleeding",
        "breathless": bool(o.get("breathless")),
        "wound_pain_increasing": bool(o.get("wound_pain_increasing")),
        "unable_oral": o.get("oral_intake") == 0,
        "persistent_vomiting": (o.get("ponv") or 0) >= 3,
        "confusion": bool(o.get("confusion")),
        "chest_pain": bool(o.get("chest_pain")),
        "calf_pain": bool(o.get("calf_pain")),
        "severe_pain": (o.get("pain_score") or 0) >= 8,
    }
    return [k for k, v in derived.items() if v]


def evaluate(obs: list[dict], pathway: dict, care_setting: str, setting_since, now) -> list[Flag]:
    if care_setting != "HOME":
        return []
    configured = set(pathway.get("post_discharge_red_flags", RED_FLAG_LABELS.keys()))
    home = [o for o in obs if setting_since is None or o["recorded_at"] >= setting_since]
    recent = [o for o in home if o["recorded_at"] >= now - timedelta(hours=72)]
    flags: list[Flag] = []
    for o in reversed(recent):
        found = [k for k in red_flags_in(o) if k in configured]
        if found:
            flags.append(Flag(
                id=f"PD-REDFLAG:{o['id']}", module="post_discharge", kind="review_prompt",
                title="Home report needs clinical review: " + ", ".join(RED_FLAG_LABELS[k] for k in found),
                rule_id="PD-REDFLAG", ruleset="POST-DISCHARGE-CORE v1",
                latest={"value": [RED_FLAG_LABELS[k] for k in found], "at": o["recorded_at"].isoformat(), "source": o.get("source")},
                rationale=("Symptoms on the pathway's post-discharge review list were reported from home by "
                           f"the {o.get('source', 'patient')}."),
                recommended_workflow=WORKFLOW["post_discharge"], route_to=["resident", "consultant", "nurse"],
                urgent_routing=True,
            ))
            break  # most recent qualifying report
    return flags
