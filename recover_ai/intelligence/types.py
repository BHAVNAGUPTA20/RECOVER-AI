"""Data structures shared by the Recover Intelligence Engine modules.

The engine is a set of pure functions over plain data. It has no database or
network access, which keeps every rule deterministic, versioned and testable.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Any, Optional

PARAM_LABELS = {
    "hr": ("Heart rate", "bpm"), "sbp": ("Systolic BP", "mmHg"), "dbp": ("Diastolic BP", "mmHg"),
    "spo2": ("SpO₂", "%"), "rr": ("Respiratory rate", "/min"), "temp": ("Temperature", "°C"),
    "pain_score": ("Pain score", "/10"), "ponv": ("Nausea/vomiting level", ""),
    "mobility_level": ("Mobility level", ""), "oral_intake": ("Oral intake level", ""),
}

MOBILITY_TEXT = {0: "In bed", 1: "Sitting out", 2: "Walking with help", 3: "Independent"}
INTAKE_TEXT = {0: "Nil by mouth / not tolerating", 1: "Sips only", 2: "Reduced", 3: "Adequate"}
PONV_TEXT = {0: "None", 1: "Nausea", 2: "Vomited once", 3: "Persistent vomiting"}

DISCLAIMER = (
    "Review prompts support, and never replace, clinical judgement and local escalation policy. "
    "The absence of a prompt does not establish that a patient is safe."
)


@dataclass
class RuleSetRef:
    code: str
    version: int
    status: str
    population: str
    demo_only: bool
    rules: dict

    @property
    def ref(self) -> str:
        return f"{self.code} v{self.version}"


@dataclass
class EngineInput:
    now: datetime
    age_years: int
    care_setting: str
    setting_since: Optional[datetime]
    surgery_at: datetime
    pathway: dict
    observations: list[dict]                 # final observations, any order
    milestone_records: dict[str, dict] = field(default_factory=dict)  # code -> {status, recorded_at}
    adult_ruleset: Optional[RuleSetRef] = None
    paediatric_ruleset: Optional[RuleSetRef] = None   # only an ACTIVE (approved) set is passed in
    obs_interval_override_min: Optional[int] = None


@dataclass
class Flag:
    id: str
    module: str               # single_observation|trend|functional|symptom|data|pathway|post_discharge|paediatric
    kind: str                 # review_prompt|data_gap|information
    title: str
    rule_id: str
    ruleset: str
    rationale: str
    recommended_workflow: str
    parameter: Optional[str] = None
    latest: Optional[dict] = None
    previous: Optional[dict] = None
    baseline: Optional[dict] = None
    change: Optional[float] = None
    interval_hours: Optional[float] = None
    direction: Optional[str] = None
    consistent_direction: Optional[bool] = None
    supporting: list[dict] = field(default_factory=list)
    missing_information: list[str] = field(default_factory=list)
    route_to: list[str] = field(default_factory=lambda: ["nurse", "resident"])
    urgent_routing: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MilestoneState:
    code: str
    label: str
    label_hi: str
    category: str
    expected_by_pod: int
    status: str               # achieved|behind|due_today|upcoming|not_applicable
    achieved_at: Optional[str] = None
    evidence: Optional[str] = None


@dataclass
class EngineResult:
    generated_at: str
    pod: int
    care_setting: str
    population: str
    rulesets_applied: list[str]
    flags: list[Flag]
    milestones: list[MilestoneState]
    next_due_at: Optional[str]
    overdue_minutes: Optional[int]
    interval_min: Optional[int]
    priority_tier: int
    priority_reason: str
    notices: list[str]
    disclaimer: str = DISCLAIMER

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["counts"] = {
            "review_prompts": sum(1 for f in self.flags if f.kind == "review_prompt"),
            "data_gaps": sum(1 for f in self.flags if f.kind == "data_gap"),
            "information": sum(1 for f in self.flags if f.kind == "information"),
            "milestones_achieved": sum(1 for m in self.milestones if m.status == "achieved"),
            "milestones_total": sum(1 for m in self.milestones if m.status != "not_applicable"),
            "milestones_behind": sum(1 for m in self.milestones if m.status == "behind"),
        }
        return d


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat() if dt else None


def point(obs: dict, param: str) -> dict:
    return {"value": obs.get(param), "at": iso(obs["recorded_at"]), "source": obs.get("source")}


def hours_between(a: datetime, b: datetime) -> float:
    return round(abs((b - a).total_seconds()) / 3600.0, 1)
