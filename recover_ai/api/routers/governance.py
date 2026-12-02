"""Clinical governance: versioned rule sets and pathways.

Workflow: draft (consultant proposes) → pending_approval → active (approved by a
*different* consultant flagged as governance lead) → retired. Nurses and
residents cannot propose or approve. Every change is audited and versioned;
the previous active version is retired, never overwritten.
"""
from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...models import Pathway, RuleSet, User, utcnow
from ...services import audit
from ..deps import client_ip, current_user, require

router = APIRouter(prefix="/api/governance", tags=["clinical governance"])


def _name(db, uid):
    u = db.get(User, uid) if uid else None
    return u.display_name if u else None


def rs_out(db, r: RuleSet) -> dict[str, Any]:
    return {"id": r.id, "code": r.code, "population": r.population, "version": r.version, "status": r.status,
            "demo_only": r.demo_only, "rules": r.rules, "created_by": _name(db, r.created_by), "created_at": r.created_at.isoformat(),
            "approved_by": _name(db, r.approved_by), "approved_at": r.approved_at.isoformat() if r.approved_at else None,
            "change_note": r.change_note}


def pw_out(db, p: Pathway) -> dict[str, Any]:
    return {"id": p.id, "code": p.code, "name": p.name, "specialty": p.specialty, "version": p.version, "status": p.status,
            "demo_only": p.demo_only, "definition": p.definition, "created_by": _name(db, p.created_by),
            "approved_by": _name(db, p.approved_by), "approved_at": p.approved_at.isoformat() if p.approved_at else None,
            "change_note": p.change_note}


@router.get("/rulesets")
def list_rulesets(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role not in {"consultant", "resident", "nurse", "quality_officer", "hospital_admin"}:
        raise HTTPException(403, "Not available for this role")
    return [rs_out(db, r) for r in db.execute(select(RuleSet).where(RuleSet.tenant_id == user.tenant_id)
                                               .order_by(RuleSet.code, RuleSet.version.desc())).scalars()]


@router.get("/pathways")
def list_pathways(user: User = Depends(current_user), db: Session = Depends(get_db)):
    if user.role not in {"consultant", "resident", "nurse", "quality_officer", "hospital_admin"}:
        raise HTTPException(403, "Not available for this role")
    return [pw_out(db, p) for p in db.execute(select(Pathway).where(Pathway.tenant_id == user.tenant_id)
                                               .order_by(Pathway.code, Pathway.version.desc())).scalars()]


class RuleSetProposal(BaseModel):
    code: str = Field(min_length=3, max_length=40)
    population: Literal["adult", "paediatric"]
    rules: dict[str, Any]
    change_note: str = Field(min_length=10, max_length=4000)


def validate_rules(population: str, rules: dict[str, Any]) -> list[str]:
    errs = []
    if population == "adult":
        for r in rules.get("single", []):
            if not {"id", "param", "op", "value", "label"} <= set(r):
                errs.append(f"Single rule missing fields: {r}")
            elif r["op"] not in {">=", ">", "<=", "<"}:
                errs.append(f"Invalid operator in {r['id']}")
        for r in rules.get("trend", []):
            if not {"id", "param", "direction", "delta", "window_h", "label"} <= set(r):
                errs.append(f"Trend rule missing fields: {r}")
    else:
        bands = rules.get("age_bands", [])
        if not bands:
            errs.append("Paediatric rule set requires at least one locally approved age band with reference ranges")
        for b in bands:
            if not {"min_age", "max_age", "ranges"} <= set(b) or not b.get("ranges"):
                errs.append(f"Age band incomplete: {b}")
                continue
            for p, rng in b["ranges"].items():
                if not (isinstance(rng, list) and len(rng) == 2 and rng[0] < rng[1]):
                    errs.append(f"Invalid range for {p} in band {b['min_age']}-{b['max_age']}")
    return errs


@router.post("/rulesets")
def propose_ruleset(body: RuleSetProposal, request: Request, user: User = Depends(require("governance.propose")),
                    db: Session = Depends(get_db)):
    errs = validate_rules(body.population, body.rules)
    if errs:
        raise HTTPException(400, {"message": "Rule set failed validation", "errors": errs})
    v = (db.execute(select(func.max(RuleSet.version)).where(RuleSet.tenant_id == user.tenant_id, RuleSet.code == body.code)).scalar() or 0) + 1
    r = RuleSet(tenant_id=user.tenant_id, code=body.code, population=body.population, version=v, status="pending_approval",
                demo_only=True, rules=body.rules, created_by=user.id, change_note=body.change_note)
    db.add(r)
    db.flush()
    audit.record(db, "governance.ruleset_propose", user=user, resource_type="ruleset", resource_id=r.id,
                 detail={"code": r.code, "version": v}, ip=client_ip(request))
    db.commit()
    return rs_out(db, r)


class ApproveIn(BaseModel):
    decision: Literal["approve", "reject"]
    note: str = Field(min_length=5, max_length=2000)


@router.post("/rulesets/{rid}/decision")
def decide_ruleset(rid: str, body: ApproveIn, request: Request, user: User = Depends(require("governance.approve")),
                   db: Session = Depends(get_db)):
    r = db.get(RuleSet, rid)
    if r is None or r.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    if r.status != "pending_approval":
        raise HTTPException(409, f"Rule set is {r.status}")
    if r.created_by == user.id:
        raise HTTPException(403, "Two-person rule: the proposer cannot approve their own rule set")
    if body.decision == "reject":
        r.status = "rejected"
    else:
        errs = validate_rules(r.population, r.rules)
        if errs:
            raise HTTPException(400, {"message": "Cannot approve", "errors": errs})
        for old in db.execute(select(RuleSet).where(RuleSet.tenant_id == r.tenant_id, RuleSet.population == r.population,
                                                    RuleSet.status == "active")).scalars():
            old.status = "retired"
        r.status, r.approved_by, r.approved_at = "active", user.id, utcnow()
    r.change_note = (r.change_note or "") + f"\n[{body.decision} by {user.display_name}] {body.note}"
    audit.record(db, f"governance.ruleset_{body.decision}", user=user, resource_type="ruleset", resource_id=r.id,
                 detail={"code": r.code, "version": r.version}, ip=client_ip(request))
    db.commit()
    return rs_out(db, r)


class PathwayProposal(BaseModel):
    base_pathway_id: str
    definition: dict[str, Any]
    change_note: str = Field(min_length=10, max_length=4000)


@router.post("/pathways")
def propose_pathway(body: PathwayProposal, request: Request, user: User = Depends(require("governance.propose")),
                    db: Session = Depends(get_db)):
    base = db.get(Pathway, body.base_pathway_id)
    if base is None or base.tenant_id != user.tenant_id:
        raise HTTPException(404, "Base pathway not found")
    if not isinstance(body.definition.get("milestones"), list) or not body.definition.get("observation_interval_min"):
        raise HTTPException(400, "Definition requires milestones and observation_interval_min")
    v = (db.execute(select(func.max(Pathway.version)).where(Pathway.tenant_id == user.tenant_id, Pathway.code == base.code)).scalar() or 0) + 1
    p = Pathway(tenant_id=user.tenant_id, code=base.code, name=base.name, specialty=base.specialty, version=v,
                status="pending_approval", demo_only=True, definition=body.definition, created_by=user.id, change_note=body.change_note)
    db.add(p)
    db.flush()
    audit.record(db, "governance.pathway_propose", user=user, resource_type="pathway", resource_id=p.id,
                 detail={"code": p.code, "version": v}, ip=client_ip(request))
    db.commit()
    return pw_out(db, p)


@router.post("/pathways/{pid}/decision")
def decide_pathway(pid: str, body: ApproveIn, request: Request, user: User = Depends(require("governance.approve")),
                   db: Session = Depends(get_db)):
    p = db.get(Pathway, pid)
    if p is None or p.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    if p.status != "pending_approval":
        raise HTTPException(409, f"Pathway is {p.status}")
    if p.created_by == user.id:
        raise HTTPException(403, "Two-person rule: the proposer cannot approve their own pathway")
    if body.decision == "approve":
        for old in db.execute(select(Pathway).where(Pathway.tenant_id == p.tenant_id, Pathway.code == p.code,
                                                    Pathway.status == "active")).scalars():
            old.status = "retired"
        p.status, p.approved_by, p.approved_at = "active", user.id, utcnow()
    else:
        p.status = "rejected"
    p.change_note = (p.change_note or "") + f"\n[{body.decision} by {user.display_name}] {body.note}"
    audit.record(db, f"governance.pathway_{body.decision}", user=user, resource_type="pathway", resource_id=p.id,
                 detail={"code": p.code, "version": p.version}, ip=client_ip(request))
    db.commit()
    return pw_out(db, p)
