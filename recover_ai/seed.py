"""Synthetic demonstration environment.

EVERYTHING created here is FICTIONAL: hospitals, staff, patients, credentials and
clinical values. Timestamps are generated relative to the moment of seeding so
due/overdue logic is meaningful during a demo (re-seed with
``python app.py --reset-demo`` to refresh the clock).
"""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from .content.pathways import PATHWAYS
from .content.rulesets import ADULT_DEMO_RULES, PAEDIATRIC_DRAFT
from .core.security import hash_password
from .models import (AbdmConsentRequest, Appointment, BreachIncident, BreakGlassAccess, CareTeamMember, CaregiverLink,
                     ClinicalNote, ClinicalOutcome, ConsentRecord, DataRightsRequest, Department, DischargeRecord, Encounter,
                     IntegrationConfig, MilestoneRecord, Observation, PassportEvent, Pathway, Patient, PrivacyNotice,
                     ProcessingPurpose, RuleSet, Tenant, User, Ward, WardAssignment, utcnow)
from .services import audit

DEMO_PASSWORD = "Recover@Demo2026"

DEMO_ACCOUNTS = [
    {"username": "nurse.asha", "role": "nurse", "who": "Sr. Asha Rawat (fictional) — Surgical Ward A + PACU", "start": "Nursing command centre, 12-patient ward"},
    {"username": "nurse.deepa", "role": "nurse", "who": "Sr. Deepa Negi (fictional) — Ortho, Paediatric & Cardiac wards", "start": "Case 3 and Case 5 (paediatric)"},
    {"username": "resident.rohan", "role": "resident", "who": "Dr Rohan Mehta (fictional) — General / Oncology / OBG resident", "start": "Clinical review queue, Case 2"},
    {"username": "resident.sana", "role": "resident", "who": "Dr Sana Qureshi (fictional) — Ortho / Paeds / Cardiac resident", "start": "Case 3 functional delay"},
    {"username": "consultant.meera", "role": "consultant", "who": "Dr Meera Sharma (fictional) — Consultant, governance lead", "start": "Census, review queue, discharge sign-off"},
    {"username": "consultant.arjun", "role": "consultant", "who": "Dr Arjun Bisht (fictional) — Consultant, governance lead", "start": "Orthopaedic / paediatric census"},
    {"username": "patient.anita", "role": "patient", "who": "Synthetic patient (Ward A, ready for discharge journey)", "start": "Recovery companion"},
    {"username": "patient.vikram", "role": "patient", "who": "Synthetic patient (Case 4, recovering at home)", "start": "Recovery companion, ABDM consent"},
    {"username": "caregiver.priya", "role": "caregiver", "who": "Caregiver of Case 4 (limited scopes)", "start": "Caregiver checklist"},
    {"username": "guardian.neha", "role": "caregiver", "who": "Verified guardian of Case 5 (7-year-old)", "start": "Caregiver-reported observations, guardian consent"},
    {"username": "admin.kapoor", "role": "hospital_admin", "who": "Hospital administrator (fictional)", "start": "Operations, users, privacy desk"},
    {"username": "quality.iyer", "role": "quality_officer", "who": "Quality & research officer (fictional)", "start": "Outcomes, cohorts, de-identified export"},
    {"username": "sysadmin", "role": "system_admin", "who": "Platform administrator", "start": "Tenants, integrations, audit chain"},
    {"username": "admin.coastal", "role": "hospital_admin", "who": "Administrator of a SECOND fictional hospital", "start": "Tenant isolation demo"},
    {"username": "nurse.coastal", "role": "nurse", "who": "Nurse at the SECOND fictional hospital", "start": "Tenant isolation demo"},
]

PURPOSES = [
    ("clinical_care", "Postoperative clinical care in hospital", "अस्पताल में ऑपरेशन के बाद की चिकित्सा देखभाल",
     "Recording and reviewing your recovery while you are in hospital so your care team can look after you.",
     "अस्पताल में रहते हुए आपकी रिकवरी को दर्ज करना और उसकी समीक्षा करना ताकि आपकी टीम आपकी देखभाल कर सके।",
     "to_be_determined_by_legal_review", False, ["identity (pseudonymous)", "health observations", "clinical notes"], "Per medical-records retention policy"),
    ("remote_monitoring", "Home recovery check-ins", "घर पर रिकवरी की जानकारी",
     "Using the recovery companion after discharge so your team can review your symptoms and progress.",
     "छुट्टी के बाद रिकवरी साथी ऐप का उपयोग ताकि आपकी टीम आपके लक्षण और प्रगति देख सके।",
     "consent", True, ["patient-reported symptoms", "recovery milestones", "contact preferences"], "Until follow-up completes + policy period"),
    ("caregiver_sharing", "Sharing with a caregiver you choose", "आपके चुने हुए देखभालकर्ता के साथ साझा करना",
     "Letting a family member or caregiver see selected parts of your recovery plan. You choose what they see and can revoke access.",
     "परिवार के सदस्य या देखभालकर्ता को आपकी रिकवरी योजना के चुने हुए हिस्से दिखाना। आप तय करते हैं और कभी भी वापस ले सकते हैं।",
     "consent", True, ["recovery checklist", "appointments", "discharge instructions"], "While the link is active"),
    ("abdm_hie", "ABDM health-record sharing", "एबीडीएम स्वास्थ्य रिकॉर्ड साझा करना",
     "Linking your ABHA and allowing health records to be shared through ABDM. Each exchange still needs your approval in the consent manager.",
     "आपका आभा जोड़ना और एबीडीएम के माध्यम से रिकॉर्ड साझा करना। हर आदान-प्रदान के लिए अलग से आपकी अनुमति आवश्यक है।",
     "consent", True, ["ABHA address", "discharge summary"], "Per consent artefact"),
    ("research_deidentified", "De-identified quality improvement and research", "पहचान हटाकर गुणवत्ता सुधार और शोध",
     "Including your de-identified data in hospital quality and research datasets.",
     "आपके पहचान-रहित डेटा को अस्पताल की गुणवत्ता और शोध डेटा में शामिल करना।",
     "consent", True, ["de-identified episode data"], "Per approved research protocol"),
    ("communications", "Reminders and messages", "रिमाइंडर और संदेश",
     "Appointment and check-in reminders by SMS or messaging app.", "एसएमएस या मैसेजिंग ऐप से अपॉइंटमेंट और जानकारी भरने के रिमाइंडर।",
     "consent", True, ["phone number"], "Until withdrawn"),
]

NOTICE_EN = """RECOVER AI PRIVACY NOTICE — TEMPLATE v1.0 (requires institutional legal review before use)

Who we are: {name} ("the hospital") is the Data Fiduciary for personal data processed in RECOVER AI.
What we collect: a hospital identifier, age, sex, recovery observations, symptoms you report, and details of your surgical recovery.
Why: each purpose is listed separately in Privacy & consent with the data used and how long it is kept. Where consent is the basis, you may give or withdraw it at any time; withdrawal does not affect care already provided.
Your rights: access a summary of your data, ask for correction or erasure (subject to legal retention of medical records), nominate a person to act for you, and raise a grievance. Use 'My data rights' in the app or contact the Grievance Officer.
Children: data of a child is processed with verifiable consent of a parent or lawful guardian.
Security: role-based access, encryption, audit logging; access is limited to people involved in your care.
Contact: Grievance Officer, {name} (demo contact). You may also approach the Data Protection Board of India.
"""
NOTICE_HI = """रिकवर एआई गोपनीयता सूचना — टेम्पलेट v1.0 (उपयोग से पहले संस्थागत कानूनी समीक्षा आवश्यक)

हम कौन हैं: {name} ("अस्पताल") रिकवर एआई में संसाधित व्यक्तिगत डेटा का डेटा फिड्यूशियरी है।
हम क्या एकत्र करते हैं: अस्पताल पहचान संख्या, आयु, लिंग, रिकवरी अवलोकन, आपके बताए लक्षण और सर्जरी के बाद की रिकवरी का विवरण।
क्यों: हर उद्देश्य 'गोपनीयता और सहमति' में अलग से लिखा है। जहाँ सहमति आधार है, आप इसे कभी भी दे या वापस ले सकते हैं।
आपके अधिकार: अपने डेटा का सारांश देखना, सुधार या मिटाने का अनुरोध (चिकित्सा रिकॉर्ड के कानूनी संरक्षण के अधीन), नामांकन, और शिकायत दर्ज करना।
बच्चे: बच्चे का डेटा माता-पिता या कानूनी अभिभावक की सत्यापन योग्य सहमति से संसाधित होता है।
संपर्क: शिकायत अधिकारी, {name} (डेमो संपर्क)। आप भारत के डेटा संरक्षण बोर्ड से भी संपर्क कर सकते हैं।
"""


def seed_governance_for_tenant(db: Session, t: Tenant, approver: Optional[User] = None, proposer: Optional[User] = None) -> None:
    now = utcnow()
    for p in PATHWAYS:
        definition = {k: v for k, v in p.items() if k not in {"code", "name", "specialty"}}
        db.add(Pathway(tenant_id=t.id, code=p["code"], name=p["name"], specialty=p["specialty"], version=1, status="active",
                       demo_only=True, definition=definition, created_by=proposer.id if proposer else None,
                       approved_by=approver.id if approver else None, approved_at=now if approver else None,
                       change_note="Template loaded for SYNTHETIC DEMONSTRATION. Requires local clinical governance approval before live use."))
    db.add(RuleSet(tenant_id=t.id, code="ADULT-REVIEW", population="adult", version=1, status="active", demo_only=True,
                   rules=ADULT_DEMO_RULES, created_by=proposer.id if proposer else None,
                   approved_by=approver.id if approver else None, approved_at=now if approver else None,
                   change_note="Illustrative thresholds carried forward from prototype v0.4. Approved for synthetic demonstration only."))
    db.add(RuleSet(tenant_id=t.id, code="PAED-REVIEW", population="paediatric", version=1, status="draft", demo_only=True,
                   rules=PAEDIATRIC_DRAFT, created_by=proposer.id if proposer else None,
                   change_note="Awaiting locally approved age-specific reference ranges. Cannot be approved while empty."))
    for code, name, name_hi, desc, desc_hi, basis, req, cats, ret in PURPOSES:
        db.add(ProcessingPurpose(tenant_id=t.id, code=code, name=name, name_hi=name_hi, description=desc, description_hi=desc_hi,
                                 lawful_basis=basis, requires_consent=req, data_categories=cats, retention=ret))
    db.add(PrivacyNotice(tenant_id=t.id, version="1.0", language="en", title="Privacy notice", body=NOTICE_EN.format(name=t.name)))
    db.add(PrivacyNotice(tenant_id=t.id, version="1.0", language="hi", title="गोपनीयता सूचना", body=NOTICE_HI.format(name=t.name)))


class _B:
    """Small builder used to keep the synthetic case definitions readable."""

    def __init__(self, db: Session, t: Tenant, now: datetime):
        self.db, self.t, self.now = db, t, now

    def at(self, days: float = 0, hours: float = 0, minutes: float = 0) -> datetime:
        return self.now - timedelta(days=days, hours=hours, minutes=minutes)

    def patient(self, mrn, label, age, sex, scenario, phone=None, lang="en") -> Patient:
        p = Patient(tenant_id=self.t.id, mrn=mrn, display_label=label, age_years=age, sex=sex, scenario=scenario,
                    contact_phone=phone or "+91-90000-0" + mrn[-4:], preferred_language=lang, data_origin="synthetic")
        self.db.add(p)
        self.db.flush()
        return p

    def encounter(self, p, *, procedure, specialty, pathway, surgery, setting, ward=None, dept=None, team=(), anaesthesia="General anaesthesia",
                  asa="II", preop=None, intraop=None, setting_since=None, discharged=None, status="active") -> Encounter:
        nurse, resident, consultant = (list(team) + [None, None, None])[:3]
        e = Encounter(tenant_id=self.t.id, patient_id=p.id, department_id=dept.id if dept else None, ward_id=ward.id if ward else None,
                      procedure=procedure, specialty=specialty, pathway_code=pathway, anaesthesia_type=anaesthesia, asa_class=asa,
                      preop_context=preop, intraop_summary=intraop, surgery_at=surgery, care_setting=setting,
                      setting_since=setting_since or surgery, status=status, discharged_at=discharged,
                      primary_nurse_id=nurse.id if nurse else None, resident_id=resident.id if resident else None,
                      consultant_id=consultant.id if consultant else None,
                      closed_at=self.now - timedelta(days=1) if status == "closed" else None)
        self.db.add(e)
        self.db.flush()
        e.patient = p
        for u in team:
            if u:
                self.db.add(CareTeamMember(tenant_id=self.t.id, encounter_id=e.id, user_id=u.id, team_role=u.role))
        self.pp(e, "surgery", f"Surgery: {procedure}", surgery, "PACU", f"{anaesthesia}; ASA {asa}.")
        self.pp(e, "pacu_arrival", "Arrived in recovery room (PACU)", surgery + timedelta(minutes=5), "PACU")
        return e

    def pp(self, e, etype, title, at, phase, detail="", visible=True, role="system"):
        self.db.add(PassportEvent(tenant_id=self.t.id, patient_id=e.patient_id, encounter_id=e.id, occurred_at=at, phase=phase,
                                  event_type=etype, title=title, detail=detail, actor_role=role, patient_visible=visible))

    def obs(self, e, at, source="nurse", by=None, setting=None, **v) -> Observation:
        o = Observation(tenant_id=self.t.id, encounter_id=e.id, patient_id=e.patient_id, recorded_at=at, entered_at=at,
                        recorded_by=by.id if by else None, source=source, care_setting=setting or e.care_setting, **v)
        if "pain_score" in v and "pain_tool" not in v:
            o.pain_tool = "NRS"
        self.db.add(o)
        return o

    def stable_series(self, e, start, every_h, n, by, base, setting=None):
        for i in range(n):
            self.obs(e, start + timedelta(hours=every_h * i), by=by, setting=setting, **base)

    def consent(self, p, purpose, by=None, rel="self", days=1):
        self.db.add(ConsentRecord(tenant_id=self.t.id, patient_id=p.id, purpose_code=purpose, notice_version="1.0",
                                  given_by_user_id=by.id if by else None, given_by_relationship=rel,
                                  method="app" if by else "staff_recorded", given_at=self.now - timedelta(days=days),
                                  data_categories=next(x[7] for x in PURPOSES if x[0] == purpose)))

    def user(self, username, name, role, **kw) -> User:
        u = User(tenant_id=self.t.id, username=username, display_name=name, role=role,
                 password_hash=hash_password(DEMO_PASSWORD, iterations=kw.pop("iterations")), **kw)
        self.db.add(u)
        self.db.flush()
        return u


def seed_demo(db: Session, iterations: Optional[int] = None) -> dict[str, Any]:
    from .core.config import get_settings
    iterations = iterations or get_settings().password_iterations
    if db.execute(select(Tenant.id)).first():
        return {"seeded": False, "reason": "database already contains data"}
    now = utcnow().replace(second=0, microsecond=0)

    # ============================================================ tenant A
    ta = Tenant(code="DEMO-NORTHFIELD", name="Northfield Institute of Surgical Sciences (FICTIONAL DEMO)", city="Dehradun (fictional facility)",
                state="Uttarakhand", data_origin="synthetic",
                escalation_contacts=[
                    {"label": "Surgical ward nurses' station (24 h)", "phone": "+91-00000-00001 (DEMO)", "hours": "24 hours", "emergency": False},
                    {"label": "Post-discharge recovery line", "phone": "+91-00000-00002 (DEMO)", "hours": "08:00–20:00", "emergency": False},
                    {"label": "Emergency — ambulance", "phone": "108 / 112", "hours": "24 hours", "emergency": True},
                ],
                retention_policy={"clinical_records": "Per applicable medical-records retention law and institutional policy (to be confirmed by legal)",
                                  "audit_logs_years": 7, "patient_reported_after_followup_days": 365})
    db.add(ta)
    db.flush()
    b = _B(db, ta, now)
    D = {}
    for key, name, spec in [("gen", "General & Minimal Access Surgery", "General & abdominal surgery"), ("ortho", "Orthopaedics", "Orthopaedics"),
                            ("cardiac", "Cardiothoracic & Vascular Surgery", "Cardiac surgery"), ("obg", "Obstetrics & Gynaecology", "Obstetrics & gynaecology"),
                            ("paed", "Paediatric Surgery", "Paediatric surgery"), ("onco", "Surgical Oncology", "Oncological surgery"),
                            ("day", "Day-care Surgery Unit", "Day-care & ambulatory surgery"), ("anaes", "Anaesthesiology & Perioperative Medicine", "Anaesthesiology")]:
        D[key] = Department(tenant_id=ta.id, name=name, specialty=spec)
        db.add(D[key])
    db.flush()
    W = {}
    for key, name, setting, beds, dept in [("pacu", "Main PACU", "PACU", 12, "anaes"), ("a", "Surgical Ward A", "WARD", 24, "gen"),
                                           ("ortho", "Orthopaedic Ward", "WARD", 20, "ortho"), ("paed", "Paediatric Surgical Ward", "WARD", 12, "paed"),
                                           ("cardiac", "Cardiac Step-down Unit", "WARD", 10, "cardiac"), ("day", "Day-care Unit", "DAYCARE", 10, "day")]:
        W[key] = Ward(tenant_id=ta.id, name=name, care_setting=setting, beds=beds, department_id=D[dept].id)
        db.add(W[key])
    db.flush()

    it = iterations
    sysadmin = User(tenant_id=None, username="sysadmin", display_name="Platform Administrator", role="system_admin",
                    password_hash=hash_password(DEMO_PASSWORD, iterations=it))
    db.add(sysadmin)
    admin = b.user("admin.kapoor", "Mr Kabir Kapoor (fictional)", "hospital_admin", iterations=it)
    b.user("quality.iyer", "Dr Lakshmi Iyer (fictional)", "quality_officer", iterations=it)
    asha = b.user("nurse.asha", "Sr. Asha Rawat (fictional)", "nurse", department_id=D["gen"].id, iterations=it)
    deepa = b.user("nurse.deepa", "Sr. Deepa Negi (fictional)", "nurse", department_id=D["ortho"].id, iterations=it)
    ravi = b.user("nurse.ravi", "Br. Ravi Thapa (fictional)", "nurse", department_id=D["anaes"].id, iterations=it)
    rohan = b.user("resident.rohan", "Dr Rohan Mehta (fictional)", "resident", department_id=D["gen"].id,
                   hpr_id="DEMO-HPR-71-1001", hpr_status="verified_mock", iterations=it)
    sana = b.user("resident.sana", "Dr Sana Qureshi (fictional)", "resident", department_id=D["ortho"].id, iterations=it)
    meera = b.user("consultant.meera", "Dr Meera Sharma (fictional)", "consultant", department_id=D["gen"].id, governance_lead=True,
                   hpr_id="DEMO-HPR-71-2001", hpr_status="verified_mock", iterations=it)
    arjun = b.user("consultant.arjun", "Dr Arjun Bisht (fictional)", "consultant", department_id=D["ortho"].id, governance_lead=True, iterations=it)
    for u, wards in [(asha, ["a", "pacu"]), (deepa, ["ortho", "paed", "cardiac", "day"]), (ravi, ["pacu"])]:
        for w in wards:
            db.add(WardAssignment(tenant_id=ta.id, user_id=u.id, ward_id=W[w].id))
    seed_governance_for_tenant(db, ta, approver=meera, proposer=arjun)
    db.add(IntegrationConfig(tenant_id=ta.id, system="ABDM", mode="mock", lifecycle_stage="mock_mode", details={}))
    db.add(IntegrationConfig(tenant_id=ta.id, system="HMIS", mode="mock", lifecycle_stage="mock_mode", details={}))

    gen_team, onco_team = (asha, rohan, meera), (asha, rohan, meera)
    ortho_team, paed_team, card_team = (deepa, sana, arjun), (deepa, sana, arjun), (deepa, sana, meera)
    STABLE = dict(hr=78, sbp=122, dbp=78, spo2=98, rr=16, temp=36.8, pain_score=2, ponv=0, mobility_level=3, oral_intake=3, wound_status="clean")

    def day_of(days_ago, hour=3, minute=30):  # surgery at 09:00 IST ≈ 03:30 UTC
        d = (now - timedelta(days=days_ago)).replace(hour=hour, minute=minute)
        return d

    def to_ward(e, at, ward):
        b.pp(e, "handover", "Structured PACU-to-ward handover signed", at - timedelta(minutes=5), "PACU")
        b.pp(e, "transfer", f"Transferred from Main PACU to {ward.name}", at, "WARD")
        e.setting_since = at

    # ---------------- CASE 1 — stable recovery
    p = b.patient("RA-1001", "Synthetic Patient — Kavita S.", 45, "female", "CASE 1 · Stable postoperative recovery")
    e = b.encounter(p, procedure="Laparoscopic cholecystectomy", specialty="General & abdominal surgery", pathway="GEN-LAP",
                    surgery=day_of(1), setting="WARD", ward=W["a"], dept=D["gen"], team=gen_team, asa="I",
                    preop="Symptomatic gallstones. No significant comorbidity.", intraop="Uncomplicated; estimated blood loss minimal.")
    to_ward(e, e.surgery_at + timedelta(hours=2), W["a"])
    b.obs(e, e.surgery_at + timedelta(hours=1), setting="PACU", by=ravi, hr=86, sbp=128, dbp=80, spo2=97, rr=16, temp=36.5, pain_score=4, ponv=1)
    b.stable_series(e, b.at(hours=21), 4, 5, asha, dict(STABLE, pain_score=3, mobility_level=2, oral_intake=2))
    b.obs(e, b.at(hours=1, minutes=10), by=asha, **STABLE)
    b.consent(p, "research_deidentified")

    # ---------------- CASE 2 — evolving concern (POD1 → POD3)
    p = b.patient("RA-1002", "Synthetic Patient — Harish P.", 67, "male", "CASE 2 · Evolving postoperative concern")
    e = b.encounter(p, procedure="Open right hemicolectomy", specialty="General & abdominal surgery", pathway="GEN-ABD-MAJOR",
                    surgery=day_of(3), setting="WARD", ward=W["a"], dept=D["gen"], team=gen_team, asa="III",
                    anaesthesia="General anaesthesia + thoracic epidural",
                    preop="Type 2 diabetes, hypertension. Ex-smoker.", intraop="Open procedure, 3 h 10 min; EBL 450 mL.")
    to_ward(e, e.surgery_at + timedelta(hours=3), W["a"])
    pod = lambda d, h: e.surgery_at.replace(hour=2, minute=30) + timedelta(days=d, hours=h)  # noqa: E731
    b.obs(e, pod(1, 0), by=asha, hr=88, sbp=126, dbp=74, spo2=97, rr=16, temp=37.1, pain_score=3, ponv=0, mobility_level=2, oral_intake=2, wound_status="clean")
    b.obs(e, pod(1, 8), by=asha, hr=90, sbp=124, dbp=72, spo2=97, rr=17, temp=37.2, pain_score=3, ponv=0, mobility_level=2, oral_intake=2, wound_status="clean")
    b.obs(e, pod(2, 0), by=asha, hr=98, sbp=118, dbp=70, spo2=96, rr=19, temp=37.6, pain_score=5, ponv=1, mobility_level=2, oral_intake=2, wound_status="clean")
    b.obs(e, pod(2, 8), by=asha, hr=104, sbp=114, dbp=68, spo2=95, rr=20, temp=37.9, pain_score=6, ponv=1, mobility_level=1, oral_intake=1, wound_status="clean")
    b.obs(e, b.at(hours=1, minutes=30), by=asha, hr=112, sbp=108, dbp=66, spo2=94, rr=22, temp=38.2, pain_score=7, ponv=1,
          mobility_level=1, oral_intake=1, pain_interferes_mobility=True, wound_status="clean",
          notes="Patient reluctant to mobilise; reports abdominal discomfort.")
    b.consent(p, "research_deidentified")

    # ---------------- CASE 3 — stable physiology, delayed functional recovery
    p = b.patient("RA-1003", "Synthetic Patient — Sunita R.", 62, "female", "CASE 3 · Stable physiology, delayed functional recovery")
    e = b.encounter(p, procedure="Total knee arthroplasty (right)", specialty="Orthopaedics", pathway="ORTHO-ARTHRO",
                    surgery=day_of(2), setting="WARD", ward=W["ortho"], dept=D["ortho"], team=ortho_team,
                    anaesthesia="Spinal anaesthesia + adductor canal block", preop="Osteoarthritis knee; BMI 31.")
    to_ward(e, e.surgery_at + timedelta(hours=2), W["ortho"])
    b.obs(e, e.surgery_at + timedelta(hours=6), by=deepa, hr=80, sbp=132, dbp=80, spo2=97, rr=16, temp=36.8, pain_score=5, mobility_level=0, oral_intake=2)
    b.obs(e, b.at(hours=21), by=deepa, hr=82, sbp=130, dbp=78, spo2=97, rr=16, temp=36.9, pain_score=6, mobility_level=1, oral_intake=1,
          pain_interferes_mobility=True)
    b.obs(e, b.at(hours=13), by=deepa, hr=80, sbp=128, dbp=80, spo2=98, rr=16, temp=36.8, pain_score=6, mobility_level=1, oral_intake=1,
          pain_interferes_mobility=True)
    b.obs(e, b.at(hours=2), by=deepa, hr=82, sbp=130, dbp=78, spo2=97, rr=16, temp=36.9, pain_score=6, mobility_level=1, oral_intake=1,
          pain_interferes_mobility=True, notes="Physiotherapy session stopped early because of pain.")
    b.consent(p, "research_deidentified")

    # ---------------- CASE 4 — post-discharge concern (patient + caregiver accounts)
    p4 = b.patient("RA-1004", "Synthetic Patient — Vikram T.", 52, "male", "CASE 4 · Post-discharge concern", lang="hi")
    e4 = b.encounter(p4, procedure="Laparoscopic cholecystectomy", specialty="General & abdominal surgery", pathway="GEN-LAP",
                     surgery=day_of(5), setting="HOME", ward=W["a"], dept=D["gen"], team=gen_team,
                     setting_since=day_of(4, 8), discharged=day_of(4, 8))
    to_ward(e4, e4.surgery_at + timedelta(hours=2), W["a"])
    b.stable_series(e4, e4.surgery_at + timedelta(hours=4), 6, 4, asha, STABLE, setting="WARD")
    b.pp(e4, "discharge", "Discharged home after clinician-approved discharge", day_of(4, 8), "HOME")
    vikram = b.user("patient.vikram", "Vikram T. (synthetic)", "patient", patient_id=p4.id, iterations=it)
    for d, extra in [(3, {}), (2, {"pain_score": 3}), (0.05, {"pain_score": 6, "wound_pain_increasing": True, "wound_status": "discharge",
                                                                   "fever_reported": True, "temp": 38.4, "notes": "Wound looks red and is leaking."})]:
        base = dict(pain_score=2, ponv=0, oral_intake=3, mobility_level=3, sleep_quality=2, wound_status="clean", fever_reported=False)
        base.update(extra)
        b.obs(e4, b.at(days=d), source="patient", by=vikram, setting="HOME", **base)
    for c in ("remote_monitoring", "caregiver_sharing", "abdm_hie", "research_deidentified"):
        b.consent(p4, c, by=vikram, days=4)
    priya = b.user("caregiver.priya", "Priya T. (synthetic caregiver)", "caregiver", iterations=it)
    db.add(CaregiverLink(tenant_id=ta.id, patient_id=p4.id, caregiver_user_id=priya.id, relationship_label="Spouse",
                         scopes=["recovery_checklist", "report_symptoms", "appointments"], granted_by_user_id=vikram.id,
                         granted_at=day_of(4, 8)))
    p4.abha_address, p4.abha_number_masked, p4.abha_linked_at, p4.abha_link_mode = "demo.vikram@sbx", "XX-XXXX-XXXX-4821", day_of(4, 8), "mock"
    for days, kind, st in [(-2, "Wound review", "scheduled"), (-25, "Surgical outpatient follow-up", "scheduled")]:
        db.add(Appointment(tenant_id=ta.id, patient_id=p4.id, encounter_id=e4.id, scheduled_at=b.at(days=days).replace(hour=4, minute=30),
                           kind=kind, location="Surgical OPD, Block B (fictional)", status=st))
    db.add(DischargeRecord(tenant_id=ta.id, encounter_id=e4.id, status="approved", checklist={c["code"]: True for c in PATHWAYS[1]["discharge_checklist"]},
                           approved_by=meera.id, approved_at=day_of(4, 8), prepared_by=rohan.id, approval_note="Recovering as expected. Discharged on pathway.",
                           instructions_en="Take paracetamol as prescribed. Keep the wounds dry for 48 hours. Walk several times a day. "
                                           "Report fever, wound redness or discharge, yellow skin or worsening pain using the recovery line.",
                           instructions_hi="पैरासिटामोल बताए अनुसार लें। 48 घंटे तक घाव सूखे रखें। दिन में कई बार चलें। "
                                           "बुखार, घाव पर लालिमा या मवाद, पीली त्वचा या बढ़ते दर्द की सूचना रिकवरी लाइन पर दें।"))

    # ---------------- CASE 5 — paediatric
    p5 = b.patient("RA-1005", "Synthetic Child — Aarav M.", 7, "male", "CASE 5 · Paediatric postoperative patient")
    e5 = b.encounter(p5, procedure="Laparoscopic appendicectomy (paediatric)", specialty="Paediatric surgery", pathway="PAED-GEN",
                     surgery=day_of(1), setting="WARD", ward=W["paed"], dept=D["paed"], team=paed_team, asa="I",
                     anaesthesia="General anaesthesia + local infiltration", preop="Acute appendicitis; previously well. Weight 22 kg.")
    to_ward(e5, e5.surgery_at + timedelta(hours=2), W["paed"])
    b.obs(e5, b.at(hours=14), by=deepa, hr=126, spo2=98, rr=24, temp=37.3, pain_score=4, pain_tool="FLACC", ponv=1, oral_intake=1, mobility_level=1)
    neha = b.user("guardian.neha", "Neha M. (synthetic parent)", "caregiver", iterations=it)
    b.obs(e5, b.at(hours=9), source="caregiver", by=neha, pain_score=5, pain_tool="FACES", ponv=1, oral_intake=2, mobility_level=1, sleep_quality=1,
          notes="Parent reports he is quieter than usual but drinking juice.")
    b.obs(e5, b.at(hours=2, minutes=30), by=deepa, hr=124, sbp=98, spo2=98, rr=24, temp=37.2, pain_score=3, pain_tool="FLACC", ponv=0, oral_intake=2, mobility_level=2)
    db.add(CaregiverLink(tenant_id=ta.id, patient_id=p5.id, caregiver_user_id=neha.id, relationship_label="Mother (lawful guardian)",
                         is_guardian=True, scopes=["recovery_checklist", "report_symptoms", "appointments", "discharge_instructions", "manage_consents"],
                         granted_by_user_id=admin.id, verification_status="verified",
                         verification_method="Identity and guardianship documents checked at admission desk (demo)", verified_by=admin.id,
                         verified_at=day_of(1, 2)))
    db.add(ConsentRecord(tenant_id=ta.id, patient_id=p5.id, purpose_code="caregiver_sharing", notice_version="1.0", given_by_user_id=neha.id,
                         given_by_relationship="guardian", method="app", given_at=day_of(1, 2), data_categories=["recovery checklist"],
                         guardian_verification={"verification_status": "verified", "method": "documents checked at admission (demo)"}))

    # ---------------- CASE 6 — missing / overdue assessment
    p = b.patient("RA-1006", "Synthetic Patient — Mohan D.", 58, "male", "CASE 6 · Missing / overdue assessments")
    e = b.encounter(p, procedure="Laparoscopic anterior resection", specialty="Oncological surgery", pathway="ONCO-MAJOR",
                    surgery=day_of(2), setting="WARD", ward=W["a"], dept=D["onco"], team=onco_team, preop="Rectosigmoid adenocarcinoma.")
    to_ward(e, e.surgery_at + timedelta(hours=3), W["a"])
    b.stable_series(e, b.at(hours=24), 4, 4, asha, dict(STABLE, pain_score=3, mobility_level=2, oral_intake=2))
    b.obs(e, b.at(hours=7, minutes=20), by=asha, hr=84, sbp=126, dbp=76, spo2=97, pain_score=3, mobility_level=2, oral_intake=2,
          notes="Assessment interrupted — RR and temperature not recorded.")

    # ---------------- Anita — ward patient for the live discharge journey (patient account)
    pa = b.patient("RA-1007", "Synthetic Patient — Anita G.", 38, "female", "JOURNEY · Ward patient approaching discharge")
    ea = b.encounter(pa, procedure="Laparoscopic appendicectomy", specialty="General & abdominal surgery", pathway="GEN-LAP",
                     surgery=day_of(1), setting="WARD", ward=W["a"], dept=D["gen"], team=gen_team, asa="I")
    to_ward(ea, ea.surgery_at + timedelta(hours=2), W["a"])
    b.stable_series(ea, b.at(hours=22), 4, 5, asha, dict(STABLE, pain_score=3))
    b.obs(ea, b.at(hours=1), by=asha, **STABLE)
    anita = b.user("patient.anita", "Anita G. (synthetic)", "patient", patient_id=pa.id, iterations=it)
    for c in ("remote_monitoring", "research_deidentified"):
        b.consent(pa, c, by=anita)

    # ---------------- PACU patients
    p = b.patient("RA-1008", "Synthetic Patient — Ramesh K.", 55, "male", "PACU · Awaiting transfer to ward (journey)")
    e = b.encounter(p, procedure="Laparoscopic cholecystectomy", specialty="General & abdominal surgery", pathway="GEN-LAP",
                    surgery=b.at(minutes=75), setting="PACU", ward=W["pacu"], dept=D["gen"], team=(asha, rohan, meera))
    db.add(CareTeamMember(tenant_id=ta.id, encounter_id=e.id, user_id=ravi.id, team_role="nurse"))
    for m, v in [(55, dict(hr=92, sbp=134, dbp=82, spo2=96, rr=18, temp=36.4, pain_score=5, ponv=1)),
                 (30, dict(hr=86, sbp=128, dbp=80, spo2=97, rr=16, temp=36.6, pain_score=3, ponv=0)),
                 (8, dict(hr=82, sbp=126, dbp=78, spo2=98, rr=16, temp=36.7, pain_score=2, ponv=0))]:
        b.obs(e, b.at(minutes=m), by=ravi, **v)
    b.consent(p, "research_deidentified")
    p = b.patient("RA-1009", "Synthetic Patient — Shanti B.", 71, "female", "PACU · Recently arrived")
    e = b.encounter(p, procedure="Total hip arthroplasty (left)", specialty="Orthopaedics", pathway="ORTHO-ARTHRO",
                    surgery=b.at(minutes=40), setting="PACU", ward=W["pacu"], dept=D["ortho"], team=(ravi, sana, arjun),
                    anaesthesia="Spinal anaesthesia", asa="III", preop="Hypertension, CKD stage 3.")
    b.obs(e, b.at(minutes=20), by=ravi, hr=74, sbp=104, dbp=60, spo2=96, rr=14, temp=36.1, pain_score=1)

    # ---------------- remaining Surgical Ward A patients (Case 7 — 12-patient ward)
    specs = [
        ("RA-1010", "Synthetic Patient — Geeta N.", 49, "female", "Ward A · Steady recovery", "Open cholecystectomy", "GEN-ABD-MAJOR", 2,
         [dict(STABLE, pain_score=4, mobility_level=2, oral_intake=2)], None),
        ("RA-1011", "Synthetic Patient — Om P.", 73, "male", "Ward A · Single-observation review prompt (SpO₂)", "Exploratory laparotomy", "GEN-ABD-MAJOR", 1,
         [dict(STABLE, spo2=95, rr=18, mobility_level=1, oral_intake=1), dict(hr=96, sbp=132, dbp=80, spo2=91, rr=22, temp=37.4, pain_score=4,
                                                                              mobility_level=1, oral_intake=1, o2_therapy=False)], None),
        ("RA-1012", "Synthetic Patient — Rekha V.", 36, "female", "Ward A · Steady recovery (gynaecology)", "Total abdominal hysterectomy", "OBGYN-LSCS", 1,
         [dict(STABLE, pain_score=3, mobility_level=2)], "obg"),
        ("RA-1013", "Synthetic Patient — Pooja L.", 29, "female", "Ward A · Persistent PONV", "Lower segment caesarean section", "OBGYN-LSCS", 1,
         [dict(STABLE, ponv=1, oral_intake=2), dict(STABLE, ponv=3, oral_intake=1, pain_score=3)], "obg"),
        ("RA-1014", "Synthetic Patient — Iqbal H.", 64, "male", "Ward A · Functional milestones behind pathway", "Pancreaticoduodenectomy (Whipple)", "ONCO-MAJOR", 5,
         [dict(STABLE, mobility_level=1, oral_intake=1, pain_score=3)], "onco"),
        ("RA-1015", "Synthetic Patient — Farida S.", 57, "female", "Ward A · Steady recovery (oncology)", "Modified radical mastectomy", "ONCO-MAJOR", 1,
         [dict(STABLE, pain_score=3, mobility_level=3, oral_intake=3)], "onco"),
        ("RA-1016", "Synthetic Patient — Dinesh Y.", 61, "male", "Ward A · Incomplete documentation", "Open inguinal hernia repair (overnight stay)", "DAYCARE-AMB", 0,
         [dict(hr=80, spo2=97, pain_score=3)], "day"),
        ("RA-1017", "Synthetic Patient — Usha J.", 69, "female", "Ward A · Rising heart-rate trend", "Laparoscopic right hemicolectomy", "ONCO-MAJOR", 2,
         [dict(STABLE, hr=76), dict(STABLE, hr=84), dict(STABLE, hr=92, temp=37.3), dict(STABLE, hr=100, temp=37.4, pain_score=4)], "onco"),
    ]
    for mrn, label, age, sex, scen, proc, pw, podn, series, dept in specs:
        p = b.patient(mrn, label, age, sex, scen)
        spec = next(x["specialty"] for x in PATHWAYS if x["code"] == pw)
        e = b.encounter(p, procedure=proc, specialty=spec, pathway=pw, surgery=day_of(podn) if podn else b.at(hours=6), setting="WARD",
                        ward=W["a"], dept=D[dept or "gen"], team=gen_team)
        to_ward(e, e.surgery_at + timedelta(hours=2), W["a"])
        n = len(series)
        for i, v in enumerate(series):
            b.obs(e, b.at(hours=1 + 4 * (n - 1 - i), minutes=15 + 5 * i), by=asha, **v)
        if mrn != "RA-1015":
            b.consent(p, "research_deidentified")

    # ---------------- other wards
    p = b.patient("RA-1018", "Synthetic Patient — Kamla D.", 78, "female", "Ortho · New confusion reported")
    e = b.encounter(p, procedure="Hemiarthroplasty for fractured neck of femur", specialty="Orthopaedics", pathway="ORTHO-ARTHRO",
                    surgery=day_of(3), setting="WARD", ward=W["ortho"], dept=D["ortho"], team=ortho_team, asa="III",
                    anaesthesia="Spinal anaesthesia + fascia iliaca block", preop="Fall at home; hypertension; mild cognitive impairment.")
    to_ward(e, e.surgery_at + timedelta(hours=2), W["ortho"])
    b.obs(e, b.at(hours=9), by=deepa, **dict(STABLE, hr=84, mobility_level=1, oral_intake=2, pain_score=3))
    b.obs(e, b.at(hours=1, minutes=40), by=deepa, **dict(STABLE, hr=90, rr=18, mobility_level=1, oral_intake=2, pain_score=3, confusion=True),
          notes="Disoriented to time this evening; family reports this is new.")
    b.consent(p, "research_deidentified")

    p = b.patient("RA-1019", "Synthetic Patient — Balwant S.", 59, "male", "Cardiac · Recovering in step-down")
    e = b.encounter(p, procedure="Coronary artery bypass grafting ×3", specialty="Cardiac surgery", pathway="CARDIAC-CABG",
                    surgery=day_of(3), setting="WARD", ward=W["cardiac"], dept=D["cardiac"], team=card_team, asa="III",
                    preop="Triple-vessel coronary artery disease; diabetes.")
    to_ward(e, e.surgery_at + timedelta(days=1, hours=20), W["cardiac"])
    for h in (13, 11, 9, 7, 5, 3, 1):
        b.obs(e, b.at(hours=h), by=deepa, **dict(STABLE, hr=84, sbp=118, mobility_level=2, oral_intake=3, pain_score=3))
    db.add(ClinicalNote(tenant_id=ta.id, encounter_id=e.id, patient_id=p.id, author_id=meera.id, author_role="consultant",
                        note_type="consultant_review", assessment="Progressing along the pathway. Drains removed this morning.",
                        plan="Continue mobilisation; cardiac rehabilitation referral.", status="signed", signed_at=b.at(hours=4)))
    db.add(MilestoneRecord(tenant_id=ta.id, encounter_id=e.id, milestone_code="DRAINS_OUT", status="achieved", recorded_by=deepa.id, recorded_at=b.at(hours=5)))
    b.consent(p, "research_deidentified")

    # ---------------- home recovery
    p = b.patient("RA-1020", "Synthetic Child — Ira K.", 4, "female", "Paediatric · Home recovery (caregiver check-ins)")
    e = b.encounter(p, procedure="Inguinal herniotomy (paediatric)", specialty="Paediatric surgery", pathway="PAED-GEN",
                    surgery=day_of(2), setting="HOME", ward=W["day"], dept=D["paed"], team=paed_team, asa="I",
                    setting_since=day_of(2, 10), discharged=day_of(2, 10))
    b.obs(e, e.surgery_at + timedelta(hours=2), by=deepa, setting="WARD", hr=110, spo2=99, rr=22, temp=36.9, pain_score=2, pain_tool="FLACC")
    b.pp(e, "discharge", "Discharged home on the day of surgery", day_of(2, 10), "HOME")
    b.obs(e, b.at(hours=20), source="caregiver", setting="HOME", pain_score=1, pain_tool="FACES", ponv=0, oral_intake=3, mobility_level=3, sleep_quality=3, wound_status="clean")
    db.add(ConsentRecord(tenant_id=ta.id, patient_id=p.id, purpose_code="remote_monitoring", notice_version="1.0", given_by_relationship="guardian",
                         method="staff_recorded", given_at=day_of(2, 9), data_categories=["patient-reported symptoms"],
                         guardian_verification={"verification_status": "verified", "method": "paper consent recorded by nurse (demo)"}))

    p = b.patient("RA-1021", "Synthetic Patient — Meenakshi A.", 41, "female", "Home · Stable recovery with daily check-ins")
    e = b.encounter(p, procedure="Laparoscopic cholecystectomy", specialty="General & abdominal surgery", pathway="GEN-LAP",
                    surgery=day_of(7), setting="HOME", ward=W["a"], dept=D["gen"], team=gen_team, setting_since=day_of(6, 8), discharged=day_of(6, 8))
    b.stable_series(e, e.surgery_at + timedelta(hours=4), 6, 4, asha, STABLE, setting="WARD")
    b.pp(e, "discharge", "Discharged home after clinician-approved discharge", day_of(6, 8), "HOME")
    for d in (5, 4, 3, 2, 1, 0.2):
        b.obs(e, b.at(days=d), source="patient", setting="HOME", pain_score=2 if d > 2 else 1, ponv=0, oral_intake=3, mobility_level=3, sleep_quality=3, wound_status="clean", fever_reported=False)
    db.add(Appointment(tenant_id=ta.id, patient_id=p.id, encounter_id=e.id, scheduled_at=b.at(days=0.5), kind="Telephone recovery check", status="completed"))
    db.add(Appointment(tenant_id=ta.id, patient_id=p.id, encounter_id=e.id, scheduled_at=b.at(days=-7), kind="Surgical outpatient follow-up"))
    for c in ("remote_monitoring", "research_deidentified"):
        b.consent(p, c, days=6)

    p = b.patient("RA-1022", "Synthetic Patient — Lalita C.", 33, "female", "Home · Check-in overdue")
    e = b.encounter(p, procedure="Lower segment caesarean section", specialty="Obstetrics & gynaecology", pathway="OBGYN-LSCS",
                    surgery=day_of(5), setting="HOME", ward=W["a"], dept=D["obg"], team=gen_team, anaesthesia="Spinal anaesthesia",
                    setting_since=day_of(3, 8), discharged=day_of(3, 8))
    b.stable_series(e, e.surgery_at + timedelta(hours=4), 8, 5, asha, STABLE, setting="WARD")
    b.pp(e, "discharge", "Discharged home after clinician-approved discharge", day_of(3, 8), "HOME")
    b.obs(e, b.at(days=2, hours=4), source="patient", setting="HOME", pain_score=3, ponv=0, oral_intake=3, mobility_level=3, sleep_quality=1, wound_status="clean")
    db.add(Appointment(tenant_id=ta.id, patient_id=p.id, encounter_id=e.id, scheduled_at=b.at(days=-2), kind="Wound review"))
    b.consent(p, "remote_monitoring", days=3)

    p = b.patient("RA-1023", "Synthetic Patient — Naveen R.", 50, "male", "Day-care · Discharged same day")
    e = b.encounter(p, procedure="Laparoscopic inguinal hernia repair (day-care)", specialty="Day-care & ambulatory surgery", pathway="DAYCARE-AMB",
                    surgery=day_of(1), setting="HOME", ward=W["day"], dept=D["day"], team=(deepa, rohan, meera),
                    setting_since=day_of(1, 9), discharged=day_of(1, 9))
    b.obs(e, e.surgery_at + timedelta(hours=2), by=deepa, setting="WARD", **dict(STABLE, mobility_level=2))
    b.pp(e, "discharge", "Discharged home on the day of surgery", day_of(1, 9), "HOME")
    b.obs(e, b.at(hours=4), source="patient", setting="HOME", pain_score=3, ponv=0, oral_intake=3, mobility_level=3, sleep_quality=2, wound_status="clean")
    db.add(Appointment(tenant_id=ta.id, patient_id=p.id, encounter_id=e.id, scheduled_at=b.at(hours=2), kind="Next-day telephone call", status="completed"))
    for c in ("remote_monitoring", "research_deidentified"):
        b.consent(p, c)

    # ---------------- closed episodes (quality analytics)
    closed = [("RA-1024", "Synthetic Patient — Prakash M.", 60, "male", "Laparoscopic anterior resection", "ONCO-MAJOR", 30, 6, "complication",
               "Superficial surgical-site infection treated in clinic (synthetic)."),
              ("RA-1025", "Synthetic Patient — Savitri E.", 70, "female", "Total knee arthroplasty (left)", "ORTHO-ARTHRO", 40, 4, None, None),
              ("RA-1026", "Synthetic Patient — Gopal F.", 66, "male", "Open sigmoid colectomy", "GEN-ABD-MAJOR", 35, 9, "unplanned_icu",
               "Unplanned ICU admission POD2 for respiratory support (synthetic)."),
              ("RA-1027", "Synthetic Patient — Hema W.", 48, "female", "Laparoscopic cholecystectomy", "GEN-LAP", 21, 1, "readmission",
               "Readmitted POD6 with abdominal pain (synthetic).")]
    for mrn, label, age, sex, proc, pw, ago, los, outcome, desc in closed:
        p = b.patient(mrn, label, age, sex, "Closed episode · Quality analytics")
        spec = next(x["specialty"] for x in PATHWAYS if x["code"] == pw)
        team = ortho_team if pw.startswith("ORTHO") else gen_team
        e = b.encounter(p, procedure=proc, specialty=spec, pathway=pw, surgery=day_of(ago), setting="CLOSED", status="closed",
                        ward=W["ortho"] if pw.startswith("ORTHO") else W["a"], team=team,
                        setting_since=day_of(ago - los), discharged=day_of(ago - los, 8))
        for d in range(los + 1):
            b.obs(e, e.surgery_at + timedelta(days=d, hours=6), by=team[0], setting="WARD",
                  **dict(STABLE, pain_score=max(1, 6 - d), mobility_level=min(3, d + 1), oral_intake=min(3, d + 1)))
        db.add(MilestoneRecord(tenant_id=ta.id, encounter_id=e.id, milestone_code="ORAL_FLUIDS", status="achieved",
                               recorded_by=team[0].id, recorded_at=e.surgery_at + timedelta(days=1)))
        if outcome:
            db.add(ClinicalOutcome(tenant_id=ta.id, encounter_id=e.id, outcome_type=outcome, description=desc,
                                   occurred_at=e.surgery_at + timedelta(days=2), recorded_by=team[2].id))
        db.add(Appointment(tenant_id=ta.id, patient_id=p.id, encounter_id=e.id, scheduled_at=day_of(ago - los - 7), kind="Follow-up", status="completed"))
        b.pp(e, "discharge", "Discharged home after clinician-approved discharge", day_of(ago - los, 8), "HOME")
        b.pp(e, "follow_up", "Follow-up completed; episode closed", day_of(ago - los - 7), "CLOSED")
        b.consent(p, "research_deidentified", days=ago)

    # ---------------- privacy & governance artefacts
    db.add(DataRightsRequest(tenant_id=ta.id, patient_id=p4.id, requested_by=vikram.id, request_type="access",
                             details="Please share a copy of my recovery data.", due_by=now + timedelta(days=28)))
    db.add(BreachIncident(tenant_id=ta.id, title="Tabletop exercise: misdirected discharge letter (SYNTHETIC)",
                          description="Simulated incident used to rehearse the breach-response workflow. No real data involved.",
                          discovered_at=now - timedelta(hours=20), reported_by=admin.id, severity="low", status="contained",
                          containment_actions="Recipient confirmed deletion (simulated).",
                          timeline=[{"at": (now - timedelta(hours=20)).isoformat(), "event": "Incident recorded", "by": "Mr Kabir Kapoor (fictional)"},
                                    {"at": (now - timedelta(hours=18)).isoformat(), "event": "contain", "note": "Recipient confirmed deletion (simulated)."}]))
    bg_patient = db.execute(select(Patient).where(Patient.mrn == "RA-1018")).scalars().first()
    db.add(BreakGlassAccess(tenant_id=ta.id, user_id=asha.id, patient_id=bg_patient.id,
                            justification="Covering Ortho ward during emergency call; patient's nurse unavailable (synthetic).",
                            granted_at=now - timedelta(hours=30), expires_at=now - timedelta(hours=29)))
    db.add(AbdmConsentRequest(tenant_id=ta.id, patient_id=p4.id, requester_name="Synthetic District Hospital (HIU, DEMO)", purpose_code="CAREMGT",
                              hi_types=["DischargeSummary"], date_from=now - timedelta(days=30), date_to=now, expires_at=now + timedelta(days=30),
                              requested_by=rohan.id, mode="mock"))

    # ============================================================ tenant B (isolation)
    tb = Tenant(code="DEMO-COASTAL", name="Coastal Community Hospital (FICTIONAL DEMO)", city="Udupi (fictional facility)", state="Karnataka",
                data_origin="synthetic", escalation_contacts=[{"label": "Ward desk", "phone": "+91-00000-00099 (DEMO)", "hours": "24 hours", "emergency": False}],
                retention_policy={"audit_logs_years": 7})
    db.add(tb)
    db.flush()
    bb = _B(db, tb, now)
    wb = Ward(tenant_id=tb.id, name="Coastal Surgical Ward", care_setting="WARD", beds=16)
    wpb = Ward(tenant_id=tb.id, name="Coastal PACU", care_setting="PACU", beds=6)
    db.add_all([wb, wpb])
    db.flush()
    bb.user("admin.coastal", "Ms Ritu Shetty (fictional)", "hospital_admin", iterations=it)
    cnurse = bb.user("nurse.coastal", "Sr. Mary D'Souza (fictional)", "nurse", iterations=it)
    cres = bb.user("resident.coastal", "Dr Anil Rao (fictional)", "resident", iterations=it)
    ccons = bb.user("consultant.coastal", "Dr Fatima Khan (fictional)", "consultant", governance_lead=True, iterations=it)
    db.add(WardAssignment(tenant_id=tb.id, user_id=cnurse.id, ward_id=wb.id))
    seed_governance_for_tenant(db, tb, approver=ccons, proposer=ccons)
    db.add(IntegrationConfig(tenant_id=tb.id, system="ABDM", mode="mock", lifecycle_stage="mock_mode"))
    for mrn, label, age, sex, proc in [("CB-2001", "Synthetic Patient — Coastal A", 54, "male", "Laparoscopic cholecystectomy"),
                                      ("CB-2002", "Synthetic Patient — Coastal B", 63, "female", "Open hemicolectomy")]:
        p = bb.patient(mrn, label, age, sex, "Second tenant · isolation demonstration")
        e = bb.encounter(p, procedure=proc, specialty="General & abdominal surgery", pathway="GEN-LAP" if "Lap" in proc else "GEN-ABD-MAJOR",
                         surgery=bb.at(days=1), setting="WARD", ward=wb, team=(cnurse, cres, ccons))
        bb.obs(e, bb.at(hours=1), by=cnurse, **STABLE)

    db.flush()
    audit.record(db, "system.seed_demo", detail={"tenants": 2, "note": "Synthetic demonstration data generated"})
    db.commit()

    # Initial engine pass to create routed tasks
    from .services.clinical import run_engine, sync_tasks
    for enc in db.execute(select(Encounter).where(Encounter.status == "active")).scalars():
        sync_tasks(db, enc, run_engine(db, enc))
    db.commit()
    return {"seeded": True, "patients": db.query(Patient).count(), "users": db.query(User).count()}
