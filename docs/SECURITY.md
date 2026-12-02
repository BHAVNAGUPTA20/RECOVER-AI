# Security, access control and auditability

## Authentication
- Passwords: PBKDF2-HMAC-SHA256, 390,000 iterations (configurable), 16-byte random salt; policy ≥10 characters with upper, lower, digit, symbol. Temporary passwords force a change at first login.
- Sessions: 256-bit random opaque tokens; only their SHA-256 digest is stored. **Idle timeout 30 min, absolute 10 h** (configurable). Logout, password reset and user deactivation revoke sessions immediately.
- Browser transport: httpOnly, `SameSite=Strict` cookie (`Secure` when `RECOVER_COOKIE_SECURE=1` behind HTTPS) + mandatory `X-Requested-With` header on cookie-authenticated writes (CSRF). API clients use bearer tokens.
- Brute force: 5 failures lock the account for 15 min; failure responses are generic (no account enumeration); every attempt is audited.
- Password reset: single-use, 30-minute codes stored as digests; delivered through the demo outbox (replace with email/SMS gateway in production).
- **MFA:** schema flag present; TOTP or hospital SSO (SAML/OIDC) is on the roadmap.

## Authorisation (enforced on the server only)
1. **Role permissions** — `recover_ai/core/rbac.py` is the single source of truth; every endpoint declares the permission it needs. Denials return 403 and are audited.
2. **Row-level patient access** — `services/access.py`: same tenant **and** one of: own record (patient); active caregiver link with the required scope (caregiver; consent management only for a *verified* guardian); care-team membership, assignment to the patient's current ward, or an active break-glass grant (clinicians). Administrators and quality officers have **no** row-level clinical access.
3. **Tenant isolation** — every query filters by tenant; foreign identifiers return 404 (existence is not revealed).
4. **Workflow guards** — e.g. transfer requires a signed PACU→ward SBAR; discharge approval requires a complete checklist, consultant permission and documented consideration of open prompts; patient- or caregiver-reported entries cannot be altered by staff; amendments keep the original.

### Break-glass
Clinicians may obtain emergency access to a patient outside their care relationship by exact hospital ID plus a justification (≥20 characters). Access lasts 60 min (configurable), is audited with the justification and appears in the administrator's break-glass review queue for an outcome decision.

## Permission matrix (generated from code)

| Permission | Nurse | Resident / junior doctor | Consultant / attending | Patient | Caregiver / guardian | Hospital administrator | Quality / research officer | System administrator |
|---|---|---|---|---|---|---|---|---|
| `patient.read_clinical` — Read the clinical record of patients in the user's care relationship | ● | ● | ● |  |  |  |  |  |
| `observation.create` — Record observations and assessments | ● | ● | ● |  |  |  |  |  |
| `observation.amend` — Amend an observation (original retained; reason required) | ● | ● | ● |  |  |  |  |  |
| `nursing.assessment` — Complete structured nursing assessments | ● |  |  |  |  |  |  |  |
| `note.nursing` — Write nursing notes | ● |  |  |  |  |  |  |  |
| `note.resident_review` — Write resident clinical review notes |  | ● |  |  |  |  |  |  |
| `note.consultant_review` — Write and sign consultant reviews |  |  | ● |  |  |  |  |  |
| `note.countersign` — Countersign resident reviews |  |  | ● |  |  |  |  |  |
| `task.work` — View and update clinical tasks | ● | ● | ● |  |  |  |  |  |
| `escalate.to_resident` — Escalate a concern to the resident team | ● |  |  |  |  |  |  |  |
| `escalate.to_consultant` — Escalate a concern to the consultant |  | ● | ● |  |  |  |  |  |
| `handover.write` — Create and sign structured handovers | ● | ● | ● |  |  |  |  |  |
| `encounter.transfer` — Transfer a patient between care settings with signed handover | ● | ● | ● |  |  |  |  |  |
| `milestone.record` — Record recovery milestones | ● | ● | ● |  |  |  |  |  |
| `investigation.manage` — Track investigations |  | ● | ● |  |  |  |  |  |
| `discharge.prepare` — Prepare discharge checklist |  | ● | ● |  |  |  |  |  |
| `discharge.approve` — Approve discharge (independent clinician decision) |  |  | ● |  |  |  |  |  |
| `careplan.edit` — Edit consultant-approved care-plan orders (e.g. observation frequency) |  |  | ● |  |  |  |  |  |
| `outcome.record` — Record postoperative outcomes (complications, ICU, readmission) |  | ● | ● |  |  |  |  |  |
| `summary.generate` — Generate fact-based summaries / SBAR drafts | ● | ● | ● |  |  |  |  |  |
| `governance.propose` — Propose clinical pathway / rule-set versions |  |  | ● |  |  |  |  |  |
| `governance.approve` — Approve clinical pathway / rule-set versions (governance lead) |  |  | ●* |  |  |  |  |  |
| `breakglass.request` — Request time-limited emergency access with justification | ● | ● | ● |  |  |  |  |  |
| `self.portal` — Use the patient recovery companion for own record |  |  |  | ● |  |  |  |  |
| `caregiver.portal` — Use the caregiver view for linked patients within granted scopes |  |  |  |  | ● |  |  |  |
| `consent.manage_own` — Give or withdraw own consents and manage caregiver sharing |  |  |  | ● |  |  |  |  |
| `rights.request` — Submit data-principal rights requests and grievances |  |  |  | ● |  |  |  |  |
| `abdm.consent_decide` — Approve or deny ABDM consent requests (mock HIE-CM) |  |  |  | ● |  |  |  |  |
| `analytics.operational` — View operational analytics (aggregate, minimum necessary) |  |  |  |  |  | ● | ● |  |
| `quality.read` — View quality and outcome analytics |  |  |  |  |  |  | ● |  |
| `quality.export` — Export de-identified quality datasets |  |  |  |  |  |  | ● |  |
| `org.manage` — Manage departments and wards |  |  |  |  |  | ● |  |  |
| `user.manage` — Provision, deactivate and reset users within the tenant |  |  |  |  |  | ● |  | ● |
| `privacy.manage` — Handle data-rights requests, grievances and breach workflow |  |  |  |  |  | ● |  |  |
| `breakglass.review` — Review emergency-access events |  |  |  |  |  | ● |  |  |
| `audit.read_tenant` — Read the tenant audit trail (read-only) |  |  |  |  |  | ● |  | ● |
| `audit.read_all` — Read the platform audit trail and verify the hash chain |  |  |  |  |  |  |  | ● |
| `tenant.manage` — Create and configure hospital tenants |  |  |  |  |  |  |  | ● |
| `integration.read` — View integration status |  |  | ● |  |  | ● |  | ● |
| `integration.manage` — Configure integrations and run demo exchanges |  |  |  |  |  | ● |  | ● |
| `fhir.export` — Export a patient's record as a FHIR bundle |  | ● | ● |  |  |  |  |  |
| `abdm.request` — Raise ABDM (mock) consent requests / link care contexts |  | ● | ● |  |  |  |  |  |

\* governance lead consultants only; the proposer can never approve their own version (two-person rule).

Additional row-level rules apply to every patient-scoped permission (see above).

## Audit trail
- Events: sign-in/out and failures, lockouts, every patient record access (with access basis), access denials, observation create/amend, notes create/sign/countersign, escalations, handovers, transfers, discharge decisions, care-plan changes, consent give/withdraw, caregiver grants/revocations, guardian verification, rights requests, breach steps, break-glass grants/reviews, user and permission changes, data exports, FHIR exports, ABDM consent and transfers, HMIS imports, governance decisions, audit viewing.
- **Append-only**: ORM refuses UPDATE/DELETE; migration 0002 installs database triggers (PostgreSQL and SQLite) that reject UPDATE/DELETE; no API writes or deletes audit rows.
- **Tamper evidence**: each record stores the SHA-256 of its content + the previous record's hash. `GET /api/admin/audit/verify` recomputes the chain (tested to detect modification).
- PostgreSQL production: additionally `REVOKE UPDATE, DELETE ON audit_log FROM recover_app;` and ship logs to a write-once store (e.g. object storage with retention lock) daily.

## Data protection in the platform
- Application-level encryption (Fernet/AES-128-CBC + HMAC) of directly identifying fields (`patients.display_label`, `patients.contact_phone`); key from `RECOVER_FIELD_KEY` (mandatory in production; use a KMS/secret manager).
- Pseudonymous hospital identifiers throughout; no Aadhaar numbers, ABHA OTPs or ABDM credentials are stored; only ABHA address and a masked ABHA number.
- Security headers: CSP (`script-src 'self'`), `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store` on API responses.
- Quality exports are de-identified (per-export random pseudonyms, month-level dates, age bands) and limited to patients with active research consent.

## Production hardening checklist
TLS 1.2+ reverse proxy with HSTS; `RECOVER_ENV=production`, `RECOVER_DEMO_MODE=0`, `RECOVER_COOKIE_SECURE=1`; PostgreSQL with encrypted storage, least-privilege DB role, PITR backups, tested restores; secrets in a vault; WAF/rate limiting; dependency and container scanning; VAPT / WASA by a CERT-In empanelled auditor; MFA/SSO; centralised log monitoring and alerting; incident-response runbook aligned with CERT-In 6-hour reporting directions and the DPDP breach workflow.
