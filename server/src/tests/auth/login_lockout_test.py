# TetraTrace — b1tw1z:3
"""Tests for the sign-in lockout (lib.login_lockout, /auth/local and the admin unlock)."""

import contextlib
import uuid
from datetime import datetime, timedelta, timezone
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.v1 import admin_users
from auth import common as common_auth
from auth import local as local_auth
from datastores.sql.database import BaseModel, get_db_connection
from datastores.sql.models.audit import AuditLog
from datastores.sql.models.group import Group
from datastores.sql.models.user import User
from lib import login_lockout

with patch("lib.celery_utils.update_task_queues"):
    import main

PASSWORD = "correct horse battery"


@pytest.fixture
def session():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    BaseModel.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(Group(name="Everyone", uuid=uuid.uuid4()))
    db.commit()
    yield db
    db.close()


@pytest.fixture
def policy(monkeypatch):
    """Sets [auth.lockout]; by default the section is missing (defaults apply)."""
    auth = login_lockout.config.setdefault("auth", {})
    monkeypatch.delitem(auth, "lockout", raising=False)

    def set_policy(**values):
        monkeypatch.setitem(auth, "lockout", values)

    return set_policy


def make_user(db, username, role="analyst", is_admin=False):
    user = User(
        display_name=username, username=username, auth_method="local", uuid=uuid.uuid4(), role=role,
        is_admin=is_admin, is_active=True, password_hash_algorithm="argon2id",
        password_hash=local_auth.password_hasher.hash(PASSWORD),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def app_for(session, monkeypatch, policy):
    """App with local sign-in, the admin router and the real audit middleware."""
    # The middleware writes the login entries the lockout counts; point it at the test DB.
    monkeypatch.setattr(main.database, "SessionLocal", lambda: contextlib.nullcontext(session))

    def build(current_user=None):
        app = FastAPI()
        app.middleware("http")(main.audit_log_middleware)
        app.include_router(local_auth.router)
        app.include_router(admin_users.router, prefix="/api/v1/admin")
        app.dependency_overrides[get_db_connection] = lambda: session
        if current_user is not None:
            app.dependency_overrides[common_auth.get_current_active_user] = lambda: current_user
        return TestClient(app)

    return build


def login(client, username, password):
    return client.post("/auth/local", data={"username": username, "password": password})


def entries(session, action):
    return session.query(AuditLog).filter(AuditLog.action == action).order_by(AuditLog.id).all()


# --- policy ----------------------------------------------------------------------

def test_missing_section_means_enabled_with_defaults(policy):
    assert login_lockout.settings() == {"enabled": True, "max_failures": 5, "window_minutes": 15, "lock_minutes": 15}


def test_settings_read_values_and_ignore_nonsense(policy):
    policy(enabled=False, max_failures=3, window_minutes="10", lock_minutes=-4)
    assert login_lockout.settings() == {"enabled": False, "max_failures": 3, "window_minutes": 10, "lock_minutes": 15}
    policy(max_failures="lots")
    assert login_lockout.settings()["max_failures"] == 5 and login_lockout.settings()["enabled"] is True


def test_template_ships_the_defaults():
    import os
    import tomllib

    here = os.path.dirname(os.path.abspath(__file__))
    template = os.path.join(here, "../../../../deployment/Dockerfile/config/settings.toml.template")
    with open(template, "rb") as fh:
        text = fh.read().decode().replace("__", "x")
    assert tomllib.loads(text)["auth"]["lockout"] == {
        "enabled": True, "max_failures": 5, "window_minutes": 15, "lock_minutes": 15
    }


# --- locking ---------------------------------------------------------------------

def test_locks_after_five_failures_without_checking_the_password(session, app_for):
    make_user(session, "alice")
    client = app_for()
    for _ in range(4):
        response = login(client, "alice", "wrong password")
        assert response.status_code == 401 and response.json()["detail"] == "Incorrect username or password"

    fifth = login(client, "alice", "wrong password")
    assert fifth.status_code == 429
    assert "locked for 15 more minutes" in fifth.json()["detail"]
    assert 800 < int(fifth.headers["Retry-After"]) <= 900

    with patch("auth.local.password_hasher") as hasher:
        right = login(client, "alice", PASSWORD)
    assert right.status_code == 429 and "Try again later" in right.json()["detail"]
    hasher.verify.assert_not_called()
    state = login_lockout.get_state(session, "alice")
    assert state.locked and state.failures == 5 and state.ip_addresses == ["testclient"]

    [locked] = entries(session, "login.locked")
    assert locked.username == "alice" and locked.status_code == 429 and locked.ip_address == "testclient"
    assert "5 failed sign-ins" in locked.detail and "testclient" in locked.detail
    statuses = [e.status_code for e in entries(session, "login")]
    assert statuses == [401, 401, 401, 401, 429, 429]


def test_lock_expires(session, app_for, monkeypatch):
    make_user(session, "alice")
    client = app_for()
    for _ in range(5):
        login(client, "alice", "nope")
    assert login(client, "alice", PASSWORD).status_code == 429
    later = datetime.now(timezone.utc) + timedelta(minutes=16)
    monkeypatch.setattr(login_lockout, "_now", lambda: later)
    assert login(client, "alice", PASSWORD).status_code == 200
    # Failures before the old lock do not count towards the next one.
    assert login(client, "alice", "nope").status_code == 401


def test_successful_sign_in_resets_the_count(session, app_for):
    make_user(session, "alice")
    client = app_for()
    for _ in range(4):
        assert login(client, "alice", "nope").status_code == 401
    assert login(client, "alice", PASSWORD).status_code == 200
    for _ in range(4):
        assert login(client, "alice", "nope").status_code == 401
    assert login(client, "alice", PASSWORD).status_code == 200
    assert not entries(session, "login.locked")


def test_failures_outside_the_window_do_not_count(session, app_for):
    make_user(session, "alice")
    old = datetime.now(timezone.utc) - timedelta(minutes=20)
    for _ in range(4):
        session.add(AuditLog(username="alice", action="login", method="POST", path="/auth/local",
                             status_code=401, created_at=old))
    session.commit()
    assert login_lockout.get_state(session, "alice").failures == 0
    assert login(app_for(), "alice", "nope").status_code == 401


def test_unknown_usernames_behave_like_real_ones(session, app_for):
    make_user(session, "alice")
    client = app_for()
    real = [login(client, "alice", "nope") for _ in range(5)]
    ghost = [login(client, "nobody-here", "nope") for _ in range(5)]
    assert [r.status_code for r in real] == [r.status_code for r in ghost] == [401] * 4 + [429]
    assert real[0].json() == ghost[0].json()
    assert real[-1].json()["detail"].split("(")[0] == ghost[-1].json()["detail"].split("(")[0]
    assert login(client, "nobody-here", "anything").status_code == 429
    assert {e.username for e in entries(session, "login.locked")} == {"alice", "nobody-here"}


def test_one_username_locked_does_not_lock_another(session, app_for):
    make_user(session, "alice")
    make_user(session, "bob")
    client = app_for()
    for _ in range(5):
        login(client, "alice", "nope")
    assert login(client, "bob", PASSWORD).status_code == 200


def test_disabled_never_locks(session, app_for, policy):
    policy(enabled=False)
    make_user(session, "alice")
    client = app_for()
    assert {login(client, "alice", "nope").status_code for _ in range(8)} == {401}
    assert login(client, "alice", PASSWORD).status_code == 200


def test_custom_limit(session, app_for, policy):
    policy(max_failures=2, lock_minutes=1)
    make_user(session, "alice")
    client = app_for()
    assert login(client, "alice", "nope").status_code == 401
    locked = login(client, "alice", "nope")
    assert locked.status_code == 429 and "1 more minute " in locked.json()["detail"]


# --- admin -----------------------------------------------------------------------

def test_admin_sees_and_unlocks_a_locked_account(session, app_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    alice = make_user(session, "alice")
    anon = app_for()
    for _ in range(5):
        login(anon, "alice", "nope")

    client = app_for(admin)
    users = client.get("/api/v1/admin/users").json()
    listed = {u["username"]: u for u in users}
    assert listed["alice"]["locked_until"] and listed["alice"]["failed_sign_ins"] == 5
    assert listed["boss"]["locked_until"] is None
    assert users[0]["username"] == "alice"  # locked accounts come first

    response = client.post(f"/api/v1/admin/users/{alice.uuid}/unlock")
    assert response.status_code == 200 and response.json() == {"username": "alice", "was_locked": True}
    [unlock] = entries(session, "login.unlock")
    assert unlock.username == "alice" and "boss" in unlock.detail
    assert [e.path for e in entries(session, "admin.change")] == [f"/api/v1/admin/users/{alice.uuid}/unlock"]

    assert login(anon, "alice", PASSWORD).status_code == 200
    assert client.get("/api/v1/admin/users").json()[0]["locked_until"] is None


def test_password_reset_unlocks(session, app_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    alice = make_user(session, "alice")
    anon = app_for()
    for _ in range(5):
        login(anon, "alice", "nope")
    assert app_for(admin).post(
        f"/api/v1/admin/users/{alice.uuid}/password", json={"password": "a brand new password"}
    ).status_code == 204
    assert login(anon, "alice", "a brand new password").status_code == 200
    assert "password reset" in entries(session, "login.unlock")[0].detail


def test_only_admins_unlock(session, app_for):
    alice = make_user(session, "alice")
    analyst = make_user(session, "carol")
    assert app_for(analyst).post(f"/api/v1/admin/users/{alice.uuid}/unlock").status_code == 403
    admin = make_user(session, "boss", role="admin", is_admin=True)
    assert app_for(admin).post(f"/api/v1/admin/users/{uuid.uuid4()}/unlock").status_code == 404
    # Unlocking an account that is not locked is harmless and says so.
    assert app_for(admin).post(f"/api/v1/admin/users/{alice.uuid}/unlock").json()["was_locked"] is False
