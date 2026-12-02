# RECOVER AI — API reference

Interactive documentation: **`/api/docs`** (Swagger UI) and **`/api/redoc`** on a running instance. Machine-readable spec: [`openapi.json`](openapi.json).

## Conventions

- **Authentication.** Browser: `POST /api/auth/login` sets an httpOnly, `SameSite=Strict` session cookie; state-changing cookie requests must send `X-Requested-With: recover` (CSRF defence). API clients: send header `X-Client: api` at login to receive a bearer token, then `Authorization: Bearer <token>`.
- **Authorisation.** Every endpoint checks role permissions (`core/rbac.py`) and, for patient data, row-level access (`services/access.py`). Cross-tenant identifiers return **404**; same-tenant clinicians outside the care relationship receive **403** with `break_glass_available: true`.
- **Errors.** `401` unauthenticated / session expired, `403` forbidden (audited), `404` not found or not visible, `409` workflow state conflict, `422` validation.
- **Time.** All timestamps are UTC ISO-8601 (naive; append `Z`).
- **Idempotency.** HMIS imports accept `idempotency_key`; engine-generated tasks use deterministic `source_key`s.

## auth

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/auth/demo-accounts` | Demo Accounts |
| `GET` | `/api/auth/demo-outbox` | Demo Outbox |
| `POST` | `/api/auth/login` | Login |
| `POST` | `/api/auth/logout` | Logout |
| `GET` | `/api/auth/me` | Me |
| `POST` | `/api/auth/password/change` | Change Password |
| `POST` | `/api/auth/password/reset` | Reset Password |
| `POST` | `/api/auth/password/reset-request` | Reset Request |

## clinical

| Method | Path | Operation |
|---|---|---|
| `PUT` | `/api/encounters/{eid}/careplan` | Careplan |
| `PUT` | `/api/encounters/{eid}/discharge` | Prepare Discharge |
| `POST` | `/api/encounters/{eid}/discharge/approve` | Approve Discharge |
| `POST` | `/api/encounters/{eid}/escalate` | Escalate |
| `POST` | `/api/encounters/{eid}/handovers` | Create Handover |
| `POST` | `/api/encounters/{eid}/handovers/draft` | Handover Draft |
| `POST` | `/api/encounters/{eid}/investigations` | Add Inv |
| `POST` | `/api/encounters/{eid}/milestones` | Milestone |
| `POST` | `/api/encounters/{eid}/notes` | Add Note |
| `POST` | `/api/encounters/{eid}/observations` | Add Observation |
| `POST` | `/api/encounters/{eid}/outcomes` | Add Outcome |
| `GET` | `/api/encounters/{eid}/record` | Record |
| `GET` | `/api/encounters/{eid}/summary` | Summary |
| `POST` | `/api/encounters/{eid}/transfer` | Transfer |
| `POST` | `/api/handovers/{hid}/receive` | Receive Handover |
| `PATCH` | `/api/investigations/{iid}` | Upd Inv |
| `POST` | `/api/notes/{nid}/countersign` | Countersign |
| `POST` | `/api/notes/{nid}/sign` | Sign Note |
| `POST` | `/api/observations/{oid}/amend` | Amend Observation |
| `GET` | `/api/patients/search` | Search |
| `POST` | `/api/patients/{pid}/break-glass` | Break Glass |
| `GET` | `/api/patients/{pid}/current-encounter` | Current Enc |
| `GET` | `/api/tasks` | Tasks |
| `POST` | `/api/tasks/{tid}/acknowledge` | Ack Task |
| `POST` | `/api/tasks/{tid}/complete` | Complete Task |
| `GET` | `/api/wards` | Wards |
| `GET` | `/api/worklist` | Worklist |

## clinical governance

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/governance/pathways` | List Pathways |
| `POST` | `/api/governance/pathways` | Propose Pathway |
| `POST` | `/api/governance/pathways/{pid}/decision` | Decide Pathway |
| `GET` | `/api/governance/rulesets` | List Rulesets |
| `POST` | `/api/governance/rulesets` | Propose Ruleset |
| `POST` | `/api/governance/rulesets/{rid}/decision` | Decide Ruleset |

## hospital administration

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/admin/analytics/operational` | Ops |
| `GET` | `/api/admin/audit` | Audit List |
| `GET` | `/api/admin/audit/verify` | Audit Verify |
| `GET` | `/api/admin/breaches` | Breaches |
| `POST` | `/api/admin/breaches` | New Breach |
| `POST` | `/api/admin/breaches/{bid}/step` | Breach Step |
| `GET` | `/api/admin/break-glass` | Bg List |
| `POST` | `/api/admin/break-glass/{gid}/review` | Bg Review |
| `POST` | `/api/admin/departments` | Add Department |
| `GET` | `/api/admin/guardian-verifications` | Guardian List |
| `POST` | `/api/admin/guardian-verifications/{lid}/verify` | Guardian Verify |
| `GET` | `/api/admin/organisation` | Org |
| `PUT` | `/api/admin/organisation` | Update Org |
| `GET` | `/api/admin/permission-matrix` | Matrix |
| `GET` | `/api/admin/rights-requests` | Rights |
| `POST` | `/api/admin/rights-requests/{rid}` | Handle Rights |
| `GET` | `/api/admin/users` | Users |
| `POST` | `/api/admin/users` | Create User |
| `POST` | `/api/admin/users/{uid}/deactivate` | Deactivate |
| `POST` | `/api/admin/users/{uid}/reactivate` | Reactivate |
| `POST` | `/api/admin/users/{uid}/reset-password` | Admin Reset |
| `PUT` | `/api/admin/users/{uid}/wards` | Set Wards |
| `POST` | `/api/admin/wards` | Add Ward |

## interoperability

| Method | Path | Operation |
|---|---|---|
| `POST` | `/api/integrations/abdm/consent-requests/{cid}/transfer` | Transfer |
| `POST` | `/api/integrations/abdm/encounters/{eid}/link-care-context` | Link Cc |
| `POST` | `/api/integrations/abdm/patients/{pid}/abha/request-otp` | Abha Otp |
| `POST` | `/api/integrations/abdm/patients/{pid}/abha/verify` | Abha Verify |
| `POST` | `/api/integrations/abdm/patients/{pid}/consent-requests` | Consent Request |
| `GET` | `/api/integrations/abdm/patients/{pid}/consent-requests` | Consent Requests |
| `GET` | `/api/integrations/fhir/encounters/{eid}` | Fhir Export |
| `POST` | `/api/integrations/hmis/import` | Hmis Import |
| `GET` | `/api/integrations/status` | Status |

## ops

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/health` | Health |

## patient & caregiver

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/caregiver/patients` | Cg Patients |
| `POST` | `/api/caregiver/patients/{pid}/checkin` | Cg Checkin |
| `GET` | `/api/caregiver/patients/{pid}/consents` | Cg Consents |
| `POST` | `/api/caregiver/patients/{pid}/consents` | Cg Give |
| `POST` | `/api/caregiver/patients/{pid}/consents/{cid}/withdraw` | Cg Withdraw |
| `GET` | `/api/caregiver/patients/{pid}/recovery` | Cg Recovery |
| `GET` | `/api/me/abdm/consent-requests` | My Abdm Requests |
| `POST` | `/api/me/abdm/consent-requests/{rid}/decide` | Decide |
| `GET` | `/api/me/caregivers` | My Caregivers |
| `POST` | `/api/me/caregivers` | Grant Caregiver |
| `POST` | `/api/me/caregivers/{lid}/revoke` | Revoke Caregiver |
| `POST` | `/api/me/checkin` | My Checkin |
| `GET` | `/api/me/consents` | My Consents |
| `POST` | `/api/me/consents` | My Give |
| `POST` | `/api/me/consents/{cid}/withdraw` | My Withdraw |
| `GET` | `/api/me/data-export` | My Export |
| `PUT` | `/api/me/language` | Set Lang |
| `GET` | `/api/me/privacy-notice` | Privacy Notice |
| `GET` | `/api/me/recovery` | My Recovery |
| `GET` | `/api/me/rights-requests` | My Rights |
| `POST` | `/api/me/rights-requests` | New Rights |

## platform administration

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/sysadmin/tenants` | Tenants |
| `POST` | `/api/sysadmin/tenants` | Create Tenant |

## quality & research

| Method | Path | Operation |
|---|---|---|
| `GET` | `/api/quality/export.csv` | Export |
| `GET` | `/api/quality/metrics` | Metrics |

## Example (API client)

```bash
TOKEN=$(curl -s -X POST localhost:8000/api/auth/login -H "Content-Type: application/json" -H "X-Client: api" \
  -d '{"username":"resident.rohan","password":"Recover@Demo2026"}' | python -c "import sys,json;print(json.load(sys.stdin)['token'])")
curl -s localhost:8000/api/worklist -H "Authorization: Bearer $TOKEN"
```
