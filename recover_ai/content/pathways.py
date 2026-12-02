"""Reusable recovery-pathway templates (DEMO CONTENT).

Every value here (observation intervals, milestone timing, follow-up days, red-flag
lists) is an ILLUSTRATIVE TEMPLATE for synthetic demonstration. None has been
approved by a clinical governance committee. A hospital must review, adapt and
approve each pathway through the governance workflow before live use.

Milestone ``check`` objects let the engine recognise evidence of achievement in
recorded observations; staff can also record achievement manually.
"""
from __future__ import annotations

COMMON_RED_FLAGS = [
    "fever_reported", "wound_discharge", "bleeding", "breathless", "wound_pain_increasing",
    "unable_oral", "persistent_vomiting", "confusion", "chest_pain", "calf_pain", "severe_pain",
]

ADULT_REQUIRED = ["hr", "sbp", "spo2", "rr", "temp", "pain_score"]
HOME_FIELDS = ["pain_score", "ponv", "oral_intake", "mobility_level", "sleep_quality", "wound_status", "fever_reported"]

STD_DISCHARGE_CHECKLIST = [
    {"code": "clinical_review", "label": "Discharge clinical review documented by responsible clinician"},
    {"code": "pain_plan", "label": "Analgesia plan explained and supplied"},
    {"code": "oral_intake", "label": "Oral intake status documented"},
    {"code": "mobility", "label": "Mobility status documented and safe for destination"},
    {"code": "wound", "label": "Wound / dressing instructions given"},
    {"code": "red_flags", "label": "Red-flag symptoms and contact pathway explained (teach-back)"},
    {"code": "follow_up", "label": "Follow-up appointment arranged"},
    {"code": "escort", "label": "Responsible adult / transport confirmed where required"},
]


def _m(code, label, category, pod, check=None, label_hi=None):
    return {"code": code, "label": label, "label_hi": label_hi or label, "category": category,
            "expected_by_pod": pod, "check": check}


PATHWAYS: list[dict] = [
    {
        "code": "GEN-ABD-MAJOR", "name": "Major abdominal surgery recovery", "specialty": "General & abdominal surgery",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 240, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS,
        "milestones": [
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 1, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("SIT_OUT", "Sitting out of bed", "mobility", 1, {"field": "mobility_level", "gte": 1}, "बिस्तर से उठकर बैठना"),
            _m("WALK_ASSIST", "Walking with assistance", "mobility", 2, {"field": "mobility_level", "gte": 2}, "सहायता से चलना"),
            _m("DIET", "Tolerating light diet", "nutrition", 3, {"field": "oral_intake", "gte": 3}, "हल्का भोजन ले पा रहे हैं"),
            _m("ORAL_ANALGESIA", "Pain controlled on oral analgesia", "pain", 3, None, "मुँह से ली जाने वाली दर्द-निवारक दवा से दर्द नियंत्रित"),
            _m("INDEPENDENT", "Mobilising independently", "mobility", 4, {"field": "mobility_level", "gte": 3}, "स्वयं चलना"),
        ],
        "follow_up": [{"day": 7, "kind": "Wound review"}, {"day": 30, "kind": "Surgical outpatient follow-up"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST, "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Ward nurse → surgical resident on call → consultant, per local escalation policy",
    },
    {
        "code": "GEN-LAP", "name": "Laparoscopic general surgery recovery", "specialty": "General & abdominal surgery",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 240, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS,
        "milestones": [
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 0, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("WALK_ASSIST", "Walking with assistance", "mobility", 0, {"field": "mobility_level", "gte": 2}, "सहायता से चलना"),
            _m("DIET", "Tolerating light diet", "nutrition", 1, {"field": "oral_intake", "gte": 3}, "हल्का भोजन ले पा रहे हैं"),
            _m("INDEPENDENT", "Mobilising independently", "mobility", 1, {"field": "mobility_level", "gte": 3}, "स्वयं चलना"),
        ],
        "follow_up": [{"day": 7, "kind": "Telephone recovery check"}, {"day": 14, "kind": "Surgical outpatient follow-up"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST, "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Ward nurse → surgical resident → consultant, per local escalation policy",
    },
    {
        "code": "ORTHO-ARTHRO", "name": "Hip / knee arthroplasty recovery", "specialty": "Orthopaedics",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 240, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS + ["calf_pain"],
        "milestones": [
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 0, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("SIT_OUT", "Sitting out of bed", "mobility", 1, {"field": "mobility_level", "gte": 1}, "बिस्तर से उठकर बैठना"),
            _m("WALK_ASSIST", "Walking with frame / physiotherapist", "mobility", 1, {"field": "mobility_level", "gte": 2}, "वॉकर/फिजियोथेरेपिस्ट के साथ चलना"),
            _m("PAIN_MOBILISE", "Pain not limiting physiotherapy", "pain", 2, {"field": "pain_interferes_mobility", "eq": False}, "दर्द व्यायाम में बाधा नहीं"),
            _m("STAIRS", "Stairs assessment completed", "mobility", 3, None, "सीढ़ी मूल्यांकन पूर्ण"),
            _m("DIET", "Adequate oral intake", "nutrition", 1, {"field": "oral_intake", "gte": 3}, "पर्याप्त भोजन"),
        ],
        "follow_up": [{"day": 14, "kind": "Wound / suture review"}, {"day": 42, "kind": "Orthopaedic outpatient follow-up"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST + [{"code": "vte", "label": "VTE prophylaxis plan documented per local protocol"}],
        "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Ward nurse → orthopaedic resident → consultant, per local escalation policy",
    },
    {
        "code": "CARDIAC-CABG", "name": "Cardiac surgery (step-down ward) recovery", "specialty": "Cardiac surgery",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 120, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS + ["breathless", "chest_pain"],
        "milestones": [
            _m("SIT_OUT", "Sitting out of bed", "mobility", 1, {"field": "mobility_level", "gte": 1}, "बिस्तर से उठकर बैठना"),
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 1, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("WALK_ASSIST", "Walking with assistance", "mobility", 2, {"field": "mobility_level", "gte": 2}, "सहायता से चलना"),
            _m("DRAINS_OUT", "Chest drains removed", "devices", 3, None, "चेस्ट ड्रेन हटाए गए"),
            _m("INDEPENDENT", "Mobilising independently", "mobility", 5, {"field": "mobility_level", "gte": 3}, "स्वयं चलना"),
        ],
        "follow_up": [{"day": 10, "kind": "Wound review"}, {"day": 42, "kind": "Cardiac surgical follow-up"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST + [{"code": "cardiac_rehab", "label": "Cardiac rehabilitation referral"}],
        "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Step-down nurse → cardiac surgical resident → consultant, per local escalation policy",
    },
    {
        "code": "OBGYN-LSCS", "name": "Caesarean section / gynaecological surgery recovery", "specialty": "Obstetrics & gynaecology",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 240, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS + ["bleeding"],
        "milestones": [
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 0, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("WALK_ASSIST", "Walking with assistance", "mobility", 1, {"field": "mobility_level", "gte": 2}, "सहायता से चलना"),
            _m("CATHETER_OUT", "Urinary catheter removed, voiding", "devices", 1, None, "कैथेटर हटाया गया, पेशाब सामान्य"),
            _m("DIET", "Tolerating normal diet", "nutrition", 1, {"field": "oral_intake", "gte": 3}, "सामान्य भोजन"),
            _m("INDEPENDENT", "Mobilising independently", "mobility", 2, {"field": "mobility_level", "gte": 3}, "स्वयं चलना"),
        ],
        "follow_up": [{"day": 7, "kind": "Wound review"}, {"day": 42, "kind": "Postnatal / gynaecology follow-up"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST, "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Ward nurse → OBG resident → consultant, per local escalation policy",
    },
    {
        "code": "PAED-GEN", "name": "Paediatric surgery recovery", "specialty": "Paediatric surgery",
        "population": "paediatric",
        "observation_interval_min": {"PACU": 15, "WARD": 240, "HOME": 1440},
        "required_observations": ["hr", "spo2", "rr", "temp", "pain_score"],
        "pain_tools": ["FLACC", "FACES", "NRS"],
        "home_checkin_fields": ["pain_score", "ponv", "oral_intake", "mobility_level", "sleep_quality", "wound_status", "fever_reported"],
        "milestones": [
            _m("ORAL_FLUIDS", "Drinking fluids", "nutrition", 0, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ पी रहा/रही है"),
            _m("PLAY", "Back to usual play / walking", "mobility", 1, {"field": "mobility_level", "gte": 2}, "सामान्य खेल / चलना"),
            _m("DIET", "Eating usual diet", "nutrition", 1, {"field": "oral_intake", "gte": 3}, "सामान्य भोजन"),
            _m("PAIN_CONTROLLED", "Comfortable on oral analgesia", "pain", 1, None, "दवा से आराम"),
        ],
        "follow_up": [{"day": 7, "kind": "Paediatric surgical review"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST + [{"code": "guardian_teachback", "label": "Parent / guardian teach-back completed"}],
        "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Paediatric nurse → paediatric surgical resident → consultant, per local escalation policy",
        "paediatric_note": "Age-specific physiological reference ranges must be locally approved before any physiological rule is applied.",
    },
    {
        "code": "DAYCARE-AMB", "name": "Day-care / ambulatory surgery", "specialty": "Day-care & ambulatory surgery",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 60, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS,
        "milestones": [
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 0, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("WALK_ASSIST", "Walking steadily", "mobility", 0, {"field": "mobility_level", "gte": 2}, "स्थिर रूप से चलना"),
            _m("PONV_CONTROLLED", "No persistent nausea / vomiting", "symptoms", 0, {"field": "ponv", "lte": 1}, "लगातार उल्टी नहीं"),
            _m("VOIDED", "Passed urine (where required)", "devices", 0, None, "पेशाब किया"),
        ],
        "follow_up": [{"day": 1, "kind": "Next-day telephone call"}, {"day": 10, "kind": "Outpatient review"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST, "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Day-care nurse → anaesthesia / surgical resident → consultant, per local escalation policy",
    },
    {
        "code": "ONCO-MAJOR", "name": "Major oncological surgery recovery", "specialty": "Oncological surgery",
        "population": "adult",
        "observation_interval_min": {"PACU": 15, "WARD": 240, "HOME": 1440},
        "required_observations": ADULT_REQUIRED, "home_checkin_fields": HOME_FIELDS,
        "milestones": [
            _m("ORAL_FLUIDS", "Tolerating oral fluids", "nutrition", 1, {"field": "oral_intake", "gte": 2}, "तरल पदार्थ ले पा रहे हैं"),
            _m("SIT_OUT", "Sitting out of bed", "mobility", 1, {"field": "mobility_level", "gte": 1}, "बिस्तर से उठकर बैठना"),
            _m("WALK_ASSIST", "Walking with assistance", "mobility", 2, {"field": "mobility_level", "gte": 2}, "सहायता से चलना"),
            _m("DIET", "Tolerating light diet", "nutrition", 4, {"field": "oral_intake", "gte": 3}, "हल्का भोजन"),
            _m("MDT", "Histopathology / MDT plan communicated", "communication", 7, None, "एमडीटी योजना बताई गई"),
        ],
        "follow_up": [{"day": 10, "kind": "Wound review"}, {"day": 21, "kind": "Oncology MDT outpatient"}],
        "discharge_checklist": STD_DISCHARGE_CHECKLIST, "post_discharge_red_flags": COMMON_RED_FLAGS,
        "escalation_route": "Ward nurse → surgical oncology resident → consultant, per local escalation policy",
    },
]

PATHWAY_INDEX = {p["code"]: p for p in PATHWAYS}

# Patient-friendly education (illustrative wording; requires local clinical/patient-education review)
EDUCATION = {
    "en": [
        {"title": "Moving helps recovery", "body": "Getting up and walking as advised by your team helps your lungs, circulation and bowels recover."},
        {"title": "Eating and drinking", "body": "Start with sips of water and build up as your team advises. Tell your team if you cannot keep fluids down."},
        {"title": "Pain relief", "body": "Take pain medicines exactly as prescribed. Tell your team if pain stops you moving, breathing deeply or sleeping."},
        {"title": "Caring for your wound", "body": "Keep the dressing clean and dry as instructed. Report new redness, swelling, discharge or bleeding."},
        {"title": "When to get help", "body": "Use the contact numbers in this app if you develop any warning sign. In an emergency, go to the nearest emergency department."},
    ],
    "hi": [
        {"title": "चलना-फिरना स्वास्थ्य लाभ में मदद करता है", "body": "अपनी टीम की सलाह के अनुसार उठना और चलना आपके फेफड़ों, रक्त संचार और आंतों को ठीक होने में मदद करता है।"},
        {"title": "खाना और पीना", "body": "पानी के घूँट से शुरू करें और टीम की सलाह अनुसार बढ़ाएँ। यदि आप तरल पदार्थ नहीं रख पा रहे हैं तो टीम को बताएं।"},
        {"title": "दर्द से राहत", "body": "दर्द की दवाएं ठीक वैसे ही लें जैसे बताई गई हैं। यदि दर्द के कारण चलने, गहरी साँस लेने या सोने में कठिनाई हो तो टीम को बताएं।"},
        {"title": "घाव की देखभाल", "body": "पट्टी को बताए अनुसार साफ और सूखा रखें। नई लालिमा, सूजन, मवाद या खून आने की सूचना दें।"},
        {"title": "मदद कब लें", "body": "किसी भी चेतावनी संकेत पर इस ऐप में दिए गए संपर्क नंबरों का उपयोग करें। आपात स्थिति में नज़दीकी आपातकालीन विभाग जाएं।"},
    ],
}
