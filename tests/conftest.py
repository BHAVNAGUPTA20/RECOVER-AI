import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_TMP = tempfile.mkdtemp(prefix="recover_test_")
os.environ.update(RECOVER_INSTANCE_DIR=_TMP, RECOVER_PBKDF2_ITERATIONS="1000", RECOVER_BACKGROUND_JOBS="0",
                  RECOVER_DATABASE_URL=f"sqlite:///{_TMP}/test.sqlite3", RECOVER_DEMO_MODE="1", RECOVER_ABDM_MODE="mock",
                  RECOVER_AI_PROVIDER="none")

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

PW = "Recover@Demo2026"


@pytest.fixture(scope="session")
def app():
    from recover_ai.core.db import SessionLocal
    from recover_ai.core.migrate import upgrade_head
    from recover_ai.main import create_app
    from recover_ai.seed import seed_demo
    upgrade_head()
    with SessionLocal() as db:
        seed_demo(db)
    return create_app()


@pytest.fixture(scope="session")
def login(app):
    cache = {}

    def _login(username):
        if username not in cache:
            c = TestClient(app)
            r = c.post("/api/auth/login", json={"username": username, "password": PW}, headers={"x-client": "api"})
            assert r.status_code == 200, r.text
            c.headers["authorization"] = "Bearer " + r.json()["token"]
            c.cookies.clear()
            cache[username] = c
        return cache[username]
    return _login


@pytest.fixture()
def db(app):
    from recover_ai.core.db import SessionLocal
    s = SessionLocal()
    yield s
    s.close()


def enc_id(db, mrn):
    from sqlalchemy import select
    from recover_ai.models import Encounter, Patient
    p = db.execute(select(Patient).where(Patient.mrn == mrn)).scalars().first()
    return db.execute(select(Encounter).where(Encounter.patient_id == p.id).order_by(Encounter.surgery_at.desc())).scalars().first().id, p.id
