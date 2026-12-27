from __future__ import annotations

from fastapi import APIRouter
from sqlalchemy import select
from sqlalchemy.orm import joinedload

from app.api.deps import Admin
from app.api.routes.auth import user_out
from app.core.errors import AppError, bad_request, conflict, not_found
from app.core.security import hash_password, password_problem
from app.models import User, Vendor
from app.models.enums import Role
from app.schemas import UserCreate, UserOut, UserUpdate

router = APIRouter(prefix="/users", tags=["User management"])


@router.get("", response_model=list[UserOut])
def list_users(actor: Admin, role: Role | None = None):
    q = select(User).options(joinedload(User.vendor)).order_by(User.role, User.full_name)
    return [user_out(u) for u in actor.db.scalars(q.where(User.role == role) if role else q)]


@router.post("", response_model=UserOut, status_code=201)
def create_user(data: UserCreate, actor: Admin):
    """The temporary password must be changed at first sign-in."""
    db = actor.db
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise conflict("An account with this email already exists", "email_taken")
    if data.vendor_id and db.get(Vendor, data.vendor_id) is None:
        raise bad_request("That vendor does not exist", "unknown_vendor")
    u = User(email=data.email, full_name=data.full_name, role=data.role, vendor_id=data.vendor_id,
             password_hash=hash_password(data.temporary_password), must_change_password=True)
    db.add(u)
    db.flush()
    actor.audit("user.created", entity_type="user", entity_id=u.id, vendor_id=u.vendor_id, summary=f"Created {u.role.value} account {u.email}")
    db.commit()
    return user_out(u)


@router.patch("/{user_id}", response_model=UserOut)
def update_user(user_id: str, data: UserUpdate, actor: Admin):
    db, u = actor.db, actor.db.get(User, user_id)
    if u is None:
        raise not_found("User")
    changes = []
    if data.full_name is not None:
        u.full_name = data.full_name
        changes.append("name")
    if data.is_active is not None and data.is_active != u.is_active:
        if u.id == actor.user.id:
            raise conflict("You cannot deactivate your own account", "self_deactivation")
        u.is_active = data.is_active
        u.token_version += 1
        changes.append("activated" if data.is_active else "deactivated")
    if data.temporary_password is not None:
        if u.id == actor.user.id:
            raise conflict("Change your own password in Settings", "self_reset")
        if p := password_problem(data.temporary_password, u.email):
            raise AppError(422, "weak_password", p)
        u.password_hash, u.must_change_password = hash_password(data.temporary_password), True
        u.token_version += 1
        changes.append("password reset")
    actor.audit("user.updated", entity_type="user", entity_id=u.id, vendor_id=u.vendor_id, summary=f"{u.email}: {', '.join(changes) or 'no change'}")
    db.commit()
    return user_out(u)
