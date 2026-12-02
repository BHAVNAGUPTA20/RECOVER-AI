"""Background jobs. A lightweight in-process scheduler runs periodic sweeps; for
multi-instance production deployments run ``python app.py --run-jobs`` as a
single dedicated worker (or move to Celery/RQ) and disable in-process jobs."""
from __future__ import annotations

import asyncio
import logging

from sqlalchemy import select

from .core.db import SessionLocal
from .models import AuthSession, Encounter, utcnow
from .services.clinical import run_engine, sync_tasks

log = logging.getLogger("recover.jobs")


def sweep_once() -> dict:
    """Re-evaluate every active encounter (overdue detection, task routing) and expire sessions."""
    db = SessionLocal()
    created = 0
    try:
        for enc in db.execute(select(Encounter).where(Encounter.status == "active")).scalars():
            created += len(sync_tasks(db, enc, run_engine(db, enc)))
        now = utcnow()
        for s in db.execute(select(AuthSession).where(AuthSession.revoked_at.is_(None), AuthSession.expires_at < now)).scalars():
            s.revoked_at = now
        db.commit()
    finally:
        db.close()
    return {"tasks_created": created}


async def scheduler(interval: int) -> None:
    while True:
        try:
            out = await asyncio.to_thread(sweep_once)
            if out["tasks_created"]:
                log.info("sweep", extra={"tasks_created": out["tasks_created"]})
        except Exception:  # pragma: no cover
            log.exception("background sweep failed")
        await asyncio.sleep(interval)
