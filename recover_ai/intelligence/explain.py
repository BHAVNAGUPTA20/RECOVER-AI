"""Standard, non-directive workflow wording attached to each prompt type.

Wording routes the concern to a human review workflow. It never states a
diagnosis, a probability or a treatment.
"""
WORKFLOW = {
    "physiology": ("Bring to the attention of the responsible nurse and resident for clinical review in line with "
                   "the local escalation policy. Verify the measurement if clinically appropriate. Diagnosis and "
                   "management decisions rest with the responsible clinician."),
    "trend": ("Review the trajectory at the bedside with the responsible team in line with the local escalation "
              "policy. The engine describes the direction of change only; it does not diagnose its cause."),
    "functional": ("Discuss functional recovery at the next clinical review (e.g. whether the current plan supports "
                   "mobilisation and intake). Any change to the plan is a clinical decision."),
    "symptom": ("Assess the reported symptom(s) and document the review. Escalate according to local policy."),
    "post_discharge": ("Clinical review of this home report by the responsible team, with contact to the patient "
                       "through the locally configured post-discharge pathway. The patient has been shown the "
                       "local contact and emergency information and has not been reassured by the system."),
    "data": ("Complete the overdue / missing assessment. Missing data is shown explicitly and is never "
             "interpreted as normal."),
    "pathway": ("Review progress against the pathway at the next clinical round. Pathway templates describe typical "
                "timing only; individual plans may differ."),
    "paediatric": ("Use age-appropriate clinical assessment and local paediatric policy. Adult thresholds are not "
                   "applied to children."),
}


def fmt_value(v, unit=""):
    if v is None:
        return "not recorded"
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f"{v} {unit}".strip()
