# TetraTrace — b1tw1z:3
"""Tests for the retention clean-up shared by the admin CLI and the maintenance API."""

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.v1 import maintenance
from auth.common import authenticated_as_admin, get_current_active_user
from datastores.sql.database import BaseModel, get_db_connection
from datastores.sql.models.file import File
from datastores.sql.models.folder import Folder
from datastores.sql.models.user import User
from lib import retention


@pytest.fixture
def storage(tmp_path, mocker):
    evidence = tmp_path / "evidence"
    evidence.mkdir()
    cfg = {
        "server": {
            "storage": {
                "providers": {
                    "default": "server_default",
                    "server_default": {"path": str(tmp_path / "data"), "mode": "rw"},
                    "evidence": {"path": str(evidence), "mode": "ro"},
                }
            }
        }
    }
    mocker.patch("datastores.sql.models.folder.get_config", return_value=cfg)
    mocker.patch("datastores.sql.models.file.config", cfg)
    mocker.patch("lib.retention.get_config", return_value=cfg)
    return tmp_path


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    BaseModel.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    yield db
    db.close()


@pytest.fixture
def tree(session, storage):
    """Case/Run (nested folder) with deleted and live files, plus an empty folder."""
    user = User(display_name="admin", username="admin", auth_method="local", uuid=uuid.uuid4(),
                is_admin=True)
    case = Folder(display_name="Case", uuid=uuid.uuid4(), user=user)
    run = Folder(display_name="Run", uuid=uuid.uuid4(), user=user, parent=case)
    empty = Folder(display_name="Empty", uuid=uuid.uuid4(), user=user)
    session.add_all([user, case, run, empty])
    session.commit()
    old = datetime.now(timezone.utc) - timedelta(days=40)

    def add(folder, name, deleted_at=None, **kwargs):
        f = File(display_name=name, filename=name, uuid=uuid.uuid4(), extension="txt",
                 data_type="file:generic", filesize=5, user=user, folder=folder, **kwargs)
        if deleted_at:
            f.is_deleted, f.deleted_at = True, deleted_at
        session.add(f)
        session.commit()
        if not f.storage_key:
            path = storage / "data" / folder.path.split("/data/", 1)[1] / f"{f.uuid.hex}.txt"
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("12345")
        return f

    files = {
        "old_nested": add(run, "old.txt", old),
        "recent": add(case, "recent.txt", datetime.now(timezone.utc)),
        "live": add(case, "live.txt"),
        "evidence": add(case, "disk.raw", old, storage_provider="evidence", storage_key="disk.raw"),
    }
    (storage / "evidence" / "disk.raw").write_text("evidence")
    return {"user": user, "files": files, "empty": empty, "storage": storage}


def test_parse_retention_accepts_lowercase_days():
    assert retention.parse_retention("30d") == timedelta(days=30)
    assert retention.parse_retention("30D") == timedelta(days=30)
    assert retention.parse_retention("2W") == timedelta(weeks=2)
    assert retention.parse_retention("10m") == timedelta(minutes=10)
    for bad in ("", "30", "10X", "10Dx", "-1D"):
        with pytest.raises(ValueError):
            retention.parse_retention(bad)


def test_dry_run_counts_without_touching_anything(session, tree):
    result = retention.purge_deleted_files(session, "30D", dry_run=True)
    assert result.matched_files == 2 and result.matched_bytes == 10
    assert result.purged_files == 0
    assert all(not f.is_purged for f in tree["files"].values())
    assert os.path.exists(tree["files"]["old_nested"].path)


def test_purge_removes_nested_files_and_keeps_evidence(session, tree):
    nested_path = tree["files"]["old_nested"].path
    result = retention.purge_deleted_files(session, "30D", dry_run=False)
    assert result.purged_files == 2
    assert result.freed_bytes == 5
    assert result.references_kept == 1
    assert not os.path.exists(nested_path)
    assert (tree["storage"] / "evidence" / "disk.raw").exists()
    for name in ("old_nested", "evidence"):
        session.refresh(tree["files"][name])
        assert tree["files"][name].is_purged
    session.refresh(tree["files"]["recent"])
    assert not tree["files"]["recent"].is_purged


def test_soft_delete_empty_folders(session, tree):
    preview = retention.soft_delete_empty_folders(session, None, dry_run=True)
    assert [f["display_name"] for f in preview["folders"]] == ["Empty"]
    assert not tree["empty"].is_deleted
    result = retention.soft_delete_empty_folders(session, None, dry_run=False)
    assert result["count"] == 1
    session.refresh(tree["empty"])
    assert tree["empty"].is_deleted


@pytest.fixture
def client(session, tree):
    app = FastAPI()
    app.include_router(maintenance.router, prefix="/maintenance")
    app.dependency_overrides[get_db_connection] = lambda: session
    app.dependency_overrides[get_current_active_user] = lambda: tree["user"]
    return app


def test_maintenance_api_defaults_to_dry_run(client, tree):
    client.dependency_overrides[authenticated_as_admin] = lambda: tree["user"]
    http = TestClient(client)
    body = http.post("/maintenance/purge-deleted-files", json={"retention": "30d"}).json()
    assert body["dry_run"] is True and body["matched_files"] == 2 and body["purged_files"] == 0
    assert http.post("/maintenance/purge-deleted-files", json={"retention": "soon"}).status_code == 422
    body = http.post("/maintenance/soft-delete-empty-folders", json={}).json()
    assert body["dry_run"] is True and body["count"] == 1


def test_maintenance_api_is_admin_only(client, tree):
    tree["user"].is_admin = False
    http = TestClient(client)
    assert http.post("/maintenance/purge-deleted-files", json={}).status_code == 403
    assert http.post("/maintenance/soft-delete-empty-folders", json={}).status_code == 403

import os  # noqa: E402  (used by the tests above)
