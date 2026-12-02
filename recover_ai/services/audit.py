"""Append-only, hash-chained audit trail.

Each record's hash covers its content plus the previous record's hash, so any
modification or deletion of a historical row is detectable by ``verify_chain``.
The ORM additionally refuses UPDATE/DELETE on ``AuditLog`` and no API exposes
write access. For PostgreSQL deployments the docs provide SQL to revoke
UPDATE/DELETE at the database level as well.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any, Optional

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from ..models import AuditLog, utcnow

GENESIS = "0" * 64


def _digest(prev_hash: str, payload: dict[str, Any]) -> str:
    body = json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    return hashlib.sha256((prev_hash + body).encode("utf-8")).hexdigest()


def _payload(rec: AuditLog) -> dict[str, Any]:
    return {
        "tenant_id": rec.tenant_id, "at": rec.at.isoformat(), "actor_id": rec.actor_id,
        "actor_role": rec.actor_role, "action": rec.action, "resource_type": rec.resource_type,
        "resource_id": rec.resource_id, "patient_id": rec.patient_id, "outcome": rec.outcome,
        "detail": rec.detail or {}, "ip": rec.ip,
    }


def record(
    db: Session,
    action: str,
    *,
    user=None,
    tenant_id: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    patient_id: Optional[str] = None,
    outcome: str = "success",
    detail: Optional[dict[str, Any]] = None,
    ip: Optional[str] = None,
    commit: bool = False,
) -> AuditLog:
    if db.bind is not None and db.bind.dialect.name == "postgresql":  # serialise chain writers
        db.execute(text("SELECT pg_advisory_xact_lock(424242)"))
    prev = db.execute(select(AuditLog.hash).order_by(AuditLog.id.desc()).limit(1)).scalar()
    rec = AuditLog(
        tenant_id=tenant_id if tenant_id is not None else getattr(user, "tenant_id", None),
        at=utcnow(),
        actor_id=getattr(user, "id", None),
        actor_role=getattr(user, "role", None),
        action=action,
        resource_type=resource_type,
        resource_id=resource_id,
        patient_id=patient_id,
        outcome=outcome,
        detail=detail or {},
        ip=ip,
        prev_hash=prev or GENESIS,
    )
    rec.hash = _digest(rec.prev_hash, _payload(rec))
    db.add(rec)
    db.flush()
    if commit:
        db.commit()
    return rec


def verify_chain(db: Session) -> dict[str, Any]:
    prev = GENESIS
    count = 0
    for rec in db.execute(select(AuditLog).order_by(AuditLog.id)).scalars():
        count += 1
        if rec.prev_hash != prev or _digest(rec.prev_hash, _payload(rec)) != rec.hash:
            return {"valid": False, "records_checked": count, "first_invalid_id": rec.id}
        prev = rec.hash
    return {"valid": True, "records_checked": count, "first_invalid_id": None}
