"""Create or upgrade the database.

    python -m scripts.init_db                    tables, controls and questionnaire
    python -m scripts.init_db --demo             the same, plus demonstration data
    python -m scripts.init_db --demo --reset     delete local data first (SQLite only)
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import func, select
from sqlalchemy.engine import make_url

from app.core.config import BACKEND_DIR, get_settings


def migrate() -> None:
    command.upgrade(Config(str(BACKEND_DIR / "alembic.ini")), "head")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--demo", action="store_true", help="add demonstration vendors, users and assessments")
    ap.add_argument("--reset", action="store_true", help="delete the local SQLite database and stored files first")
    args = ap.parse_args()
    s = get_settings()
    url = make_url(s.database_url)
    if (args.demo or args.reset) and s.is_production:
        print("Demo data and reset are not available when ENVIRONMENT=production.")
        return 1
    if args.reset:
        if url.get_backend_name() != "sqlite" or s.storage_backend != "local":
            print("--reset works only with SQLite and local storage.")
            return 1
        try:
            for suffix in ("", "-wal", "-shm"):
                Path(f"{url.database}{suffix}").unlink(missing_ok=True)
        except PermissionError:
            print("The database is in use. Stop the backend, then run this again.")
            return 1
        shutil.rmtree(Path(s.local_storage_dir) / "vendors", ignore_errors=True)
    migrate()

    from app.core.database import SessionLocal
    from app.models import User
    from app.services.reference_data import ensure_reference_data
    with SessionLocal() as db:
        ensure_reference_data(db)
        print("Database is ready.")
        if args.demo:
            if db.scalar(select(func.count()).select_from(User)):
                print("Users already exist, so demo data was not added. Use --reset to start again.")
                return 0
            from scripts.demo_data import ACCOUNTS, DEMO_PASSWORD, seed
            seed(db)
            print("\nDemo accounts. The password for all of them is:", DEMO_PASSWORD)
            for email, _, role, _ in ACCOUNTS:
                print(f"  {role:<8} {email}")
        elif not db.scalar(select(func.count()).select_from(User)):
            print("Next: python -m scripts.create_admin")
    return 0


if __name__ == "__main__":
    sys.exit(main())
