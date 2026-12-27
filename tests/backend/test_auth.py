from datetime import datetime, timedelta, timezone

import jwt
import pytest
from conftest import API, PASSWORD, Client
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.main import app
from app.models import AuditLog, User


def test_password_is_hashed_with_argon2(world, db):
    assert all(h.startswith("$argon2id$") for h in db.scalars(select(User.password_hash)))


def test_login_sets_httponly_strict_cookie_and_hides_token(world):
    r = Client(app).login("admin@x.example")
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=strict" in cookie
    assert "access_token" not in r.text and "password" not in r.json()["user"].keys() - {"must_change_password"}


def test_wrong_password_unknown_user_and_inactive_user_look_the_same(world, db):
    bad = world.anon.login("admin@x.example", "nope")
    unknown = world.anon.login("ghost@x.example", "nope")
    uid = db.scalar(select(User.id).where(User.email == "b@b.example"))
    world.admin.patch(f"{API}/users/{uid}", json={"is_active": False})
    inactive = world.anon.login("b@b.example")
    assert bad.status_code == unknown.status_code == inactive.status_code == 401
    assert bad.json() == unknown.json() == inactive.json()


def test_login_events_are_audited(world, db):
    world.anon.login("ghost@x.example", "nope")
    rows = db.execute(select(AuditLog.action, AuditLog.user_email)).all()
    assert ("auth.login_failed", "ghost@x.example") in rows and ("auth.login_success", "admin@x.example") in rows


def test_login_is_rate_limited(world):
    codes = [world.anon.login("admin@x.example", "wrong").status_code for _ in range(6)]
    assert codes == [401] * 5 + [429]
    r = world.anon.login("admin@x.example")
    assert r.status_code == 429 and int(r.headers["retry-after"]) > 0


def test_requests_without_or_with_forged_or_expired_token_fail(world, db):
    uid = db.scalar(select(User.id).where(User.email == "admin@x.example"))
    assert world.anon.get(f"{API}/users").status_code == 401
    claims = {"sub": uid, "ver": 0, "jti": "x", "iss": "vendorshield", "exp": datetime.now(timezone.utc) + timedelta(hours=1)}
    key = get_settings().secret_key
    for token in (jwt.encode(claims, "another-secret-another-secret-1234", "HS256"), jwt.encode(claims, None, "none"),
                  jwt.encode({**claims, "exp": datetime.now(timezone.utc) - timedelta(seconds=1)}, key, "HS256")):
        assert world.anon.get(f"{API}/users", headers={"Authorization": f"Bearer {token}"}).status_code == 401
    good = jwt.encode(claims, key, "HS256")
    assert world.anon.get(f"{API}/users", headers={"Authorization": f"Bearer {good}"}).status_code == 200


def test_logout_revokes_the_token_itself(world):
    stolen = world.a.cookies["vs_session"]
    assert world.a.post(f"{API}/auth/logout").status_code == 200
    assert world.anon.get(f"{API}/auth/me", headers={"Authorization": f"Bearer {stolen}"}).status_code == 401


def test_cookie_session_needs_csrf_header_but_bearer_does_not(world):
    token = world.a.headers.pop("X-CSRF-Token")
    body = {"description": "New text"}
    assert world.a.patch(f"{API}/vendors/me", json=body).json()["error"]["code"] == "csrf_failed"
    assert world.a.patch(f"{API}/vendors/me", json=body, headers={"X-CSRF-Token": world.b.headers["X-CSRF-Token"]}).status_code == 403
    assert world.a.patch(f"{API}/vendors/me", json=body, headers={"X-CSRF-Token": token}).status_code == 200
    bearer = world.anon.post(f"{API}/auth/token", data={"username": "a@a.example", "password": PASSWORD}).json()["access_token"]
    assert world.anon.patch(f"{API}/vendors/me", json=body, headers={"Authorization": f"Bearer {bearer}"}).status_code == 200


def test_login_from_foreign_origin_is_refused(world):
    r = world.anon.post(f"{API}/auth/login", json={"email": "a@a.example", "password": PASSWORD}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


REG = {"company_name": "New Co", "industry": "Software", "full_name": "Nia New", "email": "nia@newco.example", "password": PASSWORD}


def test_registration_creates_pending_vendor_only(world):
    c = Client(app)
    r = c.post(f"{API}/auth/register", json=REG)
    assert r.status_code == 201 and r.json()["user"]["role"] == "vendor"
    vid = r.json()["user"]["vendor_id"]
    assert world.admin.get(f"{API}/vendors/{vid}").json()["status"] == "pending_approval"
    assert world.admin.post(f"{API}/assessments", json={"vendor_id": vid}).json()["error"]["code"] == "vendor_not_active"
    world.admin.patch(f"{API}/vendors/{vid}", json={"status": "active"})
    assert world.admin.post(f"{API}/assessments", json={"vendor_id": vid}).status_code == 201


@pytest.mark.parametrize("change", [{"role": "admin"}, {"vendor_id": "x"}, {"password": "short"}, {"password": "alllowercaseletters"}, {"email": "nope"}])
def test_registration_rejects_role_injection_and_weak_input(world, change):
    r = world.anon.post(f"{API}/auth/register", json=REG | change)
    assert r.status_code == 422 and "alllowercase" not in r.text


def test_registration_cannot_join_an_existing_company(world):
    assert world.anon.post(f"{API}/auth/register", json=REG | {"company_name": "vendor a"}).status_code == 409


def test_temporary_password_must_be_changed_and_ends_old_sessions(world, db):
    r = world.admin.post(f"{API}/users", json={"email": "new@a.example", "full_name": "New Person", "role": "vendor", "vendor_id": world.vendor_a,
                                               "temporary_password": PASSWORD})
    assert r.status_code == 201
    c = world.client("new@a.example")
    other = world.client("new@a.example")
    assert c.get(f"{API}/assessments").json()["error"]["code"] == "password_change_required"
    r = c.post(f"{API}/auth/change-password", json={"current_password": PASSWORD, "new_password": "Another-Good-77"})
    assert r.status_code == 200
    assert c.get(f"{API}/assessments").status_code == 200
    assert other.get(f"{API}/auth/me").status_code == 401


def test_deactivating_a_vendor_ends_its_sessions(world):
    world.admin.patch(f"{API}/vendors/{world.vendor_a}", json={"status": "inactive"})
    assert world.a.get(f"{API}/auth/me").status_code == 401


def test_production_settings_refuse_weak_configuration():
    ok = dict(environment="production", secret_key="x" * 40, cookie_secure=True, _env_file=None)
    assert Settings(**ok).is_production
    for bad in ({"secret_key": ""}, {"secret_key": "short"}, {"cookie_secure": False}, {"cors_origins": "*"}):
        with pytest.raises(ValueError):
            Settings(**{**ok, **bad})
