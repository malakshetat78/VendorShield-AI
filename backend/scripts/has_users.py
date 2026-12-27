"""Exit code 0 if any account exists."""
import sys

from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import User

with SessionLocal() as db:
    sys.exit(0 if db.scalar(select(User.id).limit(1)) else 1)
