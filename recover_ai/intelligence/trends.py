"""B. Longitudinal trend analysis: direction and size of change for each
parameter within a configured time window, with every supporting data point."""
from __future__ import annotations

from datetime import timedelta

from .explain import WORKFLOW, fmt_value
from .types import Flag, PARAM_LABELS, RuleSetRef, hours_between, point


def series(obs: list[dict], param: str) -> list[dict]:
    return [o for o in obs if o.get(param) is not None]


def evaluate(obs: list[dict], rs: RuleSetRef) -> list[Flag]:
    flags: list[Flag] = []
    for rule in rs.rules.get("trend", []):
        p = rule["param"]
        s = series(obs, p)
        if len(s) < 2:
            continue
        latest = s[-1]
        window_start = latest["recorded_at"] - timedelta(hours=rule["window_h"])
        win = [o for o in s if o["recorded_at"] >= window_start]
        if len(win) < 2:
            continue
        # baseline = most favourable value in window before the latest point (largest rise / fall)
        earlier = win[:-1]
        if rule["direction"] == "rise":
            base = min(earlier, key=lambda o: o[p])
            change = latest[p] - base[p]
        else:
            base = max(earlier, key=lambda o: o[p])
            change = base[p] - latest[p]
        if change < rule["delta"]:
            continue
        seg = [o for o in win if o["recorded_at"] >= base["recorded_at"]]
        vals = [o[p] for o in seg]
        if rule["direction"] == "rise":
            consistent = all(b >= a for a, b in zip(vals, vals[1:]))
        else:
            consistent = all(b <= a for a, b in zip(vals, vals[1:]))
        label, unit = PARAM_LABELS.get(p, (p, rule.get("unit", "")))
        prev = s[-2]
        hrs = hours_between(base["recorded_at"], latest["recorded_at"])
        flags.append(Flag(
            id=f"{rule['id']}:{latest['id']}", module="trend", kind="review_prompt",
            title=rule["label"], rule_id=rule["id"], ruleset=rs.ref, parameter=p,
            latest=point(latest, p), previous=point(prev, p), baseline=point(base, p),
            change=round(change if rule["direction"] == "rise" else -change, 2), interval_hours=hrs,
            direction="rising" if rule["direction"] == "rise" else "falling",
            consistent_direction=consistent,
            supporting=[point(o, p) for o in win],
            rationale=(f"Configured rule {rule['id']} ({rs.ref}): {label} change of "
                       f"{fmt_value(rule['delta'], unit)} or more within {rule['window_h']} h. "
                       f"Recorded {fmt_value(base[p], unit)} → {fmt_value(latest[p], unit)} over {hrs} h"
                       f"{' with a consistent direction across ' + str(len(seg)) + ' observations' if consistent and len(seg) > 2 else ''}."),
            recommended_workflow=WORKFLOW["trend"],
        ))
    return flags
