"""Versioned rule-set content (DEMO).

ADULT_DEMO_RULES carries forward the transparent thresholds of prototype v0.4,
extended with trend, functional and symptom rules. They are ILLUSTRATIVE values
for synthetic demonstration. They are NOT a validated early-warning score, carry
no weights and produce no aggregate risk number. Each rule produces an
independent, explained review prompt.

PAEDIATRIC_DRAFT deliberately contains NO physiological ranges: the engine
refuses to apply physiological rules to children until a locally approved,
age-banded reference-range set has been entered and approved through governance.
"""
from __future__ import annotations

ADULT_DEMO_RULES = {
    "label": "Adult postoperative review prompts — DEMO v1 (illustrative, not clinically validated)",
    "single": [
        {"id": "SO-HR-HIGH", "param": "hr", "op": ">=", "value": 120, "unit": "bpm", "label": "Heart rate at or above configured threshold"},
        {"id": "SO-HR-LOW", "param": "hr", "op": "<=", "value": 40, "unit": "bpm", "label": "Heart rate at or below configured threshold"},
        {"id": "SO-SBP-LOW", "param": "sbp", "op": "<", "value": 90, "unit": "mmHg", "label": "Systolic BP below configured threshold"},
        {"id": "SO-SPO2-LOW", "param": "spo2", "op": "<", "value": 92, "unit": "%", "label": "SpO₂ below configured threshold"},
        {"id": "SO-RR-HIGH", "param": "rr", "op": ">=", "value": 25, "unit": "/min", "label": "Respiratory rate at or above configured threshold"},
        {"id": "SO-RR-LOW", "param": "rr", "op": "<=", "value": 8, "unit": "/min", "label": "Respiratory rate at or below configured threshold"},
        {"id": "SO-TEMP-HIGH", "param": "temp", "op": ">=", "value": 38.0, "unit": "°C", "label": "Temperature at or above configured threshold"},
        {"id": "SO-TEMP-LOW", "param": "temp", "op": "<", "value": 35.5, "unit": "°C", "label": "Temperature below configured threshold"},
        {"id": "SO-PAIN-SEVERE", "param": "pain_score", "op": ">=", "value": 8, "unit": "/10", "label": "Pain score at or above configured threshold"},
    ],
    "trend": [
        {"id": "TR-HR-RISE", "param": "hr", "direction": "rise", "delta": 20, "window_h": 72, "unit": "bpm", "label": "Heart rate rising across recorded observations"},
        {"id": "TR-TEMP-RISE", "param": "temp", "direction": "rise", "delta": 1.0, "window_h": 72, "unit": "°C", "label": "Temperature rising across recorded observations"},
        {"id": "TR-SPO2-FALL", "param": "spo2", "direction": "fall", "delta": 3, "window_h": 72, "unit": "%", "label": "SpO₂ falling across recorded observations"},
        {"id": "TR-RR-RISE", "param": "rr", "direction": "rise", "delta": 6, "window_h": 72, "unit": "/min", "label": "Respiratory rate rising across recorded observations"},
        {"id": "TR-SBP-FALL", "param": "sbp", "direction": "fall", "delta": 30, "window_h": 72, "unit": "mmHg", "label": "Systolic BP falling across recorded observations"},
        {"id": "TR-PAIN-RISE", "param": "pain_score", "direction": "rise", "delta": 3, "window_h": 72, "unit": "/10", "label": "Pain score rising across recorded observations"},
    ],
    "functional": {
        "reduced_intake_consecutive": 2,     # oral_intake <= 1 in N consecutive assessments
        "flag_mobility_decline": True,       # mobility_level lower than previous assessment
        "flag_pain_interferes_mobility": True,
    },
    "symptom": {
        "ponv_persistent_level": 3,          # persistent vomiting
        "burden_rise": 2,                    # increase in count of reported symptoms vs previous assessment
    },
    "data": {"overdue_grace_min": 0},
}

PAEDIATRIC_DRAFT = {
    "label": "Paediatric physiological review prompts — DRAFT (awaiting locally approved age-specific reference ranges)",
    "age_bands": [],          # e.g. {"min_age": 5, "max_age": 12, "ranges": {"hr": [lo, hi], ...}} — to be supplied locally
    "required_params": ["hr", "rr", "spo2", "sbp", "temp"],
    "notes": "Do not copy adult thresholds. Enter age-banded ranges approved by the paediatric governance group.",
}
