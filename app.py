"""RECOVER AI — launcher.

    python app.py                     start the platform at http://127.0.0.1:8000
    python app.py --reset-demo        delete the local demo database and re-seed fresh synthetic data
    python app.py --import-legacy F   import a v0.4 prototype database (read-only) into the demo tenant
    python app.py --migrate-only      apply database migrations and exit
    python app.py --run-jobs          run the background sweep worker only

The previous Streamlit prototype (v0.4) is preserved unchanged at legacy/app_v04.py.
"""
from __future__ import annotations

import argparse
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))


def main() -> None:
    ap = argparse.ArgumentParser(description="RECOVER AI — Surgical Recovery Intelligence Platform (synthetic demo build)")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--reset-demo", action="store_true")
    ap.add_argument("--import-legacy", metavar="SQLITE_FILE")
    ap.add_argument("--tenant", default="DEMO-NORTHFIELD")
    ap.add_argument("--migrate-only", action="store_true")
    ap.add_argument("--run-jobs", action="store_true")
    ap.add_argument("--no-seed", action="store_true")
    args = ap.parse_args()

    from recover_ai.core.config import get_settings
    from recover_ai.core.db import SessionLocal, reset_engine
    from recover_ai.core.migrate import upgrade_head

    s = get_settings()
    if args.reset_demo:
        if not s.is_sqlite or s.environment == "production":
            raise SystemExit("--reset-demo only works with the local SQLite demo database")
        dbfile = Path(s.database_url.replace("sqlite:///", ""))
        for suffix in ("", "-wal", "-shm"):
            f = Path(str(dbfile) + suffix)
            if f.exists():
                f.unlink()
        reset_engine()
        print(f"Removed demo database {dbfile.name}")

    upgrade_head()
    print("Database migrations applied (alembic head).")
    if args.migrate_only:
        return
    if not args.no_seed and s.demo_mode:
        from recover_ai.seed import seed_demo
        with SessionLocal() as db:
            out = seed_demo(db)
        print("Synthetic demo data:", out)
    if args.import_legacy:
        sys.path.insert(0, str(ROOT / "scripts"))
        from import_legacy_v04 import import_legacy
        with SessionLocal() as db:
            print("Legacy import:", import_legacy(db, Path(args.import_legacy), args.tenant))
        return
    if args.run_jobs:
        import asyncio
        from recover_ai.jobs import scheduler
        asyncio.run(scheduler(s.job_interval_seconds))
        return

    import uvicorn
    from recover_ai.main import create_app
    url = f"http://{args.host}:{args.port}"
    print(f"\n  RECOVER AI is starting at {url}\n  SYNTHETIC DEMONSTRATION ENVIRONMENT — do not enter real patient information.\n")
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(), host=args.host, port=args.port, log_level="warning")


if __name__ == "__main__":
    main()
