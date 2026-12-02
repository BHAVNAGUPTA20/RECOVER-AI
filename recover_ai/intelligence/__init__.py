"""Recover Intelligence Engine: modular, explainable, versioned review prompts.

Modules: A single_observation · B trends · C functional · D symptoms ·
E data_completeness · F/G milestones (tracking + pathway comparison) ·
H post_discharge · paediatric guardrail · I explain (standard workflow text).
"""
from .engine import TIERS, evaluate
from .types import EngineInput, EngineResult, Flag, RuleSetRef

__all__ = ["evaluate", "EngineInput", "EngineResult", "Flag", "RuleSetRef", "TIERS"]
