"""C. Functional recovery assessment: oral intake, mobility and pain-limited
mobilisation, independent of vital signs (catches 'stable observations,
delayed recovery')."""
from __future__ import annotations

from .explain import WORKFLOW
from .types import INTAKE_TEXT, MOBILITY_TEXT, Flag, RuleSetRef, point


def evaluate(obs: list[dict], rs: RuleSetRef | None) -> list[Flag]:
    cfg = (rs.rules.get("functional") if rs else None) or {
        "reduced_intake_consecutive": 2, "flag_mobility_decline": True, "flag_pain_interferes_mobility": True}
    ref = rs.ref if rs else "FUNCTIONAL-CORE v1"
    flags: list[Flag] = []
    intake = [o for o in obs if o.get("oral_intake") is not None]
    n = cfg.get("reduced_intake_consecutive", 2)
    if len(intake) >= n and all(o["oral_intake"] <= 1 for o in intake[-n:]):
        last = intake[-n:]
        flags.append(Flag(
            id=f"FN-INTAKE-LOW:{last[-1]['id']}", module="functional", kind="review_prompt",
            title="Oral intake inadequate in consecutive assessments", rule_id="FN-INTAKE-LOW", ruleset=ref,
            parameter="oral_intake", latest=point(last[-1], "oral_intake"), previous=point(last[-2], "oral_intake"),
            supporting=[{**point(o, "oral_intake"), "text": INTAKE_TEXT.get(o["oral_intake"])} for o in last],
            rationale=f"Oral intake recorded as 'sips only' or less in the last {n} assessments.",
            recommended_workflow=WORKFLOW["functional"],
        ))
    mob = [o for o in obs if o.get("mobility_level") is not None]
    if cfg.get("flag_mobility_decline") and len(mob) >= 2 and mob[-1]["mobility_level"] < mob[-2]["mobility_level"]:
        flags.append(Flag(
            id=f"FN-MOBILITY-DECLINE:{mob[-1]['id']}", module="functional", kind="review_prompt",
            title="Mobility reduced compared with previous assessment", rule_id="FN-MOBILITY-DECLINE", ruleset=ref,
            parameter="mobility_level", latest=point(mob[-1], "mobility_level"), previous=point(mob[-2], "mobility_level"),
            direction="falling",
            rationale=(f"Mobility recorded as '{MOBILITY_TEXT.get(mob[-1]['mobility_level'])}' after "
                       f"'{MOBILITY_TEXT.get(mob[-2]['mobility_level'])}' previously."),
            recommended_workflow=WORKFLOW["functional"],
        ))
    pim = [o for o in obs if o.get("pain_interferes_mobility") is not None]
    if cfg.get("flag_pain_interferes_mobility") and pim and pim[-1]["pain_interferes_mobility"]:
        o = pim[-1]
        flags.append(Flag(
            id=f"FN-PAIN-LIMITS:{o['id']}", module="functional", kind="review_prompt",
            title="Pain reported as limiting mobilisation", rule_id="FN-PAIN-LIMITS", ruleset=ref,
            parameter="pain_score", latest=point(o, "pain_score"),
            rationale="Most recent assessment records that pain is interfering with mobilisation.",
            recommended_workflow=WORKFLOW["functional"],
        ))
    return flags
