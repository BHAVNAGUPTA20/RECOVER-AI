# RECOVER AI — Architecture

## 1. Decisions

| Concern | Decision | Rationale |
|---|---|---|
| Frontend | React 18 + Vite, **shipped pre-built** in `frontend/dist`, served by FastAPI | Enterprise-grade UI with genuinely different role workspaces; no Node.js needed on clinical PCs |
| Backend | Python 3.11+, FastAPI, Pydantic v2, REST + OpenAPI | Typed validation at every boundary; automatic API docs |
| Data | SQLAlchemy 2 + Alembic; SQLite for demo, PostgreSQL for staging/production | Same models and migrations for both; production refuses SQLite |
| Clinical logic | Pure-Python **Recover Intelligence Engine**, no DB/network access | Deterministic, testable, versioned, auditable |
| AI | Provider abstraction; default deterministic; LLMs optional, de-identified input, safety filter | AI never generates orders or diagnoses; facts and synthesis are always separated |
| Security | Opaque server-side sessions, PBKDF2-SHA256, RBAC + row-level access, hash-chained audit | Server is the only enforcement point; nothing relies on frontend hiding |
| Interop | Adapter interfaces with Mock + Sandbox implementations | Honest status; activation needs only configuration + certification |

The v0.4 single-file Streamlit app was replaced (and preserved under `legacy/`) because Streamlit re-executes the whole script per interaction, cannot enforce per-request server-side authorisation cleanly, and cannot deliver mobile-first patient and caregiver experiences alongside clinician workspaces.

## 2. Folder structure

```
recover-ai/
├── app.py                         Launcher: migrate → seed (demo) → serve; --reset-demo, --import-legacy, --run-jobs
├── alembic.ini, migrations/       Alembic env + versions (0001 schema, 0002 append-only audit triggers)
├── requirements*.txt, Dockerfile, docker-compose.yml, .env.example, start_windows.bat, reset_demo_windows.bat
├── recover_ai/
│   ├── main.py                    App factory, security headers, structured logging, health check, SPA serving
│   ├── jobs.py                    Background sweep (overdue detection, task routing, session expiry)
│   ├── seed.py                    Synthetic hospitals, users, 29 patients, scenarios, consents, artefacts
│   ├── core/                      config · db · security (hashing, tokens, field encryption) · rbac · migrate
│   ├── models/                    35 tables: organisation, identity, clinical, workflow, governance, privacy, audit, interop
│   ├── intelligence/              Recover Intelligence Engine
│   │   ├── single_observation.py  A  · trends.py B · functional.py C · symptoms.py D · data_completeness.py E
│   │   ├── milestones.py          F/G tracking + pathway comparison · post_discharge.py H · explain.py I
│   │   ├── paediatric.py          Paediatric guardrail · engine.py orchestrator · types.py
│   ├── content/                   Pathway templates (8) · rule sets (adult demo v1, paediatric draft) · education EN/HI
│   ├── services/                  access (row-level + break-glass) · clinical (engine bridge, tasks, passport)
│   │                              summaries (facts, SBAR, AI providers) · analytics · audit
│   ├── api/deps.py, api/routers/  auth · clinical · portal (patient/caregiver) · admin · governance · quality · sysadmin · interop
│   ├── interop/fhir_mapper.py     Generic FHIR R4 mapping
│   └── integrations/
│       ├── abdm/                  abha_adapter · hiecm_adapter · fhir_adapter · hpr_adapter · hfr_adapter · sandbox_config · mock_abdm_service
│       └── ehr/                   base (retry, terminology) · mock_hmis (HMIS/LIS/monitoring) · importer
├── frontend/                      src/ (React) + dist/ (pre-built)
├── scripts/import_legacy_v04.py   Read-only importer for v0.4 databases
├── legacy/                        Original v0.4 prototype, unchanged
├── tests/                         52 backend tests + tests/e2e (6 browser tests)
└── docs/                          This documentation, OpenAPI spec, FHIR examples
```

## 3. Data model (35 tables)

- **Organisation & identity:** `tenants`, `departments`, `wards`, `users`, `ward_assignments`, `auth_sessions`, `password_reset_tokens`, `demo_outbox`.
- **Clinical:** `patients` (pseudonymous hospital ID; display label and phone encrypted), `encounters` (one surgical recovery episode with care setting PACU/WARD/HOME/CLOSED), `care_team_members`, `observations` (physiology, pain with tool, PONV, mobility, intake, sleep, wound, red-flag symptoms, I/O; amendments kept as versions), `clinical_notes`, `handovers` (SBAR + source facts), `passport_events`, `milestone_records`, `investigations`, `discharge_records`, `appointments`, `clinical_outcomes`.
- **Workflow:** `tasks` (routed by role, idempotent `source_key`).
- **Governance:** `pathways`, `rule_sets` (versioned; draft → pending_approval → active → retired).
- **Privacy:** `privacy_notices`, `processing_purposes`, `consent_records`, `caregiver_links` (scopes, guardian verification), `data_rights_requests`, `breach_incidents`, `break_glass_access`.
- **Audit:** `audit_log` (append-only, SHA-256 hash chain).
- **Interop:** `integration_configs`, `exchange_log` (idempotency + provenance), `abdm_care_contexts`, `abdm_consent_requests`.

Absent observations are stored as `NULL` and surfaced as missing — never defaulted.

## 4. Request flow

1. `api/deps.current_user` resolves the session (bearer or cookie), enforces idle and absolute timeouts and the CSRF header for cookie writes.
2. `require(permission)` checks the role matrix; denials are audited.
3. Patient-scoped endpoints call `services/access.get_patient_for`, which enforces tenant, relationship (care team / ward / self / caregiver scope / break-glass) and records an access audit event.
4. Clinical writes run the engine (`services/clinical.run_engine`) and route tasks idempotently (`sync_tasks`); passport events and audit records are written in the same transaction.

## 5. Multi-tenancy
Every patient-linked row carries `tenant_id`; every query filters by the caller's tenant. Identifiers from another tenant return 404. Pathways, rule sets, purposes, notices, contacts and integrations are per tenant, so hospitals can run different approved pathways. Tests in `tests/test_security_rbac.py` verify isolation through the API. Future hardening: PostgreSQL row-level security policies keyed on a session tenant variable (defence in depth).

## 6. Background jobs
`jobs.sweep_once` re-evaluates active encounters (so overdue assessments create tasks even when nobody opens a page) and expires sessions. It runs in-process every `RECOVER_JOB_INTERVAL_SEC`; in multi-instance deployments run one dedicated worker (`python app.py --run-jobs`) and set `RECOVER_BACKGROUND_JOBS=0` on web nodes.

## 7. Observability & operations
JSON structured logs with request IDs, `/api/health` (DB check) for load balancers, Docker `HEALTHCHECK`. Back-ups: PostgreSQL `pg_dump`/PITR (see deployment roadmap); for the SQLite demo, copy the `instance/` folder while stopped.
