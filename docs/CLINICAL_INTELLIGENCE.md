# Recover Intelligence Engine — clinical logic

> All thresholds, timings and lists in this document are **illustrative demonstration values**. They are not a validated early-warning score, carry no weights, and produce no aggregate risk number. Before any live use they must be reviewed, changed where necessary and approved through the hospital's clinical governance process (built into the product — see §6).

## 1. Design principles
1. **Separate, explainable modules** — each produces independent *review prompts*, *data gaps* or *information* items. No single generic risk score.
2. **Every prompt carries:** the parameter, baseline / previous / latest values with timestamps and source, time interval, direction (and whether it was consistent), supporting data points, missing information, the rule ID and rule-set version that fired, a plain-language reason, and a non-directive review workflow.
3. **Absent data is never normal.** Overdue and incomplete assessments are separate, visible data gaps that generate nursing tasks.
4. **No diagnosis, no orders, no reassurance.** Wording routes a concern to human review. The absence of prompts is explicitly *not* a statement of safety and never approves discharge.
5. **Paediatric guardrail.** Adult physiological rules are never applied to children (<18 y). Paediatric physiological prompts run only from an *active, governance-approved*, age-banded rule set.
6. **Pure and versioned.** `recover_ai/intelligence/` has no database or network access; inputs and outputs are plain data and fully unit-tested (`tests/test_engine.py`).

## 2. Modules

| Module | File | Purpose |
|---|---|---|
| A Single-observation review | `single_observation.py` | Latest value of each parameter vs configured thresholds; flags stale values (not in the most recent assessment) |
| B Longitudinal trends | `trends.py` | Change from the most favourable earlier value within a window; consistency of direction; all supporting points |
| C Functional recovery | `functional.py` | Consecutive inadequate intake, mobility decline, pain limiting mobilisation — independent of vital signs |
| D Symptom burden | `symptoms.py` | In-hospital red-flag symptoms, persistent PONV, rising count of reported symptoms |
| E Missing / overdue data | `data_completeness.py` | Care-plan schedule per setting (consultant override supported), overdue minutes, required parameters missing |
| F Milestone tracking | `milestones.track` | Pathway milestones achieved (recorded or evidenced by observations), due today, behind |
| G Pathway comparison | `milestones.compare` | One combined prompt listing milestones behind the procedure template |
| H Post-discharge review | `post_discharge.py` | Home reports with pathway red flags → urgent routing to resident + consultant |
| I Explainable alerts | `explain.py`, `types.Flag` | Standard non-directive workflow wording and the explanation structure |
| Paediatric guardrail | `paediatric.py` | Blocks adult rules; applies approved age bands only |
| Orchestrator | `engine.py` | Runs modules; assigns a **categorical** worklist tier with its reason |

### Worklist ordering (not a score)

| Tier | Meaning |
|---|---|
| 1 | Home report awaiting clinical review |
| 2 | Physiological / symptom review prompt |
| 3 | Assessment overdue |
| 4 | Functional recovery behind expectation |
| 5 | Incomplete documentation |
| 6 | No configured prompt (*not a statement of safety*) |

Within a tier, patients are ordered by overdue time. The tier and its reason are displayed on every card.

## 3. Rule set `ADULT-REVIEW v1` (demo, carried forward from prototype v0.4)

### Single-observation rules
| Rule | Label | Condition |
|---|---|---|
| `SO-HR-HIGH` | Heart rate at or above configured threshold | hr >= 120 bpm |
| `SO-HR-LOW` | Heart rate at or below configured threshold | hr <= 40 bpm |
| `SO-SBP-LOW` | Systolic BP below configured threshold | sbp < 90 mmHg |
| `SO-SPO2-LOW` | SpO₂ below configured threshold | spo2 < 92 % |
| `SO-RR-HIGH` | Respiratory rate at or above configured threshold | rr >= 25 /min |
| `SO-RR-LOW` | Respiratory rate at or below configured threshold | rr <= 8 /min |
| `SO-TEMP-HIGH` | Temperature at or above configured threshold | temp >= 38.0 °C |
| `SO-TEMP-LOW` | Temperature below configured threshold | temp < 35.5 °C |
| `SO-PAIN-SEVERE` | Pain score at or above configured threshold | pain_score >= 8 /10 |

### Trend rules
| Rule | Label | Condition |
|---|---|---|
| `TR-HR-RISE` | Heart rate rising across recorded observations | rise ≥ 20 bpm within 72 h |
| `TR-TEMP-RISE` | Temperature rising across recorded observations | rise ≥ 1.0 °C within 72 h |
| `TR-SPO2-FALL` | SpO₂ falling across recorded observations | fall ≥ 3 % within 72 h |
| `TR-RR-RISE` | Respiratory rate rising across recorded observations | rise ≥ 6 /min within 72 h |
| `TR-SBP-FALL` | Systolic BP falling across recorded observations | fall ≥ 30 mmHg within 72 h |
| `TR-PAIN-RISE` | Pain score rising across recorded observations | rise ≥ 3 /10 within 72 h |

### Functional, symptom and data rules
| Rule | Condition |
|---|---|
| `FN-INTAKE-LOW` | Oral intake “sips only” or less in 2 consecutive assessments |
| `FN-MOBILITY-DECLINE` | Mobility level lower than the previous assessment |
| `FN-PAIN-LIMITS` | Latest assessment records pain limiting mobilisation |
| `SY-REDFLAG` | Breathlessness, bleeding, new confusion or chest pain recorded (in hospital) |
| `SY-PONV` | Persistent vomiting recorded |
| `SY-BURDEN` | Count of reported symptoms rose by ≥ 2 since previous assessment |
| `PD-REDFLAG` | Home report (last 72 h) contains any pathway red flag: fever (or recorded T ≥ 38.0 °C), new wound discharge, bleeding, breathlessness, increasing wound pain, unable to keep fluids down, persistent vomiting, confusion, chest pain, calf pain/swelling, pain ≥ 8 |
| `DG-OVERDUE` | Now > last staff assessment (home: last check-in) + care-plan interval |
| `DG-INCOMPLETE` | Most recent staff assessment lacks a pathway-required parameter |
| `DG-NONE` | No staff assessment recorded in the episode |
| `PW-BEHIND` | Milestones not achieved after their template postoperative day |
| `PAED-GUARD` | Child without an active approved age-banded rule set → physiological prompts disabled, notice shown |

## 4. Pathway templates (8)

| Code | Name | Specialty | Population | Observation interval | Milestones | Follow-up |
|---|---|---|---|---|---|---|
| `GEN-ABD-MAJOR` | Major abdominal surgery recovery | General & abdominal surgery | adult | PACU 15 min, WARD 240 min, HOME 1440 min | 6 | D7, D30 |
| `GEN-LAP` | Laparoscopic general surgery recovery | General & abdominal surgery | adult | PACU 15 min, WARD 240 min, HOME 1440 min | 4 | D7, D14 |
| `ORTHO-ARTHRO` | Hip / knee arthroplasty recovery | Orthopaedics | adult | PACU 15 min, WARD 240 min, HOME 1440 min | 6 | D14, D42 |
| `CARDIAC-CABG` | Cardiac surgery (step-down ward) recovery | Cardiac surgery | adult | PACU 15 min, WARD 120 min, HOME 1440 min | 5 | D10, D42 |
| `OBGYN-LSCS` | Caesarean section / gynaecological surgery recovery | Obstetrics & gynaecology | adult | PACU 15 min, WARD 240 min, HOME 1440 min | 5 | D7, D42 |
| `PAED-GEN` | Paediatric surgery recovery | Paediatric surgery | paediatric | PACU 15 min, WARD 240 min, HOME 1440 min | 4 | D7 |
| `DAYCARE-AMB` | Day-care / ambulatory surgery | Day-care & ambulatory surgery | adult | PACU 15 min, WARD 60 min, HOME 1440 min | 4 | D1, D10 |
| `ONCO-MAJOR` | Major oncological surgery recovery | Oncological surgery | adult | PACU 15 min, WARD 240 min, HOME 1440 min | 5 | D10, D21 |

Each template also defines required observations, home check-in fields, post-discharge red flags, a discharge checklist, the escalation route and patient-facing milestone labels in Hindi. Pathways are stored per hospital, versioned and approved through governance.

## 5. Scenarios

All patients are synthetic and labelled in the UI (badge “CASE n”). Tests: `tests/test_engine.py` (pure engine) and `tests/test_journey.py` (end-to-end).

**Case 1 — Stable recovery (RA-1001).** 45 F, laparoscopic cholecystectomy, POD 1, HR 78, BP 122/78, SpO₂ 98 %, RR 16, T 36.8 °C, pain 2/10, independent, eating and drinking. *Expected and verified:* no review prompts; milestones achieved with evidence; tier 6 “no configured prompt (not a statement of safety)”; no discharge suggestion.

**Case 2 — Evolving concern (RA-1002).** 67 M, open right hemicolectomy, POD 3. POD 1 HR 88 / T 37.1 / SpO₂ 97 / pain 3 → POD 2 HR 98 / T 37.6 / SpO₂ 96 / pain 5 → POD 3 HR 112 / T 38.2 / SpO₂ 94 / pain 7, reduced mobility and intake. *Verified:* `SO-TEMP-HIGH`, `TR-HR-RISE` (+24 bpm, consistent), `TR-TEMP-RISE`, `TR-SPO2-FALL`, `TR-RR-RISE`, `TR-PAIN-RISE`, functional prompts; each with timestamps and supporting points; wording explicitly does not diagnose (no “infection”, “sepsis”); urgent review task routed to the resident.

**Case 3 — Stable physiology, delayed function (RA-1003).** 62 F, total knee arthroplasty, POD 2; normal vitals; sitting out only, sips only twice, pain limiting physiotherapy. *Verified:* no physiological prompts; `FN-INTAKE-LOW`, `FN-PAIN-LIMITS`, `PW-BEHIND` (walking and diet milestones); tier 4.

**Case 4 — Post-discharge concern (RA-1004, patient.vikram).** At home POD 5; reports increasing wound pain, new wound discharge, fever (T 38.4 °C). *Verified:* `PD-REDFLAG` with urgent tasks to resident and consultant; the patient sees a prominent review banner, local contact numbers and emergency advice; no reassurance and no self-treatment advice.

**Case 5 — Paediatric (RA-1005).** 7 M, laparoscopic appendicectomy, POD 1; HR 124–126, RR 24 (values that *would* trip adult rules); FLACC by nurse and FACES by the verified guardian. *Verified:* no adult thresholds applied (`PAED-GUARD` notice); caregiver-reported observations accepted at the bedside; a draft paediatric rule set without ranges cannot be approved; an approved age band would be applied (unit test).

**Case 6 — Missing assessments (RA-1006).** Last assessment 7 h ago on a 4-hourly plan, without RR and temperature. *Verified:* `DG-OVERDUE` (180 min), `DG-INCOMPLETE` listing the missing parameters; nursing task created; auto-resolved when a new assessment is recorded.

**Case 7 — Ward prioritisation (Surgical Ward A, 12 patients + PACU + home).** Mix of stable, single-observation prompt (SpO₂ 91 %, RA-1011), persistent PONV (RA-1013), HR trend (RA-1017), functional delay (RA-1014), incomplete documentation (RA-1016), overdue (RA-1006), post-discharge (RA-1004), plus paediatric and ortho cases on other wards. *Verified:* nurse sees due times and nursing tasks first; resident sees review prompts and functional delays; consultant sees post-discharge concerns, escalations, countersignatures and discharge decisions.

## 6. Governance workflow
- Rule sets and pathways are versioned per hospital: **draft → pending_approval → active → retired**. Activating a version retires the previous one; nothing is overwritten.
- Only consultants may propose; only consultants flagged as **governance lead** may approve, and **never their own proposal** (two-person rule, enforced server-side).
- Validation blocks malformed rules; a paediatric rule set cannot be approved without complete age-banded ranges.
- Every engine output lists the rule-set versions applied; all governance actions are audited.
- Consultants can set a patient-specific observation interval (care-plan override); nurses and residents cannot change care-plan orders or rules.

## 7. AI summarisation
The *Review & notes* tab shows **Recorded facts** (verbatim documentation with time and source) separately from **synthesis**. The default synthesis is rule-based. If an LLM provider is configured, it receives de-identified facts only, is instructed not to diagnose, infer causes, recommend treatment or state safety, and its output is rejected by a pattern-based safety filter if it does; failures fall back to the deterministic text. SBAR handover drafts are always deterministic templates over documented facts and must be reviewed and signed by the author.

Example engine output: [`engine_output_case2.json`](engine_output_case2.json).
