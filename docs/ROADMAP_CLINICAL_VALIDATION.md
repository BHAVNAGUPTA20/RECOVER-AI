# Clinical validation roadmap

Software tests show that rules behave as written. They do **not** show that the rules are clinically accurate, timely or beneficial. RECOVER AI should progress through the following stages, each with predefined exit criteria and ethics approval where research is involved.

## Stage 1 — Content validation (pre-deployment)
- Expert panel (anaesthesia, surgery, nursing, paediatrics, physiotherapy, nutrition, patients) reviews every pathway and rule; modified Delphi for milestone timings and red-flag lists; alignment with local protocols and national/international guidance.
- Paediatric age-banded reference ranges selected and approved locally before any paediatric physiological rule is activated.
- Usability (think-aloud, SUS) with each role; patient-facing language tested for readability in English and Hindi.
- Output: approved rule-set and pathway versions in the governance module.

## Stage 2 — Silent (shadow) evaluation
- Run the engine on real, de-identified recovery data **without showing prompts to clinicians**, under institutional ethics approval.
- Prespecified reference standard (e.g. adjudicated deterioration requiring escalation, unplanned ICU, readmission, complications using standard definitions).
- Report per-rule sensitivity, positive predictive value, lead time, alert burden per patient-day, and missing-data rates, with confidence intervals; examine subgroups (age, specialty, paediatric).
- Recalibrate thresholds through governance; document every change.

## Stage 3 — Pilot implementation study
- One or two wards, stepped introduction; process measures (assessment timeliness, time to review, check-in completion), balancing measures (alert fatigue, workload, nurse time), safety monitoring with a clinical safety officer and incident review.
- Qualitative evaluation with staff, patients and caregivers.

## Stage 4 — Effectiveness evaluation
- Cluster-randomised stepped-wedge or controlled interrupted time series across wards/hospitals.
- Outcomes: escalation timeliness, rescue, unplanned ICU transfer, readmission, length of stay, patient-reported recovery (validated instruments licensed appropriately), equity across groups.
- Reporting per relevant guidelines (e.g. TRIPOD+AI for any predictive component, DECIDE-AI for early-stage clinical evaluation, CONSORT-AI / SPIRIT-AI for trials).

## Stage 5 — Post-deployment surveillance
- Continuous monitoring of alert burden, override and response patterns, data completeness, drift after pathway or population changes; periodic governance re-approval; incident reporting loop.

## Regulatory
Assess whether the deployed configuration constitutes Software as a Medical Device under applicable Indian regulation (CDSCO / Medical Devices Rules) and international frameworks before claims about clinical decision support are made.
