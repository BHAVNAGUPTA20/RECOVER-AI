# FHIR R4 mapping

Generic mapping: `recover_ai/interop/fhir_mapper.py`. ABDM profiles: `recover_ai/integrations/abdm/fhir_adapter.py`. Bundles use RFC 4122 `urn:uuid:` full URLs, and every internal reference resolves inside the bundle (tested). Structural validation uses the `fhir.resources` R4B models (R4B is structurally close to R4 4.0.1 for these resources); profile conformance must be checked with the official NRCeS IG validator before certification.

| RECOVER AI | FHIR resource | Key mapping |
|---|---|---|
| Patient | `Patient` | MRN identifier (`type` MR); ABHA address identifier when linked; `meta.tag` = data origin (synthetic/real) |
| Tenant (hospital) | `Organization` | Tenant code; HFR ID when linked |
| Clinician | `Practitioner` | Staff username; HPR ID when verified |
| Surgical recovery episode | `Encounter` | class IMP (PACU/ward) or HH (home); period; ward location; serviceProvider |
| Procedure | `Procedure` | code.text; performedDateTime; anaesthesia as note |
| Vital signs | `Observation` (vital-signs) | LOINC: HR 8867-4, RR 9279-1, SpO₂ 59408-5, temperature 8310-5, BP panel 85354-9 with SBP 8480-6 / DBP 8462-4 components; UCUM units |
| Pain | `Observation` (survey) | LOINC 72514-3 (0–10); tool noted when FLACC/FACES |
| Mobility / intake / PONV | `Observation` (survey) | RECOVER AI ordinal scales (code.text) — local codes pending terminology governance |
| Recovery pathway | `CarePlan` | Pathway name, governance status, milestone activities |
| Care team | `CareTeam` | Participants by role |
| SBAR handover | `DocumentReference` | Base64 plain-text SBAR |
| Data provenance | `Provenance` | Target observations, recorded time, agent |
| Discharge summary (ABDM) | `Composition` + document `Bundle` | Profile `DischargeSummaryRecord`, SNOMED CT 373942005; sections for procedures, vital signs, care plan, clinical summary |
| Exchange / access events | `AuditEvent` (planned) | Currently in `audit_log`; FHIR AuditEvent export on the roadmap |
| Conditions, medications, diagnostic reports | `Condition`, `MedicationRequest`/`MedicationStatement`, `DiagnosticReport` | Not captured in this MVP; investigations tracked locally; mapping planned with the HMIS integration |

## Examples (synthetic)
- [`fhir-examples/case2_encounter_collection_bundle.json`](fhir-examples/case2_encounter_collection_bundle.json) — Case 2 full episode (collection Bundle).
- [`fhir-examples/case4_abdm_discharge_summary_document.json`](fhir-examples/case4_abdm_discharge_summary_document.json) — Case 4 ABDM DischargeSummaryRecord document Bundle with NRCeS profiles.
- [`fhir-examples/inbound_synthetic_hmis_episode.json`](fhir-examples/inbound_synthetic_hmis_episode.json) — inbound Bundle from the synthetic HMIS using local codes (mapped to LOINC on import).

## API
- `GET /api/integrations/fhir/encounters/{id}` — generic collection bundle.
- `GET /api/integrations/fhir/encounters/{id}?profile=abdm` — ABDM discharge-summary document bundle.
- `POST /api/integrations/hmis/import` — fetch + validate + map + deduplicate + import a synthetic HMIS episode (idempotent).
