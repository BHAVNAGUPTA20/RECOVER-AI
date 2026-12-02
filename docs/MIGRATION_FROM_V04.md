# From prototype v0.4 to RECOVER AI 1.0

## What was inspected
The v0.4 package contained `app.py` (303 lines, Streamlit), `requirements.txt`, `README.md` and `.gitignore`. `app.py` defined three SQLite tables (`patients`, `observations`, `passport`), four synthetic patients, six observations, transparent adult demo thresholds, a first-vs-last trend check, a check-in form, a passport form, a patient registry and an “Evaluation” page.

## What was kept
- The **safety stance and wording** (not a medical device; no safety claims; paediatric patients exempt from adult thresholds) — extended throughout the product.
- The **illustrative adult thresholds** (HR ≥ 120, SBP < 90, SpO₂ < 92, RR ≥ 25, T ≥ 38.0, pain ≥ 8) — now rule set `ADULT-REVIEW v1`, versioned and governed.
- The **trend deltas** (HR +20, SpO₂ −3, T +1.0, pain +3) — now windowed, with consistency and supporting points.
- The **Recovery Passport** concept, synthetic patient identifiers (`RA-1001…`) and the navy/teal visual language.
- The original file, unchanged, at `legacy/app_v04.py` (and its README at `legacy/README_v04.md`).

## Defects and weaknesses found in v0.4
1. **The seed crashes on a fresh install.** Each observation tuple in `seed()` has 17 values for a 16-column `INSERT`, so on a machine without an existing `recover_ai_demo.sqlite3` the app raises `sqlite3.ProgrammingError` at start-up. (Verified by test `test_v04_original_seed_is_broken`.)
2. **The “Evaluation” page did not test anything.** Its “Observed prompt” column was hard-coded to equal the expected value, so “4/4 PASS” was always displayed. 1.0 replaces it with 58 executed tests.
3. Trends compared only the first and last observation, regardless of time window.
4. No authentication, authorisation, audit or tenant separation; any user could see and edit every record.
5. Missing values were rendered as “Not reported” or treated as false (e.g. unchecked mobility = not mobilising), blurring absent and negative data.
6. Mobility and intake were yes/no; check-ins had no source attribution beyond a free label; there was no observation schedule, so overdue assessments could not be detected.
7. Everything lived in one file with database access in the UI layer.

## Importing a v0.4 database
```powershell
python app.py --import-legacy C:\path\to\recover_ai_demo.sqlite3
```
- The file is opened **read-only** and is never modified.
- Patients are imported into the demo tenant with IDs prefixed `V04-` (e.g. `V04-RA-1001`), labelled synthetic, with an encounter per patient mapped to the closest pathway.
- Observations are imported with source `legacy_import`; v0.4 yes/no mobility/intake values become “independent/adequate” when yes and **not recorded** when no (v0.4 could not distinguish “no” from “not assessed”).
- Passport events are imported as-is.
- Re-running is safe: existing patients are skipped.

## Database migrations from now on
The schema is managed by Alembic (`migrations/`). `python app.py` applies pending migrations automatically; `python app.py --migrate-only` applies them without starting. Never edit the database by hand; create new revisions with `alembic revision --autogenerate`.
