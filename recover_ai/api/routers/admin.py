"""Hospital administration: organisation, users, privacy operations, break-glass
review, audit (read-only) and operational analytics. Administrators have no
row-level access to clinical records."""
from __future__ import annotations

from datetime import datetime, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...core.rbac import ROLES, has_permission, permission_matrix
from ...core.security import PASSWORD_POLICY, hash_password, new_token, password_meets_policy, token_digest
from ...integrations.abdm.hfr_adapter import verify_hfr
from ...integrations.abdm.hpr_adapter import verify_hpr
from ...models import (AuditLog, AuthSession, BreachIncident, BreakGlassAccess, CaregiverLink, DataRightsRequest,
                       DemoOutbox, Department, Patient, PasswordResetToken, Tenant, User, Ward, WardAssignment, utcnow)
from ...services import audit
from ...services.analytics import operational
from ..deps import client_ip, current_user, require, require_any

router = APIRouter(prefix="/api/admin", tags=["hospital administration"])


def _tenant_scope(user: User, tenant_id: Optional[str]) -> str:
    if user.role == "system_admin":
        if not tenant_id:
            raise HTTPException(400, "tenant_id required for system administrators")
        return tenant_id
    return user.tenant_id


# ------------------------------------------------------------------ organisation
@router.get("/organisation")
def org(user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    t = db.get(Tenant, user.tenant_id)
    deps = db.execute(select(Department).where(Department.tenant_id == t.id)).scalars().all()
    wards = db.execute(select(Ward).where(Ward.tenant_id == t.id)).scalars().all()
    return {"tenant": {"id": t.id, "code": t.code, "name": t.name, "facility_type": t.facility_type, "city": t.city, "state": t.state,
                       "hfr_id": t.hfr_id, "hfr_status": t.hfr_status, "escalation_contacts": t.escalation_contacts,
                       "retention_policy": t.retention_policy, "data_origin": t.data_origin},
            "departments": [{"id": d.id, "name": d.name, "specialty": d.specialty} for d in deps],
            "wards": [{"id": w.id, "name": w.name, "care_setting": w.care_setting, "beds": w.beds, "department_id": w.department_id} for w in wards]}


class ContactIn(BaseModel):
    label: str = Field(min_length=2, max_length=80)
    phone: str = Field(min_length=3, max_length=30)
    hours: str = Field(min_length=2, max_length=60)
    emergency: bool = False


class OrgUpdate(BaseModel):
    escalation_contacts: Optional[list[ContactIn]] = None
    hfr_id: Optional[str] = Field(None, max_length=40)


@router.put("/organisation")
def update_org(body: OrgUpdate, request: Request, user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    t = db.get(Tenant, user.tenant_id)
    if body.escalation_contacts is not None:
        t.escalation_contacts = [c.model_dump() for c in body.escalation_contacts]
    out = {}
    if body.hfr_id:
        r = verify_hfr(body.hfr_id)
        t.hfr_id, t.hfr_status = body.hfr_id, r["status"]
        out["hfr"] = r
    audit.record(db, "org.update", user=user, resource_type="tenant", resource_id=t.id, detail=body.model_dump(), ip=client_ip(request))
    db.commit()
    return {"ok": True, **out}


class DepartmentIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    specialty: str = Field(min_length=2, max_length=80)


@router.post("/departments")
def add_department(body: DepartmentIn, request: Request, user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    d = Department(tenant_id=user.tenant_id, name=body.name, specialty=body.specialty)
    db.add(d)
    db.flush()
    audit.record(db, "org.department_create", user=user, resource_type="department", resource_id=d.id, detail=body.model_dump(), ip=client_ip(request))
    db.commit()
    return {"id": d.id}


class WardIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    care_setting: Literal["PACU", "WARD", "DAYCARE"]
    beds: int = Field(ge=1, le=200)
    department_id: Optional[str] = None


@router.post("/wards")
def add_ward(body: WardIn, request: Request, user: User = Depends(require("org.manage")), db: Session = Depends(get_db)):
    if body.department_id:
        d = db.get(Department, body.department_id)
        if d is None or d.tenant_id != user.tenant_id:
            raise HTTPException(400, "Unknown department")
    w = Ward(tenant_id=user.tenant_id, **body.model_dump())
    db.add(w)
    db.flush()
    audit.record(db, "org.ward_create", user=user, resource_type="ward", resource_id=w.id, detail=body.model_dump(), ip=client_ip(request))
    db.commit()
    return {"id": w.id}


# ------------------------------------------------------------------ users
def user_out(db: Session, u: User) -> dict:
    wards = [db.get(Ward, a.ward_id).name for a in db.execute(select(WardAssignment).where(WardAssignment.user_id == u.id)).scalars()]
    return {"id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role, "role_label": ROLES.get(u.role),
            "is_active": u.is_active, "governance_lead": u.governance_lead, "wards": wards, "hpr_id": u.hpr_id,
            "hpr_status": u.hpr_status, "last_login_at": u.last_login_at.isoformat() if u.last_login_at else None,
            "must_change_password": u.must_change_password}


@router.get("/users")
def users(tenant_id: Optional[str] = None, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    tid = _tenant_scope(user, tenant_id)
    return [user_out(db, u) for u in db.execute(select(User).where(User.tenant_id == tid).order_by(User.role, User.username)).scalars()]


class UserIn(BaseModel):
    username: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9._-]+$")
    display_name: str = Field(min_length=2, max_length=120)
    role: Literal["nurse", "resident", "consultant", "caregiver", "hospital_admin", "quality_officer", "patient"]
    temporary_password: str
    ward_ids: list[str] = Field(default_factory=list)
    governance_lead: bool = False
    hpr_id: Optional[str] = Field(None, max_length=40)
    patient_id: Optional[str] = None
    tenant_id: Optional[str] = None


@router.post("/users")
def create_user(body: UserIn, request: Request, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    tid = _tenant_scope(user, body.tenant_id)
    if not password_meets_policy(body.temporary_password):
        raise HTTPException(400, PASSWORD_POLICY)
    if db.execute(select(User.id).where(User.username == body.username)).first():
        raise HTTPException(409, "Username already exists")
    if body.role == "patient":
        p = db.get(Patient, body.patient_id) if body.patient_id else None
        if p is None or p.tenant_id != tid:
            raise HTTPException(400, "Patient accounts must link to a patient record in this hospital")
    u = User(tenant_id=tid, username=body.username, display_name=body.display_name, role=body.role,
             password_hash=hash_password(body.temporary_password), must_change_password=True,
             governance_lead=body.governance_lead and body.role == "consultant", patient_id=body.patient_id if body.role == "patient" else None)
    if body.hpr_id:
        u.hpr_id, u.hpr_status = body.hpr_id, verify_hpr(body.hpr_id)["status"]
    db.add(u)
    db.flush()
    for wid in body.ward_ids:
        w = db.get(Ward, wid)
        if w is None or w.tenant_id != tid:
            raise HTTPException(400, "Unknown ward")
        db.add(WardAssignment(tenant_id=tid, user_id=u.id, ward_id=wid))
    audit.record(db, "user.create", user=user, tenant_id=tid, resource_type="user", resource_id=u.id,
                 detail={"username": u.username, "role": u.role, "wards": body.ward_ids}, ip=client_ip(request))
    db.commit()
    return user_out(db, u)


def _managed_user(db, actor, uid) -> User:
    u = db.get(User, uid)
    if u is None or (actor.role != "system_admin" and u.tenant_id != actor.tenant_id):
        raise HTTPException(404, "User not found")
    if u.id == actor.id:
        raise HTTPException(400, "You cannot change your own account here")
    return u


@router.post("/users/{uid}/deactivate")
def deactivate(uid: str, request: Request, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    u = _managed_user(db, user, uid)
    u.is_active, u.deactivated_at = False, utcnow()
    for s in db.execute(select(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))).scalars():
        s.revoked_at = utcnow()
    audit.record(db, "user.deactivate", user=user, tenant_id=u.tenant_id, resource_type="user", resource_id=u.id, ip=client_ip(request))
    db.commit()
    return {"ok": True}


@router.post("/users/{uid}/reactivate")
def reactivate(uid: str, request: Request, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    u = _managed_user(db, user, uid)
    u.is_active, u.deactivated_at = True, None
    audit.record(db, "user.reactivate", user=user, tenant_id=u.tenant_id, resource_type="user", resource_id=u.id, ip=client_ip(request))
    db.commit()
    return {"ok": True}


@router.post("/users/{uid}/reset-password")
def admin_reset(uid: str, request: Request, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    u = _managed_user(db, user, uid)
    token = new_token()
    db.add(PasswordResetToken(user_id=u.id, token_digest=token_digest(token), expires_at=utcnow() + timedelta(minutes=30), created_by=user.id))
    db.add(DemoOutbox(tenant_id=u.tenant_id, recipient_user_id=u.id, subject="RECOVER AI password reset (initiated by administrator)",
                      body=f"One-time reset code (30 minutes): {token}"))
    audit.record(db, "user.password_reset_issued", user=user, tenant_id=u.tenant_id, resource_type="user", resource_id=u.id, ip=client_ip(request))
    db.commit()
    return {"ok": True, "message": "Reset code delivered to the user's registered channel (demo outbox in this environment)."}


class WardsIn(BaseModel):
    ward_ids: list[str]


@router.put("/users/{uid}/wards")
def set_wards(uid: str, body: WardsIn, request: Request, user: User = Depends(require("user.manage")), db: Session = Depends(get_db)):
    u = _managed_user(db, user, uid)
    for a in db.execute(select(WardAssignment).where(WardAssignment.user_id == u.id)).scalars():
        db.delete(a)
    for wid in body.ward_ids:
        w = db.get(Ward, wid)
        if w is None or w.tenant_id != u.tenant_id:
            raise HTTPException(400, "Unknown ward")
        db.add(WardAssignment(tenant_id=u.tenant_id, user_id=u.id, ward_id=wid))
    audit.record(db, "user.permissions_change", user=user, tenant_id=u.tenant_id, resource_type="user", resource_id=u.id,
                 detail={"ward_ids": body.ward_ids}, ip=client_ip(request))
    db.commit()
    return {"ok": True}


@router.get("/permission-matrix")
def matrix(user: User = Depends(current_user)):
    return permission_matrix()


# ------------------------------------------------------------------ caregiver / guardian verification
@router.get("/guardian-verifications")
def guardian_list(user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    out = []
    for l in db.execute(select(CaregiverLink).where(CaregiverLink.tenant_id == user.tenant_id, CaregiverLink.is_guardian.is_(True))).scalars():
        cg, p = db.get(User, l.caregiver_user_id), db.get(Patient, l.patient_id)
        out.append({"id": l.id, "guardian": cg.display_name, "patient_mrn": p.mrn, "relationship": l.relationship_label,
                    "verification_status": l.verification_status, "verification_method": l.verification_method,
                    "verified_at": l.verified_at.isoformat() if l.verified_at else None})
    return out


class VerifyIn(BaseModel):
    method: str = Field(min_length=5, max_length=120)


@router.post("/guardian-verifications/{lid}/verify")
def guardian_verify(lid: str, body: VerifyIn, request: Request, user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    l = db.get(CaregiverLink, lid)
    if l is None or l.tenant_id != user.tenant_id or not l.is_guardian:
        raise HTTPException(404, "Not found")
    l.verification_status, l.verification_method, l.verified_by, l.verified_at = "verified", body.method, user.id, utcnow()
    if "manage_consents" not in (l.scopes or []):
        l.scopes = list(l.scopes or []) + ["manage_consents"]
    audit.record(db, "guardian.verify", user=user, resource_type="caregiver_link", resource_id=l.id, patient_id=l.patient_id,
                 detail={"method": body.method}, ip=client_ip(request))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ privacy operations
@router.get("/rights-requests")
def rights(user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    return [{"id": r.id, "type": r.request_type, "details": r.details, "status": r.status, "response": r.response,
             "patient_mrn": db.get(Patient, r.patient_id).mrn, "created_at": r.created_at.isoformat(),
             "due_by": r.due_by.isoformat() if r.due_by else None, "overdue": bool(r.due_by and r.due_by < utcnow() and r.status not in {"completed", "rejected"})}
            for r in db.execute(select(DataRightsRequest).where(DataRightsRequest.tenant_id == user.tenant_id)
                                .order_by(DataRightsRequest.created_at.desc())).scalars()]


class RightsUpdate(BaseModel):
    status: Literal["in_review", "completed", "rejected"]
    response: str = Field(min_length=5, max_length=4000)


@router.post("/rights-requests/{rid}")
def handle_rights(rid: str, body: RightsUpdate, request: Request, user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    r = db.get(DataRightsRequest, rid)
    if r is None or r.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    r.status, r.response, r.handled_by, r.handled_at = body.status, body.response, user.id, utcnow()
    audit.record(db, "rights.handle", user=user, resource_type="rights_request", resource_id=r.id, patient_id=r.patient_id,
                 detail={"status": body.status, "type": r.request_type}, ip=client_ip(request))
    db.commit()
    return {"ok": True}


class BreachIn(BaseModel):
    title: str = Field(min_length=5, max_length=200)
    description: str = Field(min_length=10, max_length=4000)
    discovered_at: datetime
    affected_estimate: Optional[int] = Field(None, ge=0)


def breach_out(b: BreachIncident) -> dict:
    deadline = b.discovered_at + timedelta(hours=72)
    return {"id": b.id, "title": b.title, "description": b.description, "status": b.status, "severity": b.severity,
            "discovered_at": b.discovered_at.isoformat(), "affected_estimate": b.affected_estimate,
            "containment_actions": b.containment_actions, "timeline": b.timeline,
            "board_intimated_at": b.board_intimated_at.isoformat() if b.board_intimated_at else None,
            "board_report_at": b.board_report_at.isoformat() if b.board_report_at else None,
            "principals_notified_at": b.principals_notified_at.isoformat() if b.principals_notified_at else None,
            "detailed_report_deadline": deadline.isoformat(),
            "hours_remaining": round((deadline - utcnow()).total_seconds() / 3600, 1)}


@router.get("/breaches")
def breaches(user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    return [breach_out(b) for b in db.execute(select(BreachIncident).where(BreachIncident.tenant_id == user.tenant_id)
                                               .order_by(BreachIncident.created_at.desc())).scalars()]


@router.post("/breaches")
def new_breach(body: BreachIn, request: Request, user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    b = BreachIncident(tenant_id=user.tenant_id, title=body.title, description=body.description,
                       discovered_at=body.discovered_at.replace(tzinfo=None), reported_by=user.id, affected_estimate=body.affected_estimate,
                       timeline=[{"at": utcnow().isoformat(), "event": "Incident recorded", "by": user.display_name}])
    db.add(b)
    db.flush()
    audit.record(db, "breach.record", user=user, resource_type="breach", resource_id=b.id, ip=client_ip(request))
    db.commit()
    return breach_out(b)


class BreachStep(BaseModel):
    step: Literal["assess", "contain", "intimate_board", "notify_principals", "board_report", "close"]
    note: str = Field(min_length=3, max_length=4000)
    severity: Optional[Literal["low", "medium", "high", "critical"]] = None


@router.post("/breaches/{bid}/step")
def breach_step(bid: str, body: BreachStep, request: Request, user: User = Depends(require("privacy.manage")), db: Session = Depends(get_db)):
    b = db.get(BreachIncident, bid)
    if b is None or b.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    now = utcnow()
    if body.step == "assess" and body.severity:
        b.severity = body.severity
    elif body.step == "contain":
        b.containment_actions, b.status = body.note, "contained"
    elif body.step == "intimate_board":
        b.board_intimated_at = now
    elif body.step == "notify_principals":
        b.principals_notified_at = now
    elif body.step == "board_report":
        b.board_report_at, b.status = now, "board_notified"
    elif body.step == "close":
        b.status = "closed"
    b.timeline = list(b.timeline or []) + [{"at": now.isoformat(), "event": body.step, "note": body.note, "by": user.display_name}]
    audit.record(db, "breach.step", user=user, resource_type="breach", resource_id=b.id, detail={"step": body.step}, ip=client_ip(request))
    db.commit()
    return breach_out(b)


# ------------------------------------------------------------------ break-glass review
@router.get("/break-glass")
def bg_list(user: User = Depends(require("breakglass.review")), db: Session = Depends(get_db)):
    out = []
    for g in db.execute(select(BreakGlassAccess).where(BreakGlassAccess.tenant_id == user.tenant_id)
                        .order_by(BreakGlassAccess.granted_at.desc())).scalars():
        u, p = db.get(User, g.user_id), db.get(Patient, g.patient_id)
        out.append({"id": g.id, "user": u.display_name, "role": u.role, "patient_mrn": p.mrn, "justification": g.justification,
                    "granted_at": g.granted_at.isoformat(), "expires_at": g.expires_at.isoformat(),
                    "review_outcome": g.review_outcome, "review_note": g.review_note})
    return out


class BgReview(BaseModel):
    outcome: Literal["appropriate", "inappropriate", "needs_follow_up"]
    note: str = Field(min_length=3, max_length=2000)


@router.post("/break-glass/{gid}/review")
def bg_review(gid: str, body: BgReview, request: Request, user: User = Depends(require("breakglass.review")), db: Session = Depends(get_db)):
    g = db.get(BreakGlassAccess, gid)
    if g is None or g.tenant_id != user.tenant_id:
        raise HTTPException(404, "Not found")
    g.reviewed_by, g.reviewed_at, g.review_outcome, g.review_note = user.id, utcnow(), body.outcome, body.note
    audit.record(db, "breakglass.review", user=user, resource_type="break_glass", resource_id=g.id, patient_id=g.patient_id,
                 detail={"outcome": body.outcome}, ip=client_ip(request))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ audit (read-only)
@router.get("/audit")
def audit_list(request: Request, action: Optional[str] = None, limit: int = Query(200, le=1000), tenant_id: Optional[str] = None,
               user: User = Depends(require_any("audit.read_tenant", "audit.read_all")), db: Session = Depends(get_db)):
    q = select(AuditLog).order_by(AuditLog.id.desc()).limit(limit)
    if not has_permission(user, "audit.read_all"):
        q = q.where(AuditLog.tenant_id == user.tenant_id)
    elif tenant_id:
        q = q.where(AuditLog.tenant_id == tenant_id)
    if action:
        q = q.where(AuditLog.action.like(f"{action}%"))
    names = {}

    def nm(uid):
        if uid and uid not in names:
            u = db.get(User, uid)
            names[uid] = u.username if u else uid
        return names.get(uid)
    rows = [{"id": a.id, "at": a.at.isoformat(), "actor": nm(a.actor_id), "role": a.actor_role, "action": a.action,
             "resource_type": a.resource_type, "resource_id": a.resource_id, "patient_id": a.patient_id, "outcome": a.outcome,
             "detail": a.detail, "hash": a.hash[:12]} for a in db.execute(q).scalars()]
    audit.record(db, "audit.view", user=user, detail={"filter": action, "rows": len(rows)}, ip=client_ip(request), commit=True)
    return rows


@router.get("/audit/verify")
def audit_verify(user: User = Depends(require_any("audit.read_tenant", "audit.read_all")), db: Session = Depends(get_db)):
    return audit.verify_chain(db)


# ------------------------------------------------------------------ analytics
@router.get("/analytics/operational")
def ops(request: Request, department_id: Optional[str] = None, user: User = Depends(require("analytics.operational")),
        db: Session = Depends(get_db)):
    out = operational(db, user.tenant_id, department_id)
    out["departments"] = [{"id": d.id, "name": d.name} for d in db.execute(select(Department).where(Department.tenant_id == user.tenant_id)).scalars()]
    audit.record(db, "analytics.operational_view", user=user, detail={"department_id": department_id}, ip=client_ip(request), commit=True)
    return out
