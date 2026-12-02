"""Clinical rule tests for the Recover Intelligence Engine (pure functions)."""
from datetime import datetime, timedelta

from recover_ai.content.pathways import PATHWAY_INDEX
from recover_ai.content.rulesets import ADULT_DEMO_RULES, PAEDIATRIC_DRAFT
from recover_ai.intelligence import EngineInput, RuleSetRef, evaluate

NOW = datetime(2026, 12, 2, 9, 0)
ADULT = RuleSetRef("ADULT-REVIEW", 1, "active", "adult", True, ADULT_DEMO_RULES)
FORBIDDEN = ["sepsis", "infection", "diagnos", "is safe", "safe to discharge", "risk score", "probability"]


def o(i, t, src="nurse", **k):
    return dict(id=str(i), recorded_at=t, source=src, **k)


def run(obs, *, age=60, setting="WARD", pathway="GEN-ABD-MAJOR", surgery=None, since=None, paed=None, records=None):
    surgery = surgery or NOW - timedelta(days=1, hours=5)
    return evaluate(EngineInput(now=NOW, age_years=age, care_setting=setting, setting_since=since or surgery, surgery_at=surgery,
                                pathway=PATHWAY_INDEX[pathway], observations=obs, adult_ruleset=ADULT, paediatric_ruleset=paed,
                                milestone_records=records or {}))


def text_of(res):
    return " ".join(f.title + " " + f.rationale + " " + f.recommended_workflow for f in res.flags).lower()


def test_case1_stable_has_no_prompts_and_never_declares_safety():
    s = NOW - timedelta(hours=30)
    obs = [o(1, NOW - timedelta(hours=1), hr=78, sbp=122, dbp=78, spo2=98, rr=16, temp=36.8, pain_score=2, mobility_level=3, oral_intake=3, ponv=0)]
    r = run(obs, pathway="GEN-LAP", surgery=s)
    assert [f for f in r.flags if f.kind == "review_prompt"] == []
    assert r.priority_tier == 6 and "not a statement of safety" in r.priority_reason
    assert "does not establish that a patient is safe" in r.disclaimer
    assert all(m.status == "achieved" for m in r.milestones)


def test_case2_trends_explained_with_timestamps_and_no_diagnosis():
    s = NOW - timedelta(days=3)
    obs = [o(1, s + timedelta(days=1), hr=88, temp=37.1, spo2=97, pain_score=3, rr=16, sbp=124),
           o(2, s + timedelta(days=2), hr=98, temp=37.6, spo2=96, pain_score=5, rr=18, sbp=118),
           o(3, NOW - timedelta(hours=1), hr=112, temp=38.2, spo2=94, pain_score=7, rr=22, sbp=110, mobility_level=1, oral_intake=1)]
    r = run(obs, surgery=s)
    ids = {f.rule_id for f in r.flags}
    assert {"TR-HR-RISE", "TR-TEMP-RISE", "TR-SPO2-FALL", "TR-PAIN-RISE", "SO-TEMP-HIGH"} <= ids
    hr = next(f for f in r.flags if f.rule_id == "TR-HR-RISE")
    assert hr.baseline["value"] == 88 and hr.latest["value"] == 112 and hr.previous["value"] == 98
    assert hr.change == 24 and hr.direction == "rising" and hr.consistent_direction
    assert hr.latest["at"] and hr.interval_hours > 40 and len(hr.supporting) == 3
    assert "ADULT-REVIEW v1" in hr.rationale
    assert r.priority_tier == 2
    t = text_of(r)
    assert not any(w in t for w in FORBIDDEN if w not in {"diagnos"}) and "does not diagnose" in t


def test_case3_functional_delay_with_normal_vitals():
    s = NOW - timedelta(days=2, hours=3)
    base = dict(hr=80, sbp=130, dbp=80, spo2=97, rr=16, temp=36.9, pain_score=6)
    obs = [o(1, NOW - timedelta(hours=20), mobility_level=1, oral_intake=1, pain_interferes_mobility=True, **base),
           o(2, NOW - timedelta(hours=2), mobility_level=1, oral_intake=1, pain_interferes_mobility=True, **base)]
    r = run(obs, pathway="ORTHO-ARTHRO", surgery=s)
    assert not [f for f in r.flags if f.module in {"single_observation", "trend"}]
    ids = {f.rule_id for f in r.flags}
    assert {"FN-INTAKE-LOW", "FN-PAIN-LIMITS", "PW-BEHIND"} <= ids
    assert r.priority_tier == 4


def test_case4_post_discharge_red_flags_route_urgently():
    s = NOW - timedelta(days=5)
    home = NOW - timedelta(days=4)
    obs = [o(1, NOW - timedelta(hours=2), src="patient", wound_status="discharge", fever_reported=True, wound_pain_increasing=True, pain_score=6)]
    r = run(obs, setting="HOME", pathway="GEN-LAP", surgery=s, since=home)
    pd = [f for f in r.flags if f.module == "post_discharge"]
    assert len(pd) == 1 and pd[0].urgent_routing
    assert set(pd[0].latest["value"]) >= {"Fever", "New wound discharge", "Increasing wound pain"}
    assert r.priority_tier == 1
    assert "not been reassured" in pd[0].recommended_workflow


def test_case5_paediatric_never_uses_adult_thresholds():
    obs = [o(1, NOW - timedelta(hours=1), hr=150, rr=34, spo2=90, temp=38.5, pain_score=4, pain_tool="FLACC")]
    r = run(obs, age=7, pathway="PAED-GEN")
    assert not [f for f in r.flags if f.module in {"single_observation", "trend"}]
    assert any(f.rule_id == "PAED-GUARD" for f in r.flags) and r.population == "paediatric"
    assert any("NOT applied" in n for n in r.notices)
    # a DRAFT paediatric rule set is ignored
    draft = RuleSetRef("PAED-REVIEW", 1, "draft", "paediatric", True, PAEDIATRIC_DRAFT)
    assert any(f.rule_id == "PAED-GUARD" for f in run(obs, age=7, pathway="PAED-GEN", paed=draft).flags)
    # an ACTIVE, approved age-banded set is applied
    approved = RuleSetRef("PAED-REVIEW", 2, "active", "paediatric", True,
                          {"age_bands": [{"min_age": 5, "max_age": 12, "ranges": {"hr": [70, 140]}}]})
    r2 = run(obs, age=7, pathway="PAED-GEN", paed=approved)
    assert any(f.rule_id == "PAED-HR" for f in r2.flags)


def test_case6_missing_data_is_never_normal():
    obs = [o(1, NOW - timedelta(hours=7), hr=84, sbp=126, spo2=97, pain_score=3)]
    r = run(obs)
    overdue = next(f for f in r.flags if f.rule_id == "DG-OVERDUE")
    assert overdue.kind == "data_gap" and r.overdue_minutes == 180
    inc = next(f for f in r.flags if f.rule_id == "DG-INCOMPLETE")
    assert "Respiratory rate not recorded" in inc.missing_information
    # no observations at all
    r0 = run([])
    assert any(f.rule_id == "DG-NONE" for f in r0.flags)


def test_stale_value_is_labelled():
    obs = [o(1, NOW - timedelta(hours=3), spo2=89, hr=90), o(2, NOW - timedelta(hours=1), hr=92)]
    f = next(f for f in run(obs).flags if f.rule_id == "SO-SPO2-LOW")
    assert f.missing_information and "earlier assessment" in f.rationale


def test_no_aggregate_score_in_output():
    r = run([o(1, NOW - timedelta(hours=1), hr=125)]).to_dict()
    assert "score" not in {k.lower() for k in r} and "risk" not in " ".join(r.keys())
    assert r["rulesets_applied"] == ["ADULT-REVIEW v1"]


def test_no_active_adult_ruleset_disables_physiological_prompts():
    r = evaluate(EngineInput(now=NOW, age_years=50, care_setting="WARD", setting_since=None, surgery_at=NOW - timedelta(days=1),
                             pathway=PATHWAY_INDEX["GEN-LAP"], observations=[o(1, NOW - timedelta(hours=1), hr=150)]))
    assert not [f for f in r.flags if f.module == "single_observation"]
    assert any("No active adult rule set" in n for n in r.notices)
