"""Recover Intelligence Engine — orchestrator.

Runs each independent module and returns explained flags plus a *categorical*
worklist position. There is deliberately no aggregate risk score: the work
ordering is by flag category and time, and the reason is always shown.
"""
from __future__ import annotations

from . import data_completeness, functional, milestones, paediatric, post_discharge, single_observation, symptoms, trends
from .types import EngineInput, EngineResult

TIERS = {
    1: "Home report awaiting clinical review",
    2: "Physiological / symptom review prompt",
    3: "Assessment overdue",
    4: "Functional recovery behind expectation",
    5: "Incomplete documentation",
    6: "No configured prompt (not a statement of safety)",
}


def _tier(flags) -> tuple[int, str]:
    mods = {(f.module, f.kind) for f in flags}
    if any(m == "post_discharge" for m, _ in mods):
        t = 1
    elif any(m in {"single_observation", "trend", "symptom"} and k == "review_prompt" for m, k in mods):
        t = 2
    elif any(f.rule_id == "DG-OVERDUE" for f in flags):
        t = 3
    elif any(m in {"functional", "pathway"} for m, _ in mods):
        t = 4
    elif any(k == "data_gap" for _, k in mods):
        t = 5
    else:
        t = 6
    return t, TIERS[t]


def evaluate(inp: EngineInput) -> EngineResult:
    obs = sorted(inp.observations, key=lambda o: o["recorded_at"])
    is_child = inp.age_years < 18
    flags, notices, applied = [], [], []
    pod = milestones.postoperative_day(inp.surgery_at, inp.now)

    if is_child:
        f, n = paediatric.evaluate(obs, inp.paediatric_ruleset, inp.age_years)
        flags += f
        notices += n
        if inp.paediatric_ruleset and inp.paediatric_ruleset.status == "active":
            applied.append(inp.paediatric_ruleset.ref)
    elif inp.adult_ruleset is not None:
        applied.append(inp.adult_ruleset.ref)
        if inp.adult_ruleset.demo_only:
            notices.append(f"Rule set {inp.adult_ruleset.ref} is approved for SYNTHETIC DEMONSTRATION only; "
                           "thresholds are illustrative and not clinically validated.")
        flags += single_observation.evaluate(obs, inp.adult_ruleset)
        flags += trends.evaluate(obs, inp.adult_ruleset)
    else:
        notices.append("No active adult rule set: physiological prompts are disabled until governance approves one.")

    rs_for_core = None if is_child else inp.adult_ruleset
    flags += functional.evaluate(obs, rs_for_core)
    flags += symptoms.evaluate(obs, rs_for_core, inp.care_setting)
    flags += post_discharge.evaluate(obs, inp.pathway, inp.care_setting, inp.setting_since, inp.now)

    grace = (inp.adult_ruleset.rules.get("data", {}).get("overdue_grace_min", 0) if inp.adult_ruleset else 0)
    dflags, interval, next_due, overdue = data_completeness.evaluate(
        obs, inp.pathway, inp.care_setting, inp.setting_since, inp.surgery_at, inp.now,
        inp.obs_interval_override_min, grace, is_child)
    flags += dflags

    states = milestones.track(inp.pathway, obs, inp.milestone_records, pod)
    flags += milestones.compare(inp.pathway, states, pod, inp.care_setting)

    tier, reason = _tier(flags)
    return EngineResult(
        generated_at=inp.now.isoformat(), pod=pod, care_setting=inp.care_setting,
        population="paediatric" if is_child else "adult", rulesets_applied=applied, flags=flags,
        milestones=states, next_due_at=next_due.isoformat() if next_due else None, overdue_minutes=overdue,
        interval_min=interval, priority_tier=tier, priority_reason=reason, notices=notices,
    )
