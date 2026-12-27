from __future__ import annotations

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import delete, func, select

from app.api.deps import DB, SessionActor, check_origin, client_ip
from app.core.config import get_settings
from app.core.errors import AppError, conflict, plural
from app.core.ratelimit import limiter
from app.core.security import (
    SESSION_COOKIE, create_access_token, csrf_token_for, hash_password, password_problem, verify_password,
)
from app.models import RevokedToken, User, Vendor
from app.models.base import utcnow
from app.models.enums import Role, VendorStatus
from app.schemas import ChangePasswordIn, LoginIn, Message, ProfileIn, RegisterIn, SessionOut, TokenOut, UserOut
from app.services import audit

router = APIRouter(prefix="/auth", tags=["Authentication"])


def user_out(u: User) -> UserOut:
    out = UserOut.model_validate(u)
    out.vendor_name = u.vendor.company_name if u.vendor_id else None
    return out


def _limit(db, key: str, limit: int, email: str, ip: str) -> None:
    if wait := limiter.hit(key, limit, get_settings().auth_rate_window_seconds):
        audit.record(db, "auth.rate_limited", email=email, outcome="denied", ip=ip, summary="Too many attempts")
        db.commit()
        raise AppError(429, "too_many_attempts", f"Too many attempts. Try again in {plural(max(1, round(wait / 60)), 'minute')}",
                       headers={"Retry-After": str(wait)})


def _authenticate(db, request: Request, email: str, password: str) -> User:
    ip, s = client_ip(request), get_settings()
    account_key = f"login:{ip}:{email}"
    _limit(db, f"login-ip:{ip}", s.auth_rate_limit * 5, email, ip)
    _limit(db, account_key, s.auth_rate_limit, email, ip)
    user = db.scalar(select(User).where(User.email == email))
    ok = verify_password(password, user.password_hash if user else None)
    reason = None
    if not ok:
        reason = "Wrong email or password"
    elif not user.is_active or (user.vendor_id and user.vendor.status == VendorStatus.inactive):
        reason = "Account is deactivated"
    if reason:
        audit.record(db, "auth.login_failed", email=email, outcome="failure", ip=ip, summary=reason)
        db.commit()
        raise AppError(401, "invalid_credentials", "The email or password is not correct")  # same text for every cause
    limiter.reset(account_key)
    user.last_login_at = utcnow()
    audit.record(db, "auth.login_success", user=user, ip=ip, vendor_id=user.vendor_id, summary="Signed in")
    db.execute(delete(RevokedToken).where(RevokedToken.expires_at < utcnow()))
    db.commit()
    return user


def _start_session(response: Response, user: User) -> SessionOut:
    s = get_settings()
    token, jti, expires = create_access_token(user.id, user.token_version)
    response.set_cookie(SESSION_COOKIE, token, max_age=s.access_token_minutes * 60, httponly=True, secure=s.cookie_secure,
                        samesite="strict", path="/api")
    return SessionOut(user=user_out(user), csrf_token=csrf_token_for(jti), expires_at=expires)


@router.post("/login", response_model=SessionOut, dependencies=[Depends(check_origin)])
def login(data: LoginIn, request: Request, response: Response, db: DB):
    """Browser sign-in. The JWT is placed in an HttpOnly cookie, and never in the response body."""
    return _start_session(response, _authenticate(db, request, data.email, data.password))


@router.post("/token", response_model=TokenOut)
def token(form: Annotated[OAuth2PasswordRequestForm, Depends()], request: Request, db: DB):
    """For API clients and the Swagger Authorize button. Returns a bearer token."""
    user = _authenticate(db, request, form.username.strip().lower(), form.password)
    value, _, _ = create_access_token(user.id, user.token_version)
    return TokenOut(access_token=value, expires_in=get_settings().access_token_minutes * 60)


@router.post("/register", response_model=SessionOut, status_code=201, dependencies=[Depends(check_origin)])
def register(data: RegisterIn, request: Request, response: Response, db: DB):
    """Vendor self-registration. Creates a new company that an admin must approve before it can be assessed."""
    ip = client_ip(request)
    if not get_settings().allow_registration:
        raise AppError(403, "registration_closed", "Registration is closed. Ask your customer contact for an invitation")
    _limit(db, f"register:{ip}", get_settings().auth_rate_limit, data.email, ip)
    if db.scalar(select(User.id).where(User.email == data.email)):
        raise conflict("An account with this email already exists", "email_taken")
    if db.scalar(select(Vendor.id).where(func.lower(Vendor.company_name) == data.company_name.lower())):
        raise conflict("This company is already registered. Ask your customer contact to add you", "company_taken")
    vendor = Vendor(company_name=data.company_name, contact_person=data.full_name, email=data.email, industry=data.industry,
                    status=VendorStatus.pending_approval)
    db.add(vendor)
    db.flush()
    user = User(email=data.email, full_name=data.full_name, password_hash=hash_password(data.password), role=Role.vendor,
                vendor_id=vendor.id, last_login_at=utcnow())
    db.add(user)
    db.flush()
    audit.record(db, "auth.registered", user=user, ip=ip, vendor_id=vendor.id, entity_type="vendor", entity_id=vendor.id,
                 summary=f"{vendor.company_name} registered and is waiting for approval")
    db.commit()
    return _start_session(response, user)


@router.get("/me", response_model=SessionOut)
def me(actor: SessionActor):
    return SessionOut(user=user_out(actor.user), csrf_token=csrf_token_for(actor.jti),
                      expires_at=datetime.fromtimestamp(actor.token_exp, timezone.utc))


@router.patch("/me", response_model=UserOut)
def update_me(data: ProfileIn, actor: SessionActor):
    actor.user.full_name = data.full_name
    actor.audit("user.updated", entity_type="user", entity_id=actor.user.id, summary="Updated own profile")
    actor.db.commit()
    return user_out(actor.user)


@router.post("/logout", response_model=Message)
def logout(actor: SessionActor, response: Response):
    """Revokes the token on the server, so a copied token stops working too."""
    actor.db.merge(RevokedToken(jti=actor.jti, expires_at=datetime.fromtimestamp(actor.token_exp, timezone.utc)))
    actor.audit("auth.logout", summary="Signed out")
    actor.db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/api", samesite="strict", httponly=True, secure=get_settings().cookie_secure)
    return Message(message="Signed out")


@router.post("/change-password", response_model=SessionOut)
def change_password(data: ChangePasswordIn, actor: SessionActor, response: Response):
    """Ends every other session of this user."""
    u, db = actor.user, actor.db
    _limit(db, f"password:{u.id}", get_settings().auth_rate_limit, u.email, actor.ip)
    if not verify_password(data.current_password, u.password_hash):
        actor.audit("auth.password_change", outcome="failure", summary="Current password was wrong")
        db.commit()
        raise AppError(400, "wrong_password", "The current password is not correct")
    problem = password_problem(data.new_password, u.email)
    if not problem and data.new_password == data.current_password:
        problem = "Choose a password you are not using now"
    if problem:
        raise AppError(422, "weak_password", problem)
    u.password_hash, u.must_change_password = hash_password(data.new_password), False
    u.token_version += 1
    actor.audit("auth.password_change", summary="Password changed")
    db.commit()
    return _start_session(response, u)
