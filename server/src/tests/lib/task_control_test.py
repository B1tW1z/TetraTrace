# TetraTrace — b1tw1z:3
"""Tests for cancelling and retrying workflow tasks."""

import json
import uuid
from unittest import mock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from api.v1 import workflows as workflows_api
from auth.common import get_current_active_user
from datastores.sql.database import BaseModel, get_db_connection
from datastores.sql.models.file import File
from datastores.sql.models.folder import Folder
from datastores.sql.models.user import User
from datastores.sql.models.workflow import Task, Workflow
from lib import task_control, workflow_utils

PARENT = "openrelik-worker-extraction.tasks.image_export"
CHILD = "openrelik-worker-eztools.tasks.lecmd"


@pytest.fixture
def session():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    BaseModel.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    yield db
    db.close()


def _node(task_uuid, name, children=()):
    return {"type": "task", "uuid": task_uuid, "task_name": name, "display_name": name,
            "task_config": [], "tasks": list(children)}


@pytest.fixture
def case(session):
    """A workflow: parent (top level) -> child, and a second top-level task."""
    user = User(display_name="ana", username="ana", auth_method="local", uuid=uuid.uuid4())
    session.add(user)
    parent_folder = Folder(display_name="Case", uuid=uuid.uuid4(), user=user)
    session.add(parent_folder)
    session.flush()
    results = Folder(display_name="Run", uuid=uuid.uuid4(), user=user, parent_id=parent_folder.id)
    session.add(results)
    evidence = File(display_name="disk.raw", uuid=uuid.uuid4(), filename="disk.raw", extension="raw",
                    data_type="file:generic", filesize=10, user=user, folder=parent_folder)
    session.add(evidence)
    ids = {k: uuid.uuid4() for k in ("parent", "child", "other")}
    spec = {"workflow": {"type": "chain", "isRoot": True, "uuid": "root", "tasks": [
        _node(ids["parent"].hex, PARENT, [_node(ids["child"].hex, CHILD)]),
        _node(ids["other"].hex, PARENT),
    ]}}
    workflow = Workflow(display_name="Run", uuid=uuid.uuid4(), user=user, folder=results,
                        spec_json=json.dumps(spec), files=[evidence])
    session.add(workflow)
    tasks = {k: Task(display_name=k, uuid=v, user=user, workflow=workflow, status_short="PENDING",
                     config="{}") for k, v in ids.items()}
    session.add_all(tasks.values())
    session.commit()
    return {"user": user, "folder": parent_folder, "workflow": workflow, "tasks": tasks}


def _registered():
    return [{"task_name": n, "queue_name": n.split(".")[0]} for n in (PARENT, CHILD)]


@pytest.fixture
def dispatch(mocker):
    """Real signature building with a fake broker."""
    mocker.patch("lib.workflow_utils.get_registered_tasks", return_value=_registered())
    real = workflow_utils.create_workflow_signature
    sent = []

    def fake(*args, **kwargs):
        real(*args, **kwargs)
        sig = mock.MagicMock()
        sent.append(sig)
        return sig

    mocker.patch("lib.workflow_utils.create_workflow_signature", side_effect=fake)

    # Postgres takes the hex string get_task_signature stores; SQLite needs a UUID.
    real_create = workflow_utils.create_task_in_db

    def create(db, task):
        if isinstance(task.uuid, str):
            task.uuid = uuid.UUID(task.uuid)
        return real_create(db, task)

    mocker.patch("lib.workflow_utils.create_task_in_db", side_effect=create)
    return sent


def test_cancel_revokes_task_and_waiting_children(session, case):
    tasks = case["tasks"]
    tasks["parent"].status_short = "STARTED"
    celery = mock.MagicMock()
    cancelled = task_control.cancel_task(session, case["workflow"], tasks["parent"], "ana", celery)
    assert {t.display_name for t in cancelled} == {"parent", "child"}
    celery.control.revoke.assert_called_once_with(
        [tasks["parent"].uuid.hex, tasks["child"].uuid.hex], terminate=True, signal="SIGTERM"
    )
    assert tasks["parent"].status_short == "REVOKED"
    assert tasks["parent"].status_detail == "Cancelled by ana."
    assert "together with" in tasks["child"].status_detail
    assert tasks["other"].status_short == "PENDING"


def test_cancel_refuses_finished_task(session, case):
    case["tasks"]["other"].status_short = "SUCCESS"
    with pytest.raises(task_control.TaskControlError):
        task_control.cancel_task(session, case["workflow"], case["tasks"]["other"], "ana", mock.MagicMock())


def test_retry_top_level_task_uses_workflow_files(session, case, dispatch):
    tasks, workflow = case["tasks"], case["workflow"]
    tasks["parent"].status_short = "FAILURE"
    with mock.patch.object(Folder, "path", "/tmp/out"), mock.patch.object(File, "path", "/tmp/in"):
        new = task_control.retry_task(session, workflow, tasks["parent"], case["user"], mock.MagicMock())
    assert sorted(t.display_name for t in new) == sorted([PARENT, CHILD])
    assert all(t.status_short == "PENDING" for t in new)
    dispatch[-1].apply_async.assert_called_once()  # the outermost signature
    spec_uuids = task_control.spec_task_uuids(workflow)
    assert tasks["parent"].uuid.hex not in spec_uuids and tasks["other"].uuid.hex in spec_uuids
    # The orphaned child of the failed attempt is closed and the old rows drop out.
    assert tasks["child"].status_short == "REVOKED"
    assert "Retried by ana" in tasks["parent"].status_detail
    assert {t.display_name for t in task_control.current_tasks(workflow)} == {"other", PARENT, CHILD}


def test_retry_child_uses_parent_output(session, case, dispatch, mocker):
    tasks = case["tasks"]
    outputs = [{"uuid": "abc", "path": "/data/x.lnk", "display_name": "x.lnk"}]
    tasks["parent"].status_short = "SUCCESS"
    tasks["parent"].result = json.dumps({"output_files": outputs})
    tasks["child"].status_short = "FAILURE"
    spy = mocker.spy(workflow_utils, "get_task_signature")
    with mock.patch.object(Folder, "path", "/tmp/out"):
        new = task_control.retry_task(session, case["workflow"], tasks["child"], case["user"])
    assert [t.display_name for t in new] == [CHILD]
    assert spy.call_args.args[3] == outputs


def test_retry_refuses_when_parent_did_not_finish(session, case):
    tasks = case["tasks"]
    tasks["parent"].status_short = "FAILURE"
    tasks["child"].status_short = "REVOKED"
    with pytest.raises(task_control.TaskControlError, match="parent"):
        task_control.retry_task(session, case["workflow"], tasks["child"], case["user"])


def test_retry_refuses_running_task(session, case):
    with pytest.raises(task_control.TaskControlError, match="Only failed"):
        task_control.retry_task(session, case["workflow"], case["tasks"]["other"], case["user"])


@pytest.fixture
def client(session, case):
    app = FastAPI()
    app.include_router(workflows_api.router, prefix="/folders/{folder_id}/workflows")
    app.dependency_overrides[get_db_connection] = lambda: session
    app.dependency_overrides[get_current_active_user] = lambda: case["user"]
    return TestClient(app)


def test_cancel_endpoint(client, case, mocker):
    revoke = mocker.patch.object(workflow_utils.celery_app.control, "revoke")
    wf, task = case["workflow"], case["tasks"]["other"]
    url = f"/folders/{case['folder'].id}/workflows/{wf.id}/tasks/{task.id}"
    response = client.post(f"{url}/cancel")
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["workflow_id"] == wf.id
    assert body["tasks"][0]["status_short"] == "REVOKED"
    revoke.assert_called_once()
    assert client.post(f"{url}/cancel").status_code == 409  # already finished
    assert client.post(f"{url}/retry").status_code in (200, 409)


def test_endpoints_check_folder_and_task(client, case):
    wf, task = case["workflow"], case["tasks"]["other"]
    assert client.post(f"/folders/999/workflows/{wf.id}/tasks/{task.id}/cancel").status_code == 404
    assert client.post(f"/folders/{case['folder'].id}/workflows/{wf.id}/tasks/999/cancel").status_code == 404


def test_group_members_get_their_uuids_before_dispatch(session, case, dispatch):
    """run_workflow saves spec_json before apply_async: the uuids must already be set."""
    workflow = case["workflow"]
    root = json.loads(workflow.spec_json)["workflow"]
    before = set(task_control.subtree_uuids(root))
    with mock.patch.object(Folder, "path", "/tmp/out"):
        workflow_utils.create_workflow_signature(session, case["user"], root, [], "/tmp/out", workflow)
    after = set(task_control.subtree_uuids(root))
    assert not before & after
    assert after <= {t.uuid.hex for t in workflow.tasks}


def test_current_tasks_keeps_everything_without_a_retry(case):
    assert len(task_control.current_tasks(case["workflow"])) == 3
