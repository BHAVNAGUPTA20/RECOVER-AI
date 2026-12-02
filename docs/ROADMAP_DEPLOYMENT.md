# Production deployment roadmap

## Phase 0 — Now (synthetic MVP, this build)
Working platform with synthetic data, mock integrations, 58 executed tests. Suitable for demonstrations, stakeholder workshops, usability testing and governance design — **not** for real patient data.

## Phase 1 — Pilot readiness (≈ 3–4 months)
- **Governance:** institutional project approval; clinical safety officer; clinical governance committee to approve pathways and review rules (two-person workflow already built); data-protection impact assessment; legal review of notices, purposes, lawful bases, retention; regulatory classification review for software as a medical device.
- **Infrastructure:** India-hosted VM/Kubernetes or on-premise server; PostgreSQL 16 with encrypted storage, PITR backups, daily restore tests; TLS reverse proxy with HSTS; secrets manager; separate staging and production; `RECOVER_DEMO_MODE=0`.
- **Security:** MFA (TOTP) or hospital SSO (OIDC/SAML); WAF and rate limiting; VAPT/WASA by a CERT-In empanelled auditor; dependency and container scanning in CI; log shipping to write-once storage; DB-level `REVOKE UPDATE, DELETE` on `audit_log`; PostgreSQL row-level security per tenant (defence in depth).
- **Product:** SMS/WhatsApp gateway for patient reminders and urgent-task notifications to on-call staff; offline-tolerant patient PWA; WCAG 2.1 AA audit; professional Hindi (and further Indian-language) translation; scheduled retention/purge jobs; FHIR `AuditEvent` export.
- **Testing:** run the full suite against PostgreSQL; load test (e.g. 500 concurrent users, 2,000 active episodes); browser matrix; user-acceptance testing with nurses, residents, consultants, patients.

## Phase 2 — Integration (≈ 4–9 months, in parallel)
- HMIS/EMR integration via FHIR or HL7 v2 (ADT, OT list, vitals, labs) using the adapter framework; terminology mapping governed by the hospital.
- ABDM: HFR/HPR onboarding → sandbox → M1/M2/M3 → security audit → NHA approval → production (see `ABDM_INTEGRATION.md`); or integrate through the hospital's certified HMIS acting as HIP.
- Bedside monitor / device gateway where interfaces exist (observations flagged with `device` source).

## Phase 3 — Scale
- Multi-hospital SaaS: tenant onboarding automation, per-tenant encryption keys, data-residency controls, SLA monitoring, 24×7 support model.
- International: FHIR-based connectors (e.g. SMART on FHIR), localisation framework, jurisdiction-specific privacy modules (GDPR/HIPAA mappings) alongside DPDP.

## Measurable value (to be measured, not assumed)
Agree definitions and a **pre-implementation baseline** with the hospital, then compare after go-live (interrupted time series or stepped-wedge across wards):

| Metric | Source in RECOVER AI |
|---|---|
| Time to complete nursing assessments (overdue → assessed) | Operational dashboard (task timestamps) |
| % completed home recovery check-ins | Operational / quality dashboards |
| Time from concerning observation to documented clinical review | Prompt task created → review note signed |
| Missed / overdue assessment rate | Assessment timeliness metric |
| Post-discharge follow-up completion | Follow-up completion metric |
| Recovery milestone completion and on-time adherence | Quality dashboard |
| Alert burden (review prompts per 10 patient-days) | Quality dashboard |
| Length of stay, unplanned ICU transfer, unplanned readmission | Outcome registry (requires complete case ascertainment) |

No savings, outcome improvement or return on investment should be claimed until measured with an appropriate design.

## Target customers
Tertiary and teaching hospitals (governance, resident workflows, research exports), corporate hospitals and chains (multi-tenant analytics, ABDM, patient experience), surgical and day-care centres (PACU-to-home pathway, post-discharge check-ins).
