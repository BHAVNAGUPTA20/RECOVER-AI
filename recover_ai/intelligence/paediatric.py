"""Paediatric guardrail. Adult thresholds are never applied to children.
Physiological prompts for children run only from an ACTIVE, governance-approved
rule set containing an age band that covers the child's age."""
from __future__ import annotations

from .explain import WORKFLOW, fmt_value
from .single_observation import latest_with
from .types import PARAM_LABELS, Flag, RuleSetRef, point

NOT_CONFIGURED = ("Paediatric profile: adult physiological thresholds are NOT applied. No locally approved "
                  "age-specific reference ranges are active, so physiological review prompts are disabled for this "
                  "child. Functional, symptom, caregiver-reported and missing-data checks remain active. Use "
                  "age-appropriate clinical assessment and local paediatric policy.")


def band_for(rs: RuleSetRef | None, age: int):
    if rs is None or rs.status != "active":
        return None
    for b in rs.rules.get("age_bands", []):
        if b["min_age"] <= age <= b["max_age"] and b.get("ranges"):
            return b
    return None


def evaluate(obs: list[dict], rs: RuleSetRef | None, age: int) -> tuple[list[Flag], list[str]]:
    band = band_for(rs, age)
    if band is None:
        return [Flag(id="PD-NOT-CONFIGURED", module="paediatric", kind="information",
                     title="Paediatric physiological prompts not configured", rule_id="PAED-GUARD",
                     ruleset=rs.ref if rs else "none active", rationale=NOT_CONFIGURED,
                     recommended_workflow=WORKFLOW["paediatric"], route_to=[])], [NOT_CONFIGURED]
    flags = []
    for p, (lo, hi) in band["ranges"].items():
        o = latest_with(obs, p)
        if o is None:
            continue
        v = o[p]
        if v < lo or v > hi:
            label, unit = PARAM_LABELS.get(p, (p, ""))
            flags.append(Flag(
                id=f"PAED-{p.upper()}:{o['id']}", module="single_observation", kind="review_prompt",
                title=f"{label} outside locally approved range for age {band['min_age']}–{band['max_age']} y",
                rule_id=f"PAED-{p.upper()}", ruleset=rs.ref, parameter=p, latest=point(o, p),
                rationale=f"Approved paediatric range {fmt_value(lo, unit)}–{fmt_value(hi, unit)}; recorded {fmt_value(v, unit)}.",
                recommended_workflow=WORKFLOW["paediatric"], urgent_routing=True))
    return flags, [f"Paediatric rule set {rs.ref} applied (age band {band['min_age']}–{band['max_age']} y)."]
