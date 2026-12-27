from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import AuditLog, User


def record(db: Session, action: str, *, user: User | None = None, email: str = "", outcome: str = "success",
           entity_type: str = "", entity_id: str = "", vendor_id: str | None = None, summary: str = "", ip: str = "") -> None:
    """Adds an entry to the current transaction, so the event and its log entry are saved together."""
    db.add(AuditLog(action=action, user_id=user.id if user else None, user_email=(user.email if user else email)[:254],
                    user_role=user.role.value if user else "", outcome=outcome, entity_type=entity_type,
                    entity_id=str(entity_id)[:80], vendor_id=vendor_id, summary=summary[:400], ip_address=ip[:64]))
