# RECOVER AI — Product Prototype 0.4

A redesigned Streamlit prototype for postoperative recovery tracking from PACU to ward to home.

## Run on Windows PowerShell
```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
streamlit run app.py
```

## Features
- Premium clinician workspace with patient selector and recovery overview
- Synthetic adult and paediatric patient profiles
- Vital-sign and symptom check-in
- Longitudinal recovery chart
- Transparent demonstration review prompts
- Recovery Passport event timeline
- Patient registry and pathway labels
- Synthetic software evaluation view
- Local SQLite persistence for demo records

## Safety and limitations
This is a software prototype using synthetic data only. Do not enter identifiable or real patient information. It is not validated clinical decision support, a medical device, a diagnostic or predictive model, a treatment recommendation, or a discharge tool. Adult numerical rules are illustrative only; adult thresholds are not applied to paediatric patients. No prototype prompt must replace local monitoring or escalation protocols.

## Current technical limitations
No authentication, authorisation, encryption, audit-grade logging, secure deployment, patient identity verification, FHIR integration, notification service, validated clinical score, or clinical outcome validation.
