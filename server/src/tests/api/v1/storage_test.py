# TetraTrace — b1tw1z:3
"""Tests for adding evidence from a read-only storage provider without copying it."""

import os
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.v1 import storage
from auth.common import get_current_active_user
from datastores.sql.database import BaseModel, get_db_connection
from datastores.sql.models.file import File
from datastores.sql.models.folder import Folder
from datastores.sql.models.user import User


@pytest.fixture
def share(tmp_path, mocker):
    evidence = tmp_path / "evidence"
    (evidence / "case1").mkdir(parents=True)
    (evidence / "case1" / "disk.raw").write_bytes(b"\x00" * 64)
    (evidence / "notes.txt").write_text("hello")
    (tmp_path / "secret.txt").write_text("outside")
    os.symlink(tmp_path / "secret.txt", evidence / "escape.txt")
    cfg = {
        "server": {
            "storage": {
                "providers": {
                    "default": "server_default",
                    "server_default": {"path": str(tmp_path / "data"), "mode": "rw"},
                    "evidence": {"path": str(evidence), "mode": "ro", "display_name": "Evidence share"},
                }
            }
        }
    }
    mocker.patch("api.v1.storage.get_config", return_value=cfg)
    mocker.patch("datastores.sql.models.file.config", cfg)
    mocker.patch("datastores.sql.models.folder.get_config", return_value=cfg)
    return evidence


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
def ctx(session, share, mocker):
    user = User(display_name="ana", username="ana", auth_method="local", uuid=uuid.uuid4(),
                role="analyst")
    folder = Folder(display_name="Case", uuid=uuid.uuid4(), user=user)
    session.add_all([user, folder])
    session.commit()
    access = mocker.patch("api.v1.storage.check_user_access", return_value=True)
    hashes = mocker.patch("api.v1.storage.generate_hashes")
    app = FastAPI()
    app.include_router(storage.router, prefix="/storage")
    app.dependency_overrides[get_db_connection] = lambda: session
    app.dependency_overrides[get_current_active_user] = lambda: user
    return {"http": TestClient(app), "user": user, "folder": folder, "access": access,
            "hashes": hashes, "session": session}


def test_lists_only_extra_providers(ctx):
    body = ctx["http"].get("/storage/providers").json()
    assert body == [{"name": "evidence", "display_name": "Evidence share", "description": None,
                     "mode": "ro", "available": True}]


def test_browse_lists_directories_first_and_skips_escaping_links(ctx):
    body = ctx["http"].get("/storage/providers/evidence/files").json()
    assert [(e["name"], e["is_dir"]) for e in body["entries"]] == [("case1", True), ("notes.txt", False)]
    inner = ctx["http"].get("/storage/providers/evidence/files", params={"path": "case1"}).json()
    assert inner["entries"] == [{"name": "disk.raw", "path": "case1/disk.raw", "is_dir": False, "size": 64}]
    assert ctx["http"].get("/storage/providers/evidence/files", params={"path": "../"}).status_code == 400
    assert ctx["http"].get("/storage/providers/server_default/files").status_code == 404


def test_import_references_the_original(ctx, share):
    response = ctx["http"].post(
        "/storage/providers/evidence/import",
        json={"folder_id": ctx["folder"].id, "paths": ["case1/disk.raw"]},
    )
    assert response.status_code == 201, response.text
    created = response.json()
    assert created[0]["storage_key"] == "case1/disk.raw" and created[0]["filesize"] == 64
    file = ctx["session"].get(File, created[0]["id"])
    assert file.path == str(share / "case1" / "disk.raw")
    assert file.folder_id == ctx["folder"].id
    ctx["hashes"].assert_called_once_with(file_id=file.id)
    # Deleting the row never removes the evidence.
    ctx["session"].delete(file)
    ctx["session"].commit()
    assert (share / "case1" / "disk.raw").exists()


def test_import_refuses_traversal_links_and_missing_files(ctx):
    post = lambda paths: ctx["http"].post(  # noqa: E731
        "/storage/providers/evidence/import", json={"folder_id": ctx["folder"].id, "paths": paths}
    )
    assert post(["../secret.txt"]).status_code == 400
    assert post(["escape.txt"]).status_code == 400
    assert post(["case1"]).status_code == 404
    assert post(["nope.bin"]).status_code == 404


def test_import_needs_folder_write_access_and_a_writer_role(ctx):
    ctx["access"].return_value = False
    body = {"folder_id": ctx["folder"].id, "paths": ["notes.txt"]}
    assert ctx["http"].post("/storage/providers/evidence/import", json=body).status_code == 403
    ctx["access"].return_value = True
    ctx["user"].role = "viewer"
    assert ctx["http"].post("/storage/providers/evidence/import", json=body).status_code == 403
    assert ctx["http"].get("/storage/providers/evidence/files").status_code == 403
