"""Fact extraction, SBAR handover drafting and constrained clinical synthesis.

Separation of concerns:
  * ``recorded_facts``  — verbatim documented data with timestamp, source and author role.
  * ``draft_sbar``      — deterministic template over recorded facts only (no inference).
  * ``synthesis``       — narrative summary. Default provider is deterministic. If an LLM
                          provider is configured, it receives de-identified facts only, its
                          output passes a safety filter and is always labelled as AI-generated.
Neither output is a clinical decision; both require clinician review before signing.
"""
from __future__ import annotations

import json
import re
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..intelligence.types import INTAKE_TEXT, MOBILITY_TEXT, PONV_TEXT
from ..models import ClinicalNote, Encounter, Investigation, Task, User
from .clinical import SETTING_LABEL, final_observations, run_engine


def _fmt(v, unit=""):
    if v is None:
        return "not recorded"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v}{unit}"


def recorded_facts(db: Session, enc: Encounter) -> list[dict[str, Any]]:
    facts: list[dict[str, Any]] = []
    p = enc.patient
    facts.append({"category": "context", "at": enc.surgery_at.isoformat(), "source": "encounter record",
                  "text": f"{p.age_years}-year-old ({p.sex}); {enc.procedure} under {enc.anaesthesia_type or 'anaesthesia not recorded'}"
                          f"{'; ASA ' + enc.asa_class if enc.asa_class else ''}."})
    if enc.preop_context:
        facts.append({"category": "context", "at": None, "source": "pre-operative record", "text": enc.preop_context})
    if enc.intraop_summary:
        facts.append({"category": "context", "at": enc.surgery_at.isoformat(), "source": "intra-operative record", "text": enc.intraop_summary})
    for o in final_observations(db, enc.id)[-6:]:
        parts = [f"HR {_fmt(o.hr)}", f"BP {_fmt(o.sbp)}/{_fmt(o.dbp)}", f"SpO₂ {_fmt(o.spo2, '%')}", f"RR {_fmt(o.rr)}",
                 f"T {_fmt(o.temp, '°C')}", f"pain {_fmt(o.pain_score, '/10')}{' (' + o.pain_tool + ')' if o.pain_tool else ''}"]
        if o.mobility_level is not None:
            parts.append(f"mobility: {MOBILITY_TEXT[o.mobility_level]}")
        if o.oral_intake is not None:
            parts.append(f"intake: {INTAKE_TEXT[o.oral_intake]}")
        if o.ponv is not None:
            parts.append(f"PONV: {PONV_TEXT[o.ponv]}")
        if o.wound_status:
            parts.append(f"wound: {o.wound_status}")
        sym = [k.replace("_", " ") for k in ("breathless", "bleeding", "confusion", "fever_reported", "wound_pain_increasing", "chest_pain", "calf_pain") if getattr(o, k)]
        if sym:
            parts.append("symptoms reported: " + ", ".join(sym))
        facts.append({"category": "observation", "at": o.recorded_at.isoformat(), "source": o.source,
                      "text": "; ".join(parts) + (f". Note: {o.notes}" if o.notes else "")})
    for n in db.execute(select(ClinicalNote).where(ClinicalNote.encounter_id == enc.id, ClinicalNote.status == "signed")
                        .order_by(ClinicalNote.signed_at.desc()).limit(3)).scalars():
        facts.append({"category": "review", "at": n.signed_at.isoformat() if n.signed_at else None,
                      "source": f"signed {n.note_type.replace('_', ' ')} ({n.author_role})",
                      "text": f"Assessment: {n.assessment}" + (f" Plan: {n.plan}" if n.plan else "")})
    for i in db.execute(select(Investigation).where(Investigation.encounter_id == enc.id)).scalars():
        facts.append({"category": "investigation", "at": i.requested_at.isoformat(), "source": "investigation tracker",
                      "text": f"{i.name}: {i.status}" + (f" — {i.result_summary}" if i.result_summary else "")})
    for t in db.execute(select(Task).where(Task.encounter_id == enc.id, Task.status.in_(["open", "acknowledged"]))).scalars():
        facts.append({"category": "pending", "at": t.created_at.isoformat(), "source": "task list",
                      "text": f"Pending ({t.target_role}): {t.title}"})
    return facts


def draft_sbar(db: Session, enc: Encounter, handover_type: str, author: User) -> dict[str, Any]:
    p = enc.patient
    res = run_engine(db, enc)
    obs = final_observations(db, enc.id)
    last = obs[-1] if obs else None
    prompts = [f for f in res.flags if f.kind == "review_prompt"]
    gaps = [f for f in res.flags if f.kind == "data_gap"]
    tasks = db.execute(select(Task).where(Task.encounter_id == enc.id, Task.status.in_(["open", "acknowledged"]))).scalars().all()
    situation = (f"{p.mrn}, {p.age_years} y, POD {res.pod} after {enc.procedure}. Current setting: "
                 f"{SETTING_LABEL.get(enc.care_setting)}. Handover type: {handover_type.replace('_', ' ').title()}.")
    background = "; ".join(x for x in [
        f"Anaesthesia: {enc.anaesthesia_type}" if enc.anaesthesia_type else None,
        f"ASA {enc.asa_class}" if enc.asa_class else None,
        enc.preop_context, enc.intraop_summary,
        f"Pathway: {enc.pathway_code}"] if x) or "No background recorded."
    if last:
        assess = (f"Latest assessment {last.recorded_at.strftime('%d %b %H:%M')} UTC ({last.source}): HR {_fmt(last.hr)}, "
                  f"BP {_fmt(last.sbp)}/{_fmt(last.dbp)}, SpO₂ {_fmt(last.spo2, '%')}, RR {_fmt(last.rr)}, "
                  f"T {_fmt(last.temp, '°C')}, pain {_fmt(last.pain_score, '/10')}"
                  f"{', mobility ' + MOBILITY_TEXT[last.mobility_level] if last.mobility_level is not None else ''}"
                  f"{', intake ' + INTAKE_TEXT[last.oral_intake] if last.oral_intake is not None else ''}.")
    else:
        assess = "No assessment recorded."
    if prompts:
        assess += " Documented review prompts: " + "; ".join(f.title for f in prompts) + "."
    if gaps:
        assess += " Data gaps: " + "; ".join(f.title for f in gaps) + "."
    ms = [m for m in res.milestones if m.status == "achieved"]
    assess += f" Milestones achieved: {len(ms)}/{len([m for m in res.milestones if m.status != 'not_applicable'])}."
    rec_items = [f"Outstanding: {t.title}" for t in tasks][:6]
    if res.next_due_at:
        rec_items.append(f"Next scheduled assessment due {res.next_due_at[:16].replace('T', ' ')} UTC per care plan")
    recommendation = ("; ".join(rec_items) or "No outstanding documented tasks.") + \
        " [Draft generated from documented facts only — the author must review, edit and add clinical judgement before signing.]"
    return {"situation": situation, "background": background, "assessment": assess, "recommendation": recommendation,
            "source_facts": [{"at": f["at"], "source": f["source"], "text": f["text"]} for f in recorded_facts(db, enc)]}


# ------------------------------------------------------------------ synthesis / AI providers
BLOCKED_PATTERNS = [r"\bdiagnos", r"\bsepsis\b", r"\bseptic\b", r"\bsafe to discharge\b", r"\bis safe\b", r"\bprescrib",
                    r"\badminister\b", r"\bstart (antibiotic|treatment)", r"\bprobability\b", r"\brisk score\b"]


def _deterministic(res, facts) -> str:
    lines = []
    trends = [f for f in res.flags if f.module == "trend"]
    for f in trends:
        b, l = (f.baseline or {}), (f.latest or {})
        lines.append(f"{f.parameter.replace('_', ' ')} changed from {_fmt(b.get('value'))} to {_fmt(l.get('value'))} over {f.interval_hours} h ({f.direction}).")
    for f in res.flags:
        if f.module in {"single_observation", "symptom", "functional", "pathway", "post_discharge"}:
            lines.append(f.title + ".")
    gaps = [f.title for f in res.flags if f.kind == "data_gap"]
    if gaps:
        lines.append("Data gaps: " + "; ".join(gaps) + ".")
    if not lines:
        lines.append("No configured review prompt is present in the recorded data. This does not establish that the patient is safe.")
    lines.append("This synthesis restates documented data and configured rule outputs; it does not infer a cause or diagnosis.")
    return " ".join(lines)


def _llm_call(prompt: str) -> str:
    s = get_settings()
    if s.ai_provider == "gemini":
        model = s.ai_model or "gemini-2.5-flash"
        r = httpx.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                       params={"key": s.ai_api_key}, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=30)
        r.raise_for_status()
        return r.json()["candidates"][0]["content"]["parts"][0]["text"]
    if s.ai_provider == "anthropic":
        r = httpx.post("https://api.anthropic.com/v1/messages",
                       headers={"x-api-key": s.ai_api_key, "anthropic-version": "2023-06-01"},
                       json={"model": s.ai_model or "claude-sonnet-5-5", "max_tokens": 400,
                             "messages": [{"role": "user", "content": prompt}]}, timeout=30)
        r.raise_for_status()
        return r.json()["content"][0]["text"]
    if s.ai_provider == "openai":
        r = httpx.post("https://api.openai.com/v1/chat/completions", headers={"Authorization": f"Bearer {s.ai_api_key}"},
                       json={"model": s.ai_model or "gpt-4o-mini", "messages": [{"role": "user", "content": prompt}]}, timeout=30)
        r.raise_for_status()
        return r.json()["choices"][0]["message"]["content"]
    raise RuntimeError("No LLM provider configured")


def synthesis(db: Session, enc: Encounter) -> dict[str, Any]:
    s = get_settings()
    res = run_engine(db, enc)
    facts = recorded_facts(db, enc)
    deterministic = _deterministic(res, facts)
    out = {"provider": "deterministic", "label": "Rule-based synthesis (no language model used)",
           "text": deterministic, "safety_filter": None}
    if s.ai_provider != "none" and s.ai_api_key:
        deid = [{"category": f["category"], "source": f["source"], "text": f["text"].replace(enc.patient.mrn, "[ID]")} for f in facts]
        prompt = ("You are summarising documented postoperative recovery data for a clinician. Use ONLY the facts "
                  "below. Do not diagnose, do not name possible causes, do not recommend treatment, do not state that "
                  "the patient is safe. Describe trends and outstanding items in at most 120 words.\nFACTS:\n"
                  + json.dumps(deid, ensure_ascii=False))
        try:
            text = _llm_call(prompt)
            if any(re.search(p, text, re.I) for p in BLOCKED_PATTERNS):
                out["safety_filter"] = "LLM output rejected by the clinical safety filter; deterministic synthesis shown."
            else:
                out = {"provider": s.ai_provider, "label": f"AI-generated synthesis ({s.ai_provider}) — verify against the recorded facts",
                       "text": text.strip(), "safety_filter": "passed"}
        except Exception as exc:  # network / provider failure falls back safely
            out["safety_filter"] = f"LLM unavailable ({type(exc).__name__}); deterministic synthesis shown."
    out["facts"] = facts
    out["engine"] = res.to_dict()
    return out
