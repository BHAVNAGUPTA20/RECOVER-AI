# Privacy and data-governance framework (DPDP Act 2023 / DPDP Rules 2025)

> **Important.** This framework describes how RECOVER AI is *built to support* a hospital's obligations under the Digital Personal Data Protection Act, 2023 and the DPDP Rules, 2025. Implementing these features **does not by itself establish legal compliance**. The hospital, as Data Fiduciary, must have its legal and privacy officers determine lawful bases, retention periods, notices, contracts and procedures. This is not legal advice.

## 1. Regulatory timeline (as understood on 2 December 2026 — confirm with counsel)
- The DPDP Rules, 2025 were notified on 13–14 November 2025 with phased commencement.
- Rules 1, 2 and 17–21 (largely the Data Protection Board) took effect immediately.
- Rule 4 (Consent Manager registration) took effect after 12 months (≈ November 2026).
- Rules 3, 5–16, 22 and 23 — notice, consent operations, security safeguards, breach intimation, retention/erasure, children's data, significant data fiduciary duties and others — take effect **18 months after notification (13 May 2027)**.
- Breach intimation under the Rules: affected Data Principals informed without delay; the Data Protection Board receives an intimation without delay and a detailed report within 72 hours of awareness (subject to extension by the Board).

RECOVER AI is designed so these obligations can be operated before they become mandatory.

## 2. Roles
| Role | Who | In RECOVER AI |
|---|---|---|
| Data Fiduciary | The hospital (tenant) | Tenant-level notices, purposes, contacts, retention policy |
| Data Processor | RECOVER AI vendor / hosting provider | Contracted under a data-processing agreement (§6) |
| Data Principal | Patient; for a child, acting through parent/lawful guardian | Patient app; verified guardian links |
| Grievance / DPO function | Hospital privacy officer | Administrator *Privacy desk* (`privacy.manage`) — a dedicated DPO role is recommended |

## 3. Requirement-by-requirement implementation

| # | Requirement | Implementation | Where | Hospital action needed |
|---|---|---|---|---|
| 1 | Clear privacy notice | Versioned notices per tenant in English and Hindi; consent records store the notice version | `privacy_notices`; patient app → Privacy | Legal review of template text; add languages |
| 2 | Purpose-specific consent where consent is the basis | Six purposes, each with data categories, lawful basis, retention; give/withdraw per purpose | `processing_purposes`, `consent_records` | Confirm purposes and bases |
| 3 | Consent records with timestamp and version | Who gave, relationship (self/guardian/staff-recorded), method, purpose, data categories, notice version, given/withdrawn time | `consent_records` | — |
| 4 | Withdrawal | One-tap withdrawal with **real effects**: caregiver links revoked; home check-ins blocked; research exports exclude the patient | `/api/me/consents/{id}/withdraw` | Confirm downstream effects |
| 5 | Data-principal rights workflow | Access, correction, erasure, grievance, nomination requests with 30-day target dates and tracked responses | Patient app; Privacy desk | Set response SLAs |
| 6 | Access & correction | Machine-readable self-service data export; correction via request; clinical notes via medical-records process | `/api/me/data-export` | Define medical-records access process |
| 7 | Erasure subject to legal retention | Erasure requests are assessed; the response explains what is retained under medical-records law | Rights workflow | Define retention rules |
| 8 | Grievance redressal | Grievance request type; Board escalation path stated in the notice | Rights workflow, notice | Appoint grievance officer |
| 9 | Data minimisation | Pseudonymous IDs; no Aadhaar, OTPs or ABDM credentials stored; admins see aggregates only; caregivers see only granted scopes | Throughout | Review data fields |
| 10 | Purpose limitation | Purposes gate features (e.g. home monitoring, caregiver sharing, research export) | Consent checks in API | — |
| 11 | Role-based access | Server-side RBAC + row-level access + tenant isolation | `core/rbac.py`, `services/access.py` | Approve role matrix |
| 12 | Encryption | Field-level encryption of identifiers; TLS required in deployment; encrypted DB storage in production | `core/security.py`; deployment | Key management |
| 13 | Secure authentication | PBKDF2 hashing, lockout, password policy, reset codes | `routers/auth.py` | MFA/SSO (roadmap) |
| 14 | Session timeout | 30-min idle, 10-h absolute; visible session timer | `api/deps.py` | Set local policy |
| 15 | Access logging | Every record access with basis, denials, exports | `audit_log` | Periodic access review |
| 16 | Audit trail | Append-only, hash-chained, DB triggers, verify endpoint | `services/audit.py`, migration 0002 | Off-site log retention |
| 17 | Breach response | Incident register with 72-h detailed-report countdown, steps (assess, contain, intimate Board, notify principals, detailed report, close) and timeline | Privacy desk → Breach response | Incident-response plan; CERT-In reporting |
| 18 | Retention & deletion | Tenant retention policy object; closed-episode lifecycle; demo reset | `tenants.retention_policy` | Define periods; scheduled purge job (roadmap) |
| 19 | Processor agreements | Template obligations listed in §6 | This document | Execute DPA with vendor and hosting provider |
| 20 | Backup & recovery | PostgreSQL PITR + tested restores (deployment roadmap); demo: copy `instance/` | `docs/ROADMAP_DEPLOYMENT.md` | Operate backups |

## 4. Lawful basis
RECOVER AI does **not** assume that all clinical processing relies on consent. The in-hospital clinical-care purpose is labelled *“to be determined by legal review”* and is displayed for transparency but not toggleable. Whether processing for treatment rests on consent, on a legitimate use under Section 7 of the Act (for example a medical emergency) or on another basis, and which exemptions apply to clinical establishments under the Rules, is for the hospital's counsel to decide. Optional purposes (home monitoring app, caregiver sharing, ABDM sharing, de-identified research, reminders) are consent-based in this build.

## 5. Children and guardians
- Patients under 18 have a paediatric profile; consent for a child can only be given by a **verified parent or lawful guardian** (API refuses self-consent for minors).
- Guardian links record relationship, verification method, verifier and time. Verification is done by the hospital (Privacy desk → Guardian verification); unverified guardians lose consent authority immediately (tested).
- Guardians can report observations at the bedside and at home, see scoped recovery information and manage consents; they do not get the full medical record.
- Communication in the app is age-appropriate for parents (FACES/FLACC pain tools, plain language).
- Legal review must confirm the verifiable-consent method and any applicable exemptions for healthcare provision.

## 6. Processor governance (minimum DPA terms)
Processing only on documented instructions; confidentiality of personnel; security safeguards equivalent to §3; sub-processor approval; breach notification to the hospital without delay (to enable the 72-hour Board report and CERT-In reporting); assistance with rights requests; deletion/return at contract end; audit rights; data localisation and transfer terms as required by law and ABDM policy.

## 7. Consent management interface (what the patient sees)
*Privacy → Consent & data sharing* lists each purpose with plain-language description (EN/HI), data categories, lawful basis, active status and since-when; *People who can help me* lists caregivers with exact scopes and a revoke button; *ABDM record-sharing requests* lists each request with purpose, record types, date range and approve/deny/revoke; *My data rights* offers download and requests.
