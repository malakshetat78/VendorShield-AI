"""Authentication, CSRF, roles and vendor isolation. Every protected route goes through here."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import OAuth2PasswordBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.errors import AppError, not_found
from app.core.security import CSRF_HEADER, SESSION_COOKIE, csrf_valid, decode_access_token
from app.models import Assessment, RevokedToken, User, Vendor
from app.models.enums import Role, VendorStatus
from app.services import audit
from app.services.assessments import load_options

DB = Annotated[Session, Depends(get_db)]
_bearer = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/token", auto_error=False)
SAFE = {"GET", "HEAD", "OPTIONS"}


def client_ip(request: Request) -> str:
    # Behind a proxy, run uvicorn with --proxy-headers and --forwarded-allow-ips so this is the real client
    return request.client.host if request.client else ""


def check_origin(request: Request) -> None:
    """Blocks cross-site login and registration posts, which happen before a CSRF token exists."""
    origin = request.headers.get("origin")
    if origin and origin not in get_settings().cors_origin_list and origin.split("://")[-1] != request.headers.get("host"):
        raise AppError(403, "origin_not_allowed", "Requests from this site are not allowed")


@dataclass
class Actor:
    user: User
    db: Session
    ip: str
    jti: str
    token_exp: int

    @property
    def is_vendor(self) -> bool:
        return self.user.role == Role.vendor

    def audit(self, action: str, **kw) -> None:
        audit.record(self.db, action, user=self.user, ip=self.ip, **kw)

    def _log_denial(self, summary: str, **kw) -> None:
        self.db.rollback()
        self.audit("access.denied", outcome="denied", summary=summary, **kw)
        self.db.commit()

    def deny(self, summary: str, code: str = "forbidden", message: str = "You do not have permission to do this", **kw) -> AppError:
        self._log_denial(summary, **kw)
        return AppError(403, code, message)

    def assert_vendor_scope(self, owner_vendor_id: str, what: str, entity_id: str) -> None:
        """The isolation rule. A vendor gets the same 404 for another vendor's record as for one that does not exist."""
        if self.is_vendor and owner_vendor_id != self.user.vendor_id:
            self._log_denial(f"Tried to open a {what.lower()} that belongs to another vendor", entity_type=what.lower(), entity_id=entity_id)
            raise not_found(what)

    def vendor(self, vendor_id: str) -> Vendor:
        v = self.db.get(Vendor, vendor_id)
        if v is None:
            raise not_found("Vendor")
        self.assert_vendor_scope(v.id, "Vendor", vendor_id)
        return v

    def assessment(self, assessment_id: str) -> Assessment:
        a = self.db.get(Assessment, assessment_id, options=load_options())
        if a is None:
            raise not_found("Assessment")
        self.assert_vendor_scope(a.vendor_id, "Assessment", assessment_id)
        return a


def get_session_actor(request: Request, db: DB, bearer: Annotated[str | None, Depends(_bearer)] = None) -> Actor:
    cookie = request.cookies.get(SESSION_COOKIE)
    token = bearer or cookie
    claims = decode_access_token(token) if token else None
    unauth = AppError(401, "not_authenticated", "Sign in to continue", headers={"WWW-Authenticate": "Bearer"})
    if not claims or db.get(RevokedToken, claims["jti"]):
        raise unauth
    user = db.get(User, claims["sub"])
    if user is None or not user.is_active or user.token_version != claims["ver"]:
        raise unauth
    if user.vendor_id and user.vendor.status == VendorStatus.inactive:
        raise unauth
    # Browsers attach cookies by themselves, so cookie sessions must also prove intent. Bearer clients need not.
    if not bearer and request.method not in SAFE and not csrf_valid(claims["jti"], request.headers.get(CSRF_HEADER)):
        raise AppError(403, "csrf_failed", "Security check failed. Refresh the page and try again")
    return Actor(user, db, client_ip(request), claims["jti"], claims["exp"])


SessionActor = Annotated[Actor, Depends(get_session_actor)]


def get_actor(actor: SessionActor) -> Actor:
    if actor.user.must_change_password:
        raise AppError(403, "password_change_required", "Set a new password before continuing")
    return actor


def require(*roles: Role) -> Callable[..., Actor]:
    def _dep(request: Request, actor: Annotated[Actor, Depends(get_actor)]) -> Actor:
        if actor.user.role not in roles:
            raise actor.deny(f"{request.method} {request.url.path} needs role {' or '.join(roles)}")
        return actor
    return _dep


AnyUser = Annotated[Actor, Depends(get_actor)]
Admin = Annotated[Actor, Depends(require(Role.admin))]
Analyst = Annotated[Actor, Depends(require(Role.analyst))]
Staff = Annotated[Actor, Depends(require(Role.admin, Role.analyst))]
VendorUser = Annotated[Actor, Depends(require(Role.vendor))]
