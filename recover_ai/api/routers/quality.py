"""Quality and research analytics with de-identified export."""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from ...core.db import get_db
from ...models import Encounter, User
from ...services import audit
from ...services.analytics import export_csv, quality
from ..deps import client_ip, require

router = APIRouter(prefix="/api/quality", tags=["quality & research"])


def _filters(specialty, pathway, age_group, care_setting, date_from, date_to, pod_max):
    return {"specialty": specialty, "pathway": pathway, "age_group": age_group, "care_setting": care_setting,
            "date_from": date_from, "date_to": date_to, "pod_max": pod_max}


@router.get("/metrics")
def metrics(request: Request, specialty: Optional[str] = None, pathway: Optional[str] = None,
            age_group: Optional[Literal["0–17", "18–64", "65+"]] = None, care_setting: Optional[str] = None,
            date_from: Optional[datetime] = None, date_to: Optional[datetime] = None, pod_max: Optional[int] = None,
            user: User = Depends(require("quality.read")), db: Session = Depends(get_db)):
    f = _filters(specialty, pathway, age_group, care_setting, date_from, date_to, pod_max)
    out = quality(db, user.tenant_id, f)
    encs = db.execute(select(Encounter).where(Encounter.tenant_id == user.tenant_id)).scalars().all()
    out["filter_options"] = {"specialty": sorted({e.specialty for e in encs}), "pathway": sorted({e.pathway_code for e in encs}),
                             "age_group": ["0–17", "18–64", "65+"], "care_setting": ["PACU", "WARD", "HOME", "CLOSED"]}
    audit.record(db, "quality.view", user=user, detail={"filters": out["filters"]}, ip=client_ip(request), commit=True)
    return out


@router.get("/export.csv")
def export(request: Request, specialty: Optional[str] = None, pathway: Optional[str] = None,
           age_group: Optional[Literal["0–17", "18–64", "65+"]] = None, care_setting: Optional[str] = None,
           date_from: Optional[datetime] = None, date_to: Optional[datetime] = None, pod_max: Optional[int] = None,
           user: User = Depends(require("quality.export")), db: Session = Depends(get_db)):
    f = _filters(specialty, pathway, age_group, care_setting, date_from, date_to, pod_max)
    salt = secrets.token_hex(16)  # per-export salt: export IDs cannot be linked across exports
    text, n, excluded = export_csv(db, user.tenant_id, f, salt)
    audit.record(db, "data.export", user=user, detail={"rows": n, "excluded_no_research_consent": excluded,
                                                       "level": "de-identified", "filters": {k: str(v) for k, v in f.items() if v}},
                 ip=client_ip(request), commit=True)
    header = ("# RECOVER AI de-identified export. SYNTHETIC DEMONSTRATION DATA. Direct identifiers removed; dates generalised "
              f"to month; age banded. Rows excluded (no active research consent): {excluded}.\n")
    return Response(header + text, media_type="text/csv",
                    headers={"Content-Disposition": "attachment; filename=recover-ai-quality-export.csv"})
