# RECOVER AI 1.0 (MVP) — Surgical Recovery Intelligence Platform

**The intelligence layer for surgical recovery.** *From the recovery room to the patient's home.*

RECOVER AI connects **PACU → surgical ward → discharge → home recovery → follow-up** in one explainable recovery record, with separate, permission-enforced workspaces for nurses, residents, consultants, patients, caregivers, hospital administrators, quality officers and platform administrators.

> **SYNTHETIC DEMONSTRATION BUILD.** All hospitals, staff, patients and credentials are fictional. RECOVER AI is **not** a medical device, **not** validated clinical decision support, and **not** a diagnostic, predictive, treatment or discharge tool. Review prompts support — never replace — clinical judgement and local escalation policy. Do not enter real patient information.

---

## 1. Quick start (Windows)

1. Install **Python 3.11–3.13** from python.org (tick *“Add python.exe to PATH”*).
2. Unzip RECOVER AI to e.g. `C:\RECOVER-AI`.
3. Double-click **`start_windows.bat`**. The first run creates a virtual environment and installs dependencies (≈2–4 min), applies database migrations, generates the synthetic demo data and opens **http://127.0.0.1:8000**.
4. Pick any demo account on the sign-in page (password for all: **`Recover@Demo2026`**).

Node.js is **not** needed: the React frontend ships pre-built in `frontend/dist`. Full instructions, PowerShell equivalents and troubleshooting: [`docs/INSTALL_WINDOWS.md`](docs/INSTALL_WINDOWS.md).

Demo timestamps are generated relative to the moment of seeding (so “overdue” is meaningful). To refresh the clock before a demonstration: **`reset_demo_windows.bat`** (or `python app.py --reset-demo`).

## 2. Demo accounts

| Username | Role | Start here |
|---|---|---|
| `nurse.asha` | Nurse — Surgical Ward A + PACU | Command centre with the 12-patient ward (Case 7), quick assessment, SBAR |
| `nurse.deepa` | Nurse — Ortho, Paediatric, Cardiac | Case 3 (functional delay), Case 5 (paediatric) |
| `resident.rohan` | Resident — General/Onco/OBG | Review queue, Case 2 trend review, discharge prep |
| `resident.sana` | Resident — Ortho/Paeds/Cardiac | Case 3 |
| `consultant.meera` | Consultant, governance lead | Oversight, census, sign-off, discharge decision, governance, FHIR/ABDM |
| `consultant.arjun` | Consultant, governance lead | Second approver for the two-person governance rule |
| `patient.anita` | Patient (Ward A, for the live discharge journey) | Recovery companion |
| `patient.vikram` | Patient (Case 4, at home, Hindi preference) | Companion, home check-in, ABDM consent |
| `caregiver.priya` | Caregiver of Case 4 (limited scopes) | Scoped caregiver view |
| `guardian.neha` | Verified guardian of Case 5 (7-year-old) | Bedside reports, guardian consent |
| `admin.kapoor` | Hospital administrator | Operations, organisation, users, DPDP privacy desk, audit, HMIS import |
| `quality.iyer` | Quality / research officer | Outcomes, cohorts, de-identified export |
| `sysadmin` | Platform administrator | Create hospitals (tenants), integrations, platform audit |
| `admin.coastal`, `nurse.coastal` | Users of a **second** fictional hospital | Tenant-isolation demonstration |

## 3. The 20-step demonstration journey

All steps are automated in `tests/test_journey.py` (API) and partly in `tests/e2e/` (browser). To perform it by hand:

| # | Who | What to do |
|---|---|---|
| 1 | `sysadmin` → `admin.kapoor` | *Hospitals → Create hospital*; then as admin *Organisation → add department / ward* |
| 2–4 | `nurse.asha` | Command centre: 17 patients, ordered by explained category; overdue assessments and routed tasks |
| 5 | `nurse.asha` | *Quick assessment* on **RA-1002** (Case 2) — enter vitals; see the prompts generated and tasks routed |
| 6–7 | `resident.rohan` | Review queue → RA-1002 → *Review & notes* → *Generate* (recorded facts vs synthesis) → sign review → *Escalate* |
| 8–9 | `consultant.meera` | Oversight → review queue → RA-1002 trajectory → countersign resident review → sign consultant review |
| 10 | `nurse.asha` | **RA-1008** (PACU) → *Handover & transfer* → generate PACU→ward SBAR → sign → transfer to Surgical Ward A |
| 11 | `resident.rohan` → `consultant.meera` | **RA-1007** → *Plan & discharge* → checklist + EN/HI instructions → *ready* → consultant approves |
| 12–13 | `patient.anita` | Companion shows the journey; *Check-in* → report fever + wound discharge |
| 14 | `resident.rohan` / `consultant.meera` | Post-discharge review tasks appear for both |
| 15 | any clinician | RA-1007 → *Recovery Passport* — complete PACU → home timeline |
| 16 | `admin.kapoor` | Operational dashboard (aggregate only) |
| 17 | `quality.iyer` | Outcomes, cohort filters, de-identified CSV |
| 18 | `consultant.meera` / `patient.vikram` | Case 4 → *FHIR / ABDM*: care-context link → HIU consent request → patient approves in app → HIP transfer (all **DEMO MODE**) |
| 19 | `consultant.meera` / `admin.kapoor` | FHIR bundle export; *Interoperability → Import episode* from the synthetic HMIS |
| 20 | `admin.kapoor` | *Audit trail* — every step above is logged; hash chain verifies as intact |

## 4. The seven documented scenarios

Detailed in [`docs/CLINICAL_INTELLIGENCE.md`](docs/CLINICAL_INTELLIGENCE.md#scenarios). All are synthetic and labelled in the UI.

| Case | Patient | Demonstrates |
|---|---|---|
| 1 Stable | RA-1001 | No prompts; milestones met; system never states “safe” or approves discharge |
| 2 Evolving concern | RA-1002 | HR 88→112, T 37.1→38.2, SpO₂ 97→94, pain 3→7 with timestamps; no diagnosis |
| 3 Functional delay | RA-1003 | Normal vitals; intake/mobility/pain-limited mobilisation; milestones behind |
| 4 Post-discharge | RA-1004 | Fever + wound discharge from home → urgent routed review; contacts shown; no reassurance |
| 5 Paediatric | RA-1005 | Distinct pathway; FLACC/FACES; caregiver reports; **adult thresholds never applied** |
| 6 Missing data | RA-1006 | Overdue + incomplete assessment shown explicitly; task generated |
| 7 Ward prioritisation | Surgical Ward A (12 patients) + others | Different work order per role, by explained category — not a score |

## 5. Architecture at a glance

```
React (Vite, pre-built)  ──HTTPS──▶  FastAPI (REST, OpenAPI at /api/docs)
  role-specific SPAs                    ├─ api/deps.py       auth, sessions, CSRF, permission checks
                                        ├─ core/rbac.py      single permission matrix (server-side)
                                        ├─ services/access.py row-level patient access + break-glass
                                        ├─ intelligence/     Recover Intelligence Engine (pure, versioned rules)
                                        ├─ services/         clinical workflows, summaries/AI, analytics, audit
                                        ├─ integrations/abdm ABHA · HIE-CM · HIP/HIU · HPR · HFR · FHIR (mock/sandbox)
                                        ├─ integrations/ehr  HMIS/LIS adapters, retry, mapping, idempotency
                                        └─ interop/          FHIR R4 mapping
SQLAlchemy 2 + Alembic  ──▶  SQLite (local demo)  |  PostgreSQL (staging/production)
```

Details: [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). API reference: [`docs/API.md`](docs/API.md) and live Swagger UI at `/api/docs`.

## 6. What is real, what is mock

| Capability | Status in this build |
|---|---|
| Role dashboards, workflows, RBAC, tenant isolation, audit, consent, analytics | **Working** (synthetic data) |
| Recover Intelligence Engine | **Working**, deterministic, versioned; thresholds are **illustrative demo values** |
| FHIR R4 export / import | **Working** locally; structural validation only |
| ABDM (ABHA, HIE-CM, HIP/HIU, HPR, HFR) | **Mock (DEMO MODE)**; sandbox adapters refuse to run until onboarding — see [`docs/ABDM_INTEGRATION.md`](docs/ABDM_INTEGRATION.md) |
| Hospital HMIS / LIS / monitoring | **Mock** synthetic systems; adapter interface ready |
| LLM summarisation | Off by default (deterministic). Optional Gemini / Anthropic / OpenAI via `.env`, de-identified input, safety-filtered output |
| Email / SMS | Demo outbox only |

## 7. Documentation

| Document | Contents |
|---|---|
| [INSTALL_WINDOWS.md](docs/INSTALL_WINDOWS.md) | Installation, running, resetting, troubleshooting |
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | Folder structure, data model, request flow, multi-tenancy, jobs |
| [CLINICAL_INTELLIGENCE.md](docs/CLINICAL_INTELLIGENCE.md) | Engine modules, every rule, scenarios, pathways, governance |
| [SECURITY.md](docs/SECURITY.md) | Authentication, permission matrix, isolation, audit, hardening |
| [DPDP_PRIVACY_GOVERNANCE.md](docs/DPDP_PRIVACY_GOVERNANCE.md) | Privacy-by-design framework mapped to the DPDP Act 2023 / Rules 2025 |
| [ABDM_INTEGRATION.md](docs/ABDM_INTEGRATION.md) | ABDM architecture, mock flows, activation steps for sandbox → production |
| [FHIR_MAPPING.md](docs/FHIR_MAPPING.md) | Resource mapping, codes, examples in `docs/fhir-examples/` |
| [API.md](docs/API.md) | Endpoint catalogue; machine-readable `docs/openapi.json` |
| [MIGRATION_FROM_V04.md](docs/MIGRATION_FROM_V04.md) | What changed from v0.4, importing a v0.4 database, defects found |
| [TEST_RESULTS.md](docs/TEST_RESULTS.md) | Tests executed and their results |
| [KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) | Honest limitations |
| [ROADMAP_DEPLOYMENT.md](docs/ROADMAP_DEPLOYMENT.md) | Production deployment roadmap and commercial value metrics |
| [ROADMAP_CLINICAL_VALIDATION.md](docs/ROADMAP_CLINICAL_VALIDATION.md) | Clinical validation roadmap |

## 8. Developer commands

```bash
pip install -r requirements-dev.txt
python app.py                       # run (http://127.0.0.1:8000)
python -m pytest                    # 52 backend tests
python -m playwright install chromium && python -m pytest -m e2e tests/e2e   # 6 browser workflow tests
cd frontend && npm install && npm run dev   # frontend hot reload (proxies /api to :8000)
cd frontend && npm run build                # rebuild frontend/dist
alembic revision --autogenerate -m "..."    # new migration after model changes
```

The original Streamlit prototype is preserved unchanged at `legacy/app_v04.py`.
