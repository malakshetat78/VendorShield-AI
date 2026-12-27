"""Password hashing and JWT handling."""
from __future__ import annotations

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.config import get_settings

_hasher = PasswordHasher()  # Argon2id
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))

SESSION_COOKIE = "vs_session"
CSRF_HEADER = "X-CSRF-Token"


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    """Checks against a dummy hash when the user is unknown, so timing does not reveal accounts."""
    try:
        ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
        return bool(ok and password_hash)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def password_problem(password: str, email: str = "") -> str | None:
    if len(password) < 12:
        return "Use at least 12 characters"
    if len(password) > 128:
        return "Use at most 128 characters"
    kinds = sum([any(c.islower() for c in password), any(c.isupper() for c in password),
                 any(c.isdigit() for c in password), any(not c.isalnum() for c in password)])
    if kinds < 3:
        return "Mix at least three of: lowercase, uppercase, numbers, symbols"
    local = email.split("@")[0].lower()
    if len(local) >= 4 and local in password.lower():
        return "Do not include your email name in the password"
    return None


def create_access_token(user_id: str, token_version: int) -> tuple[str, str, datetime]:
    s = get_settings()
    now = datetime.now(timezone.utc)
    expires = now + timedelta(minutes=s.access_token_minutes)
    jti = uuid.uuid4().hex
    # Role is deliberately not in the token: it is read from the database on every request.
    token = jwt.encode(
        {"sub": user_id, "ver": token_version, "jti": jti, "iat": now, "exp": expires, "iss": "vendorshield"},
        s.secret_key, algorithm=s.jwt_algorithm,
    )
    return token, jti, expires


def decode_access_token(token: str) -> dict | None:
    s = get_settings()
    try:
        return jwt.decode(token, s.secret_key, algorithms=[s.jwt_algorithm], issuer="vendorshield",
                          options={"require": ["exp", "sub", "jti", "ver"]})
    except jwt.PyJWTError:
        return None


def csrf_token_for(jti: str) -> str:
    """CSRF token bound to one session (HMAC of the session id)."""
    return hmac.new(get_settings().secret_key.encode(), f"csrf:{jti}".encode(), hashlib.sha256).hexdigest()


def csrf_valid(jti: str, supplied: str | None) -> bool:
    return bool(supplied) and hmac.compare_digest(csrf_token_for(jti).encode(), supplied.encode())
