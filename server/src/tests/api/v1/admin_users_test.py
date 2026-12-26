"""Tests for TetraTrace platform roles, registration, user management and audit log."""

import uuid

import pytest
from fastapi import Depends, FastAPI, Request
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
from lib import platform_roles


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    BaseModel.metadata.create_all(engine)
    Session = sessionmaker(bind=engine)
    db = Session()
    # The real helper stores the group uuid as hex text (fine on Postgres, not SQLite).
    db.add(Group(name="Everyone", uuid=uuid.uuid4()))
    db.commit()
    yield db
    db.close()


def make_user(db, username, role="analyst", is_admin=False, is_active=True):
    user = User(
        display_name=username,
        username=username,
        auth_method="local",
        uuid=uuid.uuid4(),
        role=role,
        is_admin=is_admin,
        is_active=is_active,
        password_hash=local_auth.password_hasher.hash("correct horse battery"),
        password_hash_algorithm="argon2id",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


@pytest.fixture
def app_for(session, monkeypatch):
    """App with the admin router, local auth and a write endpoint guarded by roles.

    `app_for(user)` makes `user` the logged-in user.
    """
    monkeypatch.setitem(
        local_auth.config.setdefault("auth", {}),
        "registration",
        {"enabled": True, "require_approval": True, "default_role": "viewer"},
    )

    def build(current_user):
        app = FastAPI()
        app.include_router(admin_users.router, prefix="/admin")
        app.include_router(local_auth.router)

        @app.post("/folders/")
        def write(_user=Depends(common_auth.enforce_platform_role)):
            return {"ok": True}

        @app.post("/files/1/sql/query")
        def read_query(_user=Depends(common_auth.enforce_platform_role)):
            return {"ok": True}

        app.dependency_overrides[get_db_connection] = lambda: session
        if current_user is not None:
            app.dependency_overrides[common_auth.get_current_active_user] = lambda: current_user
        return TestClient(app)

    return build


# --- roles ---------------------------------------------------------------------

def test_effective_role_maps_legacy_admin_flag():
    class U:
        is_admin = True
        role = "viewer"

    assert platform_roles.effective_role(U()) == "admin"


@pytest.mark.parametrize(
    "method,path,write",
    [
        ("GET", "/api/v1/folders/", False),
        ("POST", "/api/v1/folders/", True),
        ("DELETE", "/api/v1/files/3", True),
        ("POST", "/api/v1/users/search", False),
        ("POST", "/api/v1/files/3/sql/query/", False),
    ],
)
def test_is_write_request(method, path, write):
    assert platform_roles.is_write_request(method, path) is write


@pytest.mark.parametrize("role,allowed", [("analyst", True), ("lead", True), ("viewer", False), ("auditor", False)])
def test_read_only_roles_cannot_write(session, app_for, role, allowed):
    client = app_for(make_user(session, f"u-{role}", role=role))
    response = client.post("/folders/")
    assert (response.status_code == 200) is allowed
    if not allowed:
        assert "read-only" in response.json()["detail"]
    # Read-only POSTs (SQL queries over a file) stay allowed for everyone.
    assert client.post("/files/1/sql/query").status_code == 200


# --- registration --------------------------------------------------------------

def test_registration_creates_inactive_viewer_and_blocks_login(session, app_for):
    client = app_for(None)
    assert client.get("/auth/registration").json() == {"enabled": True, "require_approval": True}

    response = client.post("/auth/register", json={"username": "newbie", "password": "long enough pw"})
    assert response.status_code == 201
    assert response.json()["active"] is False

    user = session.query(User).filter_by(username="newbie").one()
    assert user.role == "viewer" and user.is_active is False

    login = client.post("/auth/local", data={"username": "newbie", "password": "long enough pw"})
    assert login.status_code == 403
    assert "approve" in login.json()["detail"]


@pytest.mark.parametrize(
    "body,status",
    [
        ({"username": "ab", "password": "long enough pw"}, 422),
        ({"username": "has space", "password": "long enough pw"}, 422),
        ({"username": "okname", "password": "short"}, 422),
    ],
)
def test_registration_validates_input(session, app_for, body, status):
    assert app_for(None).post("/auth/register", json=body).status_code == status


def test_registration_rejects_taken_username(session, app_for):
    make_user(session, "taken")
    response = app_for(None).post("/auth/register", json={"username": "taken", "password": "long enough pw"})
    assert response.status_code == 409


def test_registration_disabled(session, app_for, monkeypatch):
    monkeypatch.setitem(local_auth.config["auth"], "registration", {"enabled": False})
    assert app_for(None).post(
        "/auth/register", json={"username": "someone", "password": "long enough pw"}
    ).status_code == 403


def test_registration_never_grants_admin(monkeypatch):
    monkeypatch.setitem(
        local_auth.config.setdefault("auth", {}), "registration", {"enabled": True, "default_role": "admin"}
    )
    assert local_auth.registration_settings()["default_role"] == "viewer"


# --- user management -----------------------------------------------------------

def test_admin_approves_and_promotes_pending_user(session, app_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    pending = make_user(session, "pending", role="viewer", is_active=False)
    client = app_for(admin)

    users = client.get("/admin/users").json()
    assert users[0]["username"] == "pending"  # pending approvals first

    response = client.patch(f"/admin/users/{pending.uuid}", json={"is_active": True, "role": "analyst"})
    assert response.status_code == 200
    session.refresh(pending)
    assert pending.is_active and pending.role == "analyst"

    login = client.post("/auth/local", data={"username": "pending", "password": "correct horse battery"})
    assert login.status_code == 200


def test_admin_cannot_lock_themselves_out(session, app_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    client = app_for(admin)
    assert client.patch(f"/admin/users/{admin.uuid}", json={"role": "viewer"}).status_code == 400
    assert client.patch(f"/admin/users/{admin.uuid}", json={"is_active": False}).status_code == 400


def test_promoting_to_admin_sets_legacy_flag(session, app_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    lead = make_user(session, "lead1", role="lead")
    app_for(admin).patch(f"/admin/users/{lead.uuid}", json={"role": "admin"})
    session.refresh(lead)
    assert lead.is_admin is True


def test_non_admin_cannot_manage_users(session, app_for):
    client = app_for(make_user(session, "analyst1"))
    assert client.get("/admin/users").status_code == 403


def test_admin_creates_user_and_resets_password(session, app_for):
    client = app_for(make_user(session, "boss", role="admin", is_admin=True))
    created = client.post(
        "/admin/users", json={"username": "auditor1", "password": "first password!", "role": "auditor"}
    )
    assert created.status_code == 201 and created.json()["role"] == "auditor"
    assert client.post(
        f"/admin/users/{created.json()['uuid']}/password", json={"password": "second password!"}
    ).status_code == 204
    login = client.post("/auth/local", data={"username": "auditor1", "password": "second password!"})
    assert login.status_code == 200
    assert client.post("/admin/users", json={"username": "x1", "password": "p", "role": "analyst"}).status_code == 422
    assert client.post("/admin/users", json={"username": "x2", "password": "long enough pw", "role": "god"}).status_code == 422


# --- audit log -----------------------------------------------------------------

@pytest.mark.parametrize("role,allowed", [("auditor", True), ("lead", True), ("analyst", False), ("viewer", False)])
def test_audit_log_readers(session, app_for, role, allowed):
    session.add(AuditLog(username="x", action="login", method="POST", path="/auth/local", status_code=200))
    session.commit()
    response = app_for(make_user(session, f"r-{role}", role=role)).get("/admin/audit")
    assert (response.status_code == 200) is allowed
    if allowed:
        assert response.json()[0]["action"] == "login"
