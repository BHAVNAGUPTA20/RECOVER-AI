# ABDM integration architecture

> **Status in this build: MOCK MODE (DEMO).** No ABDM system is contacted. The integration-status screen derives its stage from configuration and recorded evidence and never displays “connected” without a verified gateway session. Production ABDM integration requires sandbox onboarding, passing the milestone test cases, security audit and NHA approval.

## 1. Principles implemented
- ABHA is **optional**; all clinical functionality works without it. The hospital MRN remains the primary identifier; ABHA is an additional, verified identifier.
- Only the ABHA address and a masked ABHA number are stored. No Aadhaar numbers, OTPs or ABDM credentials are stored.
- Health-information exchange happens **only** against a granted, unexpired consent artefact from the consent manager (HIE-CM); RECOVER AI never bypasses it. Transfers without a valid artefact are rejected and audited (tested).
- Sandbox and production use **separate** environment variables (`RECOVER_ABDM_SANDBOX_*`, `RECOVER_ABDM_PROD_*`).
- Every ABDM action is audited and logged in the exchange log with an idempotency key and payload digest.

## 2. Modules (`recover_ai/integrations/abdm/`)

| File | Responsibility | Mock | Sandbox |
|---|---|---|---|
| `sandbox_config.py` | Environment config, redaction, **evidence-based lifecycle** (mock → sandbox config pending → sandbox connected → integration testing → certification pending → production enabled) | ✓ | ✓ |
| `abha_adapter.py` | ABHA address verification and linking (OTP flow) | Accepts `*@sbx` addresses, OTP `123456` | Refuses until configured; endpoints to be implemented against current ABDM V3 docs |
| `hiecm_adapter.py` | Consent requests (HIU), decisions, artefact validity | In-process consent manager; patient decides in RECOVER AI app | Decisions come only from gateway callbacks; local decisions refused |
| `mock_abdm_service.py` | HIP flows: care-context linking, consent-gated health-information transfer | ✓ (encryption step marked SIMULATED) | Replace with gateway callbacks + Fidelius (ECDH) encryption |
| `fhir_adapter.py` | Applies NRCeS ABDM FHIR IG profiles; DischargeSummaryRecord document bundle | ✓ (local, no network) | Same |
| `hpr_adapter.py` | Healthcare Professional Registry verification | `DEMO-HPR-…` IDs | Not enabled |
| `hfr_adapter.py` | Health Facility Registry linkage | `DEMO-HFR-…` IDs | Not enabled |

## 3. Demonstrated mock flows (UI and tests)
1. **M1-style — ABHA link:** clinician (resident/consultant) → *FHIR / ABDM* tab → verify `demo.xxx@sbx` → OTP `123456` → ABHA linked (mode recorded as mock).
2. **M2-style — HIP:** link the surgical episode as a care context.
3. **M3-style / HIE-CM:** raise an HIU consent request (purpose CAREMGT, HI type DischargeSummary) → the **patient** approves/denies/revokes in *Privacy → ABDM record-sharing requests* → the HIP transfer produces a FHIR **document Bundle** (DischargeSummaryRecord) only when the artefact is GRANTED and unexpired.

## 4. Activation steps (sandbox → production)
1. Obtain **HFR** registration for the facility and **HPR** IDs for clinicians.
2. Register on the ABDM sandbox as an integrator; obtain client ID/secret; register HIP (and HIU if required) IDs and bridge/callback URLs (HTTPS, publicly reachable).
3. Set `RECOVER_ABDM_MODE=sandbox` and the `RECOVER_ABDM_SANDBOX_*` variables; status moves to *Sandbox configuration pending*.
4. Implement the sandbox adapters (`SandboxAbhaAdapter`, `GatewayHieCm`, gateway callback router, Fidelius encryption) against the **current** ABDM V3 API documentation; add a connectivity check that records `gateway_session_verified_at` in `integration_configs.details` → *Sandbox connected*.
5. Execute the milestone functional test cases: **M1** (ABHA creation/verification/linking, scan-and-share as applicable), **M2** (HIP: discovery, care-context linking, consent artefact handling, data push), **M3** (HIU: consent requests, data pull/decrypt). Record approvals in `integration_configs.milestones` → *Integration testing* → *Certification pending*.
6. Complete the security audit (WASA / safe-to-host by an empanelled auditor) and obtain NHA functional approval; record evidence in `integration_configs.details.certification`.
7. Receive production credentials; set `RECOVER_ABDM_PROD_*` and `RECOVER_ABDM_MODE=production`. Without certification evidence the status stays at *Certification pending* and live calls remain disabled.
8. Validate FHIR payloads with the official IG validator for the IG version in force (the build currently targets NRCeS IG profiles by canonical URL and performs structural R4 validation only).

## 5. HMIS / EMR integration
Certified ABDM-enabled HMIS products can act as HIP for the hospital; RECOVER AI can then consume data through the hospital's HMIS (FHIR import adapter, `integrations/ehr/`) instead of becoming a separate HIP — a deployment decision for each hospital. The adapter layer supports authentication, terminology mapping (local codes → LOINC), structural validation, duplicate detection by MRN, retry with exponential back-off, idempotency keys and provenance (exchange log + audit), demonstrated with a synthetic HMIS.
