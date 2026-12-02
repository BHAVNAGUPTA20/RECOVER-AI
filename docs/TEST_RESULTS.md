# Test results

Executed on 2 December 2026 in the build environment (Linux, Python 3.13, SQLite; Chrome headless for UI tests). **Every result below was produced by actually running the tests**; nothing is asserted without execution.

| Check | Command | Result |
|---|---|---|
| Python syntax | `python -m compileall recover_ai app.py scripts migrations tests` | ✅ no errors |
| Static analysis | `python -m pyflakes recover_ai app.py scripts` | ✅ clean |
| Frontend production build | `npm run build` | ✅ built |
| Backend unit + integration tests | `python -m pytest` | ✅ **52 passed**, 0 failed |
| UI workflow tests | `python -m pytest -m e2e tests/e2e` | ✅ **6 passed**, 0 failed |
| Clean-environment install | fresh venv + `pip install -r requirements.txt` + migrate + seed | ✅ succeeded (seed with production hashing 1.4 s) |

## Coverage of the requested test categories

| Requested category | Tests |
|---|---|
| Python syntax checks | compileall, pyflakes |
| Unit tests | `test_engine.py` (9), adapters in `test_interop.py` |
| Integration tests | `test_journey.py` (all 20 steps), `test_privacy_consent.py`, `test_interop.py` |
| Database tests | migrations vs models, append-only triggers, hash-chain tamper detection, legacy import |
| Role-permission tests | nurse ✗ consultant functions, resident ✗ discharge approval/governance, admin/quality ✗ clinical records, two-person rule |
| Patient isolation | patient ✗ other patient, caregiver scope limits, identifier knowledge ≠ access, break-glass |
| Tenant isolation | other hospital → 404 on records, break-glass, users, analytics |
| Clinical rule tests | Cases 1–6, stale values, no aggregate score, no active rule set |
| Paediatric guardrail | adult thresholds never applied; draft ignored; approved band applied; guardian consent |
| Consent workflow | record fields, withdrawal effects, child consent, rights, breach, ABDM consent |
| FHIR mapping | R4B structural validation, LOINC codes, NRCeS profiles, reference resolution |
| ABDM mock integration | lifecycle never claims connection, ABHA OTP, HPR, HIE-CM consent gating, transfer |
| UI workflow tests | nurse assessment, resident review/sign, route guards, patient check-in, consultant/governance/integrations, admin/audit/quality |
| Database migration tests | upgrade → compare to models (no diff) → downgrade → upgrade; v0.4 import |

## Individual results

| Category | Test | Result |
|---|---|---|
| Audit, database & migration, analytics, governance, OpenAPI | `test_audit_chain_and_append_only` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_hash_chain_detects_tampering` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_migrations_match_models_and_roundtrip` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_legacy_v04_database_import` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_v04_original_seed_is_broken` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_operational_and_quality_analytics` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_deidentified_export` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_governance_two_person_rule` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_background_sweep_runs` | ✅ passed |
| Audit, database & migration, analytics, governance, OpenAPI | `test_openapi_documents_all_routers` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_case1_stable_has_no_prompts_and_never_declares_safety` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_case2_trends_explained_with_timestamps_and_no_diagnosis` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_case3_functional_delay_with_normal_vitals` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_case4_post_discharge_red_flags_route_urgently` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_case5_paediatric_never_uses_adult_thresholds` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_case6_missing_data_is_never_normal` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_stale_value_is_labelled` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_no_aggregate_score_in_output` | ✅ passed |
| Clinical rules (engine) & paediatric guardrail | `test_no_active_adult_ruleset_disables_physiological_prompts` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_generic_bundle_is_valid_fhir_with_loinc` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_abdm_document_bundle_profiles_and_references` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_fhir_export_permissions` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_abdm_status_never_claims_connection` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_mock_abha_and_hpr` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_retry_policy_and_terminology` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_hmis_import_idempotent_duplicate_and_retry` | ✅ passed |
| FHIR mapping, ABDM mock, HMIS import | `test_hmis_import_rejects_invalid_bundle` | ✅ passed |
| Integration — 20-step definition-of-done journey | `test_definition_of_done_journey` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_consent_record_contains_required_fields` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_withdrawing_caregiver_sharing_revokes_links` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_withdrawing_remote_monitoring_blocks_checkins` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_child_consent_requires_verified_guardian` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_caregiver_bedside_report_for_child` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_rights_requests_and_data_export` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_breach_workflow_tracks_72_hours` | ✅ passed |
| Consent, rights, guardian, breach, ABDM consent | `test_abdm_consent_denied_blocks_transfer` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_password_hashing_and_policy` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_login_failure_is_generic_and_audited` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_lockout_after_repeated_failures` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_unauthenticated_requests_rejected` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_cookie_session_requires_csrf_header_and_logout_revokes` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_idle_session_timeout` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_nurse_cannot_use_consultant_functions` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_resident_cannot_approve_discharge_or_change_rules` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_admin_and_quality_have_no_clinical_record_access` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_patient_cannot_access_another_patients_record` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_caregiver_scope_and_no_clinical_notes` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_knowing_identifier_is_not_enough_for_clinicians` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_break_glass_is_time_limited_justified_and_audited` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_other_tenant_cannot_access_data` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_deactivation_revokes_sessions` | ✅ passed |
| Authentication, role permissions, patient & tenant isolation | `test_password_reset_flow` | ✅ passed |
| UI workflow (Playwright, headless Chrome) | `test_nurse_quick_assessment_routes_prompts` | ✅ passed |
| UI workflow (Playwright, headless Chrome) | `test_resident_review_separates_facts_from_synthesis_and_signs` | ✅ passed |
| UI workflow (Playwright, headless Chrome) | `test_nurse_cannot_reach_admin_or_other_ward` | ✅ passed |
| UI workflow (Playwright, headless Chrome) | `test_patient_home_checkin_routes_to_team_without_reassurance` | ✅ passed |
| UI workflow (Playwright, headless Chrome) | `test_consultant_sees_post_discharge_concerns_and_governance` | ✅ passed |
| UI workflow (Playwright, headless Chrome) | `test_admin_quality_and_audit_pages` | ✅ passed |

## Not tested in this environment
- PostgreSQL (the schema and migrations are dialect-neutral SQLAlchemy/Alembic and the audit trigger has a PostgreSQL branch, but no PostgreSQL server was available here). Run `docker compose up` and the test suite against PostgreSQL before staging.
- Windows execution (the code avoids platform-specific APIs and the launcher scripts are standard batch files, but they were not run on Windows here).
- Real ABDM sandbox, real HMIS, real LLM providers (not available / intentionally disabled).
- Load, penetration and accessibility audits (see deployment roadmap).
- **Clinical validity.** Passing software tests demonstrates that the rules behave as specified, not that they are clinically accurate or beneficial.
