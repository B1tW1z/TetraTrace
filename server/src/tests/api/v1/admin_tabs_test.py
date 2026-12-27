# TetraTrace — b1tw1z:3
# Copyright 2026 TetraTrace contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Server side of the admin page's Templates and Groups tabs, on a real (SQLite) database:
template rename / delete (admin only, soft delete) and group deletion."""

import json
import uuid

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.v1 import groups as groups_v1
from api.v1 import workflows as workflows_v1
from auth import common as common_auth
from datastores.sql.database import BaseModel, get_db_connection
from datastores.sql.models.folder import Folder
from datastores.sql.models.group import Group, GroupRole
from datastores.sql.models.role import Role
from datastores.sql.models.user import User
from datastores.sql.models.workflow import WorkflowTemplate


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    BaseModel.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    yield db
    db.close()


def make_user(db, username, role="analyst", is_admin=False):
    user = User(
        display_name=username,
        username=username,
        auth_method="local",
        uuid=uuid.uuid4(),
        role=role,
        is_admin=is_admin,
        is_active=True,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_template(db, owner, name="Disk triage"):
    template = WorkflowTemplate(
        display_name=name,
        description="Old text",
        spec_json=json.dumps({"workflow": {"type": "chain", "tasks": []}}),
        user_id=owner.id,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


@pytest.fixture
def client_for(session):
    def build(user):
        app = FastAPI()
        app.include_router(workflows_v1.router_root, prefix="/workflows")
        app.include_router(groups_v1.router, prefix="/groups")
        app.dependency_overrides[get_db_connection] = lambda: session
        app.dependency_overrides[common_auth.get_current_active_user] = lambda: user
        return TestClient(app)

    return build


# --- templates -----------------------------------------------------------------


def test_admin_deletes_template_softly(session, client_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    template = make_template(session, admin)
    other = make_template(session, admin, name="Memory triage")
    client = client_for(admin)

    assert client.delete(f"/workflows/templates/{template.id}").status_code == 204

    session.refresh(template)
    assert template.is_deleted is True  # soft delete: the row stays
    listed = [t["display_name"] for t in client.get("/workflows/templates/").json()]
    assert listed == ["Memory triage"]
    assert client.get(f"/workflows/templates/{template.id}").status_code == 404
    assert client.delete(f"/workflows/templates/{template.id}").status_code == 404
    assert client.get(f"/workflows/templates/{other.id}").status_code == 200


def test_non_admin_cannot_delete_template(session, client_for):
    analyst = make_user(session, "ana")
    template = make_template(session, analyst)

    response = client_for(analyst).delete(f"/workflows/templates/{template.id}")

    assert response.status_code == 403
    session.refresh(template)
    assert template.is_deleted is False


def test_delete_missing_template_is_404(session, client_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    assert client_for(admin).delete("/workflows/templates/999").status_code == 404


def test_rename_template_with_a_partial_body(session, client_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    template = make_template(session, admin)
    client = client_for(admin)

    response = client.patch(
        f"/workflows/templates/{template.id}", json={"display_name": "  Disk triage v2 "}
    )
    assert response.status_code == 200
    assert response.json()["display_name"] == "Disk triage v2"
    assert response.json()["description"] == "Old text"  # untouched

    response = client.patch(f"/workflows/templates/{template.id}", json={"description": ""})
    assert response.status_code == 200
    assert response.json()["description"] is None  # an empty string clears it


def test_template_update_validates(session, client_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    template = make_template(session, admin)
    client = client_for(admin)

    assert client.patch(f"/workflows/templates/{template.id}", json={"display_name": " "}).status_code == 422
    assert client.patch(f"/workflows/templates/{template.id}", json={"spec_json": "{nope"}).status_code == 422
    assert client.patch("/workflows/templates/999", json={"display_name": "x"}).status_code == 404


def test_only_owner_or_admin_can_change_a_template(session, client_for):
    owner = make_user(session, "owner")
    stranger = make_user(session, "stranger")
    template = make_template(session, owner)

    assert client_for(stranger).patch(
        f"/workflows/templates/{template.id}", json={"display_name": "Mine now"}
    ).status_code == 403
    assert client_for(owner).patch(
        f"/workflows/templates/{template.id}", json={"display_name": "Still mine"}
    ).status_code == 200


# --- groups --------------------------------------------------------------------


def test_delete_group_that_is_used_for_sharing(session, client_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    group = Group(name="Malware team", uuid=uuid.uuid4())
    group.users.append(admin)
    folder = Folder(display_name="Case 1", uuid=uuid.uuid4(), user_id=admin.id)
    session.add_all([group, folder])
    session.commit()
    session.add(GroupRole(role=Role.VIEWER, group_id=group.id, folder_id=folder.id))
    session.commit()

    response = client_for(admin).delete("/groups/Malware team")

    assert response.status_code == 204
    assert session.query(Group).filter(Group.name == "Malware team").first() is None
    assert session.query(GroupRole).count() == 0
    assert session.query(User).filter(User.username == "boss").first() is not None


def test_everyone_group_cannot_be_deleted(session, client_for):
    admin = make_user(session, "boss", role="admin", is_admin=True)
    session.add(Group(name="Everyone", uuid=uuid.uuid4()))
    session.commit()

    response = client_for(admin).delete("/groups/Everyone")

    assert response.status_code == 400
    assert session.query(Group).filter(Group.name == "Everyone").first() is not None
