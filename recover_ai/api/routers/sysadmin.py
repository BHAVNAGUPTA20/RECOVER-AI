"""Platform administration: tenants (hospitals) and platform audit."""
from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...core.security import PASSWORD_POLICY, hash_password, password_meets_policy
from ...models import Encounter, IntegrationConfig, Patient, Tenant, User
from ...services import audit
from ...seed import seed_governance_for_tenant
from ..deps import client_ip, require

router = APIRouter(prefix="/api/sysadmin", tags=["platform administration"])


@router.get("/tenants")
def tenants(user: User = Depends(require("tenant.manage")), db: Session = Depends(get_db)):
    out = []
    for t in db.execute(select(Tenant).order_by(Tenant.created_at)).scalars():
        out.append({"id": t.id, "code": t.code, "name": t.name, "city": t.city, "state": t.state, "is_active": t.is_active,
                    "data_origin": t.data_origin, "created_at": t.created_at.isoformat(),
                    "users": db.execute(select(func.count(User.id)).where(User.tenant_id == t.id)).scalar(),
                    "patients": db.execute(select(func.count(Patient.id)).where(Patient.tenant_id == t.id)).scalar(),
                    "episodes": db.execute(select(func.count(Encounter.id)).where(Encounter.tenant_id == t.id)).scalar()})
    return out


class TenantIn(BaseModel):
    code: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9-]+$")
    name: str = Field(min_length=3, max_length=200)
    city: Optional[str] = None
    state: Optional[str] = None
    facility_type: str = "Tertiary teaching hospital"
    admin_username: str = Field(min_length=3, max_length=80, pattern=r"^[a-z0-9._-]+$")
    admin_display_name: str = Field(min_length=2, max_length=120)
    admin_temporary_password: str


@router.post("/tenants")
def create_tenant(body: TenantIn, request: Request, user: User = Depends(require("tenant.manage")), db: Session = Depends(get_db)):
    if db.execute(select(Tenant.id).where(Tenant.code == body.code)).first():
        raise HTTPException(409, "Tenant code exists")
    if db.execute(select(User.id).where(User.username == body.admin_username)).first():
        raise HTTPException(409, "Admin username exists")
    if not password_meets_policy(body.admin_temporary_password):
        raise HTTPException(400, PASSWORD_POLICY)
    t = Tenant(code=body.code, name=body.name, city=body.city, state=body.state, facility_type=body.facility_type,
               data_origin="synthetic", escalation_contacts=[],
               retention_policy={"clinical_records": "Per applicable medical-records retention law and institutional policy — to be configured",
                                 "audit_logs_years": 7})
    db.add(t)
    db.flush()
    admin = User(tenant_id=t.id, username=body.admin_username, display_name=body.admin_display_name, role="hospital_admin",
                 password_hash=hash_password(body.admin_temporary_password), must_change_password=True)
    db.add(admin)
    seed_governance_for_tenant(db, t)
    db.add(IntegrationConfig(tenant_id=t.id, system="ABDM", mode="mock", lifecycle_stage="mock_mode"))
    db.add(IntegrationConfig(tenant_id=t.id, system="HMIS", mode="mock", lifecycle_stage="mock_mode"))
    audit.record(db, "tenant.create", user=user, tenant_id=t.id, resource_type="tenant", resource_id=t.id,
                 detail={"code": t.code, "admin": admin.username}, ip=client_ip(request))
    db.commit()
    return {"id": t.id, "code": t.code, "admin_user_id": admin.id}
