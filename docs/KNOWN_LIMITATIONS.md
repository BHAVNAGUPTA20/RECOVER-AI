# Known limitations (honest list)

## Clinical
- All thresholds, trend deltas, observation intervals, milestone timings and red-flag lists are **illustrative demo values**, not clinically validated and not locally approved. No sensitivity, specificity, lead time or outcome benefit is known or claimed.
- No paediatric physiological rules are active (by design) until a hospital enters and approves age-banded reference ranges.
- Pain tools are recorded as 0–10 scores with a tool label; tool-specific scoring sheets (e.g. FLACC sub-items) are not captured.
- Medications, fluid balance totals, laboratory values, early-warning scores used locally, drains/devices beyond simple outputs, and anaesthesia records are not modelled in depth.
- Patient education and Hindi translations are illustrative and need clinical and professional-translation review.
- The engine evaluates on demand and in a periodic sweep (default 2 min); it is not a real-time monitoring or alarm system and must not be used as one.

## Technical
- Tested on SQLite only in this environment; PostgreSQL support is designed and configured (driver, compose file, triggers) but not yet executed.
- Single-process background jobs; multi-instance deployments need one dedicated worker or a queue (Celery/RQ).
- No MFA/SSO yet; no email/SMS/WhatsApp gateway (demo outbox only); no push notifications for urgent tasks.
- Field-level encryption covers display label and phone only; full at-rest encryption depends on the database/storage layer.
- Audit hash chain is per database; no external anchoring yet.
- FHIR validation is structural (R4B models), not full profile validation against the NRCeS IG package.
- The frontend is a single bundle (~740 kB, ~210 kB gzipped); code-splitting and an offline-capable PWA for the patient app are future work.
- Accessibility: semantic roles, focus styles and colour contrast were considered but no formal WCAG 2.1 AA audit has been performed.
- Retention and deletion policies are recorded per tenant but automated purge jobs are not implemented.
- Breach workflow step notes use a simple browser prompt dialog.

## Integrations
- ABDM: mock only; sandbox adapters intentionally refuse to run until onboarding; no Fidelius encryption, gateway callbacks or PHR app integration.
- HMIS/LIS/monitoring: synthetic mock systems; no HL7 v2 interface; no real terminology server.
- LLM providers are optional and untested against live APIs in this environment.

## Legal and governance
- Privacy notice, purposes and lawful bases are templates pending institutional legal review; implementing features is not legal compliance.
- No DPIA, clinical safety case (e.g. DCB0129/0160-style) or regulatory classification assessment (e.g. CDSCO Software as a Medical Device) has been performed yet.
