"""Authentication and permission dependencies (server-side enforcement)."""
from __future__ import annotations

from datetime import timedelta
from typing import Callable, Optional

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from ..core.config import get_settings
from ..core.db import get_db
from ..core.rbac import has_permission
from ..core.security import token_digest
from ..models import AuthSession, User, utcnow
from ..services import audit

COOKIE_NAME = "recover_session"
CSRF_HEADER = "x-requested-with"


def client_ip(request: Request) -> Optional[str]:
    return request.client.host if request.client else None


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    s = get_settings()
    token, via_cookie = None, False
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        token = auth[7:].strip()
    elif request.cookies.get(COOKIE_NAME):
        token, via_cookie = request.cookies[COOKIE_NAME], True
    if not token:
        raise HTTPException(401, "Not authenticated")
    sess = db.get(AuthSession, token_digest(token))
    now = utcnow()
    if sess is None or sess.revoked_at is not None or sess.expires_at < now:
        raise HTTPException(401, "Session expired")
    if sess.last_seen_at < now - timedelta(minutes=s.session_idle_minutes):
        sess.revoked_at = now
        db.commit()
        raise HTTPException(401, "Session timed out after inactivity")
    # CSRF defence for cookie-authenticated state changes (SameSite=Strict + custom header)
    if via_cookie and request.method not in {"GET", "HEAD", "OPTIONS"} and request.headers.get(CSRF_HEADER) != "recover":
        raise HTTPException(403, "Missing CSRF header")
    user = db.get(User, sess.user_id)
    if user is None or not user.is_active:
        raise HTTPException(401, "Account inactive")
    if (now - sess.last_seen_at).total_seconds() > 30:
        sess.last_seen_at = now
        db.commit()
    request.state.user = user
    return user


def require(*permissions: str) -> Callable[..., User]:
    def dep(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
        missing = [p for p in permissions if not has_permission(user, p)]
        if missing:
            audit.record(db, "permission.denied", user=user, outcome="denied",
                         detail={"required": list(permissions), "path": request.url.path}, ip=client_ip(request), commit=True)
            raise HTTPException(403, f"Your role ({user.role}) does not have permission: {', '.join(missing)}")
        return user
    return dep


def require_any(*permissions: str) -> Callable[..., User]:
    def dep(request: Request, user: User = Depends(current_user), db: Session = Depends(get_db)) -> User:
        if not any(has_permission(user, p) for p in permissions):
            audit.record(db, "permission.denied", user=user, outcome="denied",
                         detail={"required_any": list(permissions), "path": request.url.path}, ip=client_ip(request), commit=True)
            raise HTTPException(403, f"Your role ({user.role}) does not have permission for this action")
        return user
    return dep
