"""Authentication: login/logout, session, password change and reset."""
from __future__ import annotations

from datetime import timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.config import VERSION, get_settings
from ...core.db import get_db
from ...core.rbac import ROLES, permissions_for
from ...core.security import (PASSWORD_POLICY, hash_password, new_token, password_meets_policy, token_digest,
                              verify_password)
from ...models import AuthSession, DemoOutbox, PasswordResetToken, Patient, Tenant, User, utcnow
from ...services import audit
from ..deps import COOKIE_NAME, client_ip, current_user

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=80)
    password: str = Field(min_length=1, max_length=200)


def user_payload(db: Session, u: User) -> dict:
    t = db.get(Tenant, u.tenant_id) if u.tenant_id else None
    p = db.get(Patient, u.patient_id) if u.patient_id else None
    return {
        "id": u.id, "username": u.username, "display_name": u.display_name, "role": u.role,
        "role_label": ROLES.get(u.role, u.role), "tenant_id": u.tenant_id, "tenant_name": t.name if t else None,
        "governance_lead": u.governance_lead, "patient_id": u.patient_id,
        "preferred_language": p.preferred_language if p else "en",
        "must_change_password": u.must_change_password, "permissions": permissions_for(u),
        "session_idle_minutes": get_settings().session_idle_minutes, "demo_mode": get_settings().demo_mode,
        "version": VERSION, "hpr_status": u.hpr_status,
    }


@router.post("/login")
def login(body: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    u = db.execute(select(User).where(User.username == body.username.strip().lower())).scalars().first()
    now = utcnow()
    generic = HTTPException(401, "Invalid username or password")
    if u is None:
        audit.record(db, "auth.login_failed", detail={"username": body.username[:80]}, outcome="denied",
                     ip=client_ip(request), commit=True)
        raise generic
    if u.locked_until and u.locked_until > now:
        audit.record(db, "auth.login_locked", user=u, outcome="denied", ip=client_ip(request), commit=True)
        raise HTTPException(423, "Account temporarily locked after repeated failed attempts")
    if not u.is_active or not verify_password(body.password, u.password_hash):
        u.failed_logins += 1
        if u.failed_logins >= s.max_failed_logins:
            u.locked_until = now + timedelta(minutes=s.lockout_minutes)
            u.failed_logins = 0
        audit.record(db, "auth.login_failed", user=u, outcome="denied", ip=client_ip(request),
                     detail={"inactive": not u.is_active})
        db.commit()
        raise generic
    if u.tenant_id:
        t = db.get(Tenant, u.tenant_id)
        if t is None or not t.is_active:
            raise generic
    token = new_token()
    db.add(AuthSession(id=token_digest(token), user_id=u.id, created_at=now, last_seen_at=now,
                       expires_at=now + timedelta(hours=s.session_absolute_hours), ip=client_ip(request),
                       user_agent=(request.headers.get("user-agent") or "")[:250]))
    u.failed_logins, u.locked_until, u.last_login_at = 0, None, now
    audit.record(db, "auth.login", user=u, ip=client_ip(request))
    db.commit()
    response.set_cookie(COOKIE_NAME, token, httponly=True, samesite="strict", secure=s.cookie_secure,
                        max_age=s.session_absolute_hours * 3600, path="/")
    out = {"user": user_payload(db, u)}
    if request.headers.get("x-client") == "api":  # non-browser API clients receive a bearer token
        out["token"] = token
    return out


@router.post("/logout")
def logout(request: Request, response: Response, user: User = Depends(current_user), db: Session = Depends(get_db)):
    token = request.cookies.get(COOKIE_NAME) or request.headers.get("authorization", "")[7:]
    sess = db.get(AuthSession, token_digest(token)) if token else None
    if sess:
        sess.revoked_at = utcnow()
    audit.record(db, "auth.logout", user=user, ip=client_ip(request))
    db.commit()
    response.delete_cookie(COOKIE_NAME, path="/")
    return {"ok": True}


@router.get("/me")
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return user_payload(db, user)


class ChangePwIn(BaseModel):
    current_password: str
    new_password: str


@router.post("/password/change")
def change_password(body: ChangePwIn, request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not verify_password(body.current_password, user.password_hash):
        raise HTTPException(400, "Current password is incorrect")
    if not password_meets_policy(body.new_password):
        raise HTTPException(400, PASSWORD_POLICY)
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    audit.record(db, "auth.password_changed", user=user, ip=client_ip(request))
    db.commit()
    return {"ok": True}


class ResetRequestIn(BaseModel):
    username: str


@router.post("/password/reset-request")
def reset_request(body: ResetRequestIn, request: Request, db: Session = Depends(get_db)):
    """Always returns the same response (no account enumeration). In demo mode the reset
    link is written to the demo outbox instead of being emailed."""
    u = db.execute(select(User).where(User.username == body.username.strip().lower())).scalars().first()
    if u and u.is_active:
        token = new_token()
        db.add(PasswordResetToken(user_id=u.id, token_digest=token_digest(token), expires_at=utcnow() + timedelta(minutes=30)))
        db.add(DemoOutbox(tenant_id=u.tenant_id, recipient_user_id=u.id, subject="RECOVER AI password reset",
                          body=f"Use this one-time code within 30 minutes to reset your password: {token}"))
        audit.record(db, "auth.password_reset_requested", user=u, ip=client_ip(request))
        db.commit()
    return {"ok": True, "message": "If the account exists, reset instructions have been sent."}


class ResetIn(BaseModel):
    token: str
    new_password: str


@router.post("/password/reset")
def reset_password(body: ResetIn, request: Request, db: Session = Depends(get_db)):
    rec = db.execute(select(PasswordResetToken).where(PasswordResetToken.token_digest == token_digest(body.token))).scalars().first()
    if rec is None or rec.used_at or rec.expires_at < utcnow():
        raise HTTPException(400, "Reset code is invalid or expired")
    if not password_meets_policy(body.new_password):
        raise HTTPException(400, PASSWORD_POLICY)
    u = db.get(User, rec.user_id)
    u.password_hash = hash_password(body.new_password)
    u.must_change_password = False
    rec.used_at = utcnow()
    for sess in db.execute(select(AuthSession).where(AuthSession.user_id == u.id, AuthSession.revoked_at.is_(None))).scalars():
        sess.revoked_at = utcnow()
    audit.record(db, "auth.password_reset_completed", user=u, ip=client_ip(request))
    db.commit()
    return {"ok": True}


@router.get("/demo-accounts")
def demo_accounts(db: Session = Depends(get_db)):
    """Lists the fictional demo accounts (only when RECOVER_DEMO_MODE is on)."""
    if not get_settings().demo_mode:
        raise HTTPException(404, "Not available")
    from ...seed import DEMO_ACCOUNTS, DEMO_PASSWORD
    return {"password": DEMO_PASSWORD, "accounts": DEMO_ACCOUNTS,
            "notice": "SYNTHETIC DEMONSTRATION ENVIRONMENT — fictional accounts and fictional patients only."}


@router.get("/demo-outbox")
def demo_outbox(username: Optional[str] = None, db: Session = Depends(get_db)):
    if not get_settings().demo_mode:
        raise HTTPException(404, "Not available")
    q = select(DemoOutbox).order_by(DemoOutbox.created_at.desc()).limit(5)
    if username:
        u = db.execute(select(User).where(User.username == username.lower())).scalars().first()
        q = q.where(DemoOutbox.recipient_user_id == (u.id if u else "-"))
    return [{"subject": m.subject, "body": m.body, "created_at": m.created_at.isoformat()} for m in db.execute(q).scalars()]
