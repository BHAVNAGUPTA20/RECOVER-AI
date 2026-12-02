"""ABDM integration layer (ABHA, HIE-CM, HIP/HIU, HPR, HFR, FHIR).

Every adapter has a Mock implementation (DEMO MODE, fully in-process, synthetic)
and a Sandbox implementation that refuses to run until ABDM sandbox credentials
and onboarding are configured. There is no production implementation in this
codebase: production requires successful sandbox milestones (M1–M3), security
audit (WASA / safe-to-host) and NHA approval. See docs/ABDM_INTEGRATION.md.
"""
