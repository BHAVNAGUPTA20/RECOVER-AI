"""A. Single-observation review: compares the latest recorded value of each
parameter against the configured (versioned) thresholds."""
from __future__ import annotations

import operator

from .explain import WORKFLOW, fmt_value
from .types import Flag, PARAM_LABELS, RuleSetRef, point

OPS = {">=": operator.ge, ">": operator.gt, "<=": operator.le, "<": operator.lt}


def latest_with(obs: list[dict], param: str):
    for o in reversed(obs):
        if o.get(param) is not None:
            return o
    return None


def previous_with(obs: list[dict], param: str, before):
    seen = False
    for o in reversed(obs):
        if o.get(param) is None:
            continue
        if not seen and o is before:
            seen = True
            continue
        if seen:
            return o
    return None


def evaluate(obs: list[dict], rs: RuleSetRef) -> list[Flag]:
    flags: list[Flag] = []
    if not obs:
        return flags
    latest_obs = obs[-1]
    for rule in rs.rules.get("single", []):
        p = rule["param"]
        o = latest_with(obs, p)
        # only evaluate the parameter if it was recorded in the most recent assessment that measured it
        if o is None:
            continue
        val = o[p]
        if OPS[rule["op"]](val, rule["value"]):
            prev = previous_with(obs, p, o)
            label, unit = PARAM_LABELS.get(p, (p, rule.get("unit", "")))
            stale = o is not latest_obs
            flags.append(Flag(
                id=f"{rule['id']}:{o['id']}", module="single_observation", kind="review_prompt",
                title=rule["label"], rule_id=rule["id"], ruleset=rs.ref, parameter=p,
                latest=point(o, p), previous=point(prev, p) if prev else None,
                rationale=(f"Configured rule {rule['id']} ({rs.ref}): {label} {rule['op']} "
                           f"{fmt_value(rule['value'], unit)}. Recorded value {fmt_value(val, unit)}."
                           + (" Note: this value is from an earlier assessment; the most recent assessment did not record it." if stale else "")),
                recommended_workflow=WORKFLOW["physiology"],
                missing_information=[f"{label} not recorded in the most recent assessment"] if stale else [],
                urgent_routing=True,
            ))
    return flags
