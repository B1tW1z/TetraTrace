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
"""Cancel a running task, or retry a failed one, inside a workflow.

A workflow's spec_json is a tree: the root chain's tasks run in parallel on the
workflow's files, and a task's children run on that task's output files. Every task
node carries the uuid of its Task row (the Celery task id).

- Cancel revokes the task and every unfinished task below it (they would otherwise
  wait forever for an input that never comes) and marks them REVOKED.
- Retry re-dispatches a failed or cancelled task and everything below it with the
  same configuration and the same input the first attempt had: the workflow's files
  for a top-level task, the parent's output files (from the parent's stored result)
  for a child. The new attempt gets new Task rows; the old rows stay for the record,
  listed in spec_json["replaced_tasks"], and no longer count for the workflow status.

Both need the spec's uuids to match the Task rows, which holds for workflows run since
workflow_utils builds groups eagerly; for older runs cancel falls back to the task
itself and retry answers 409.
"""

import json
from typing import Iterator, Optional

from sqlalchemy.orm import Session

from datastores.sql.models.workflow import Task, Workflow

TERMINAL_STATES = {"SUCCESS", "FAILURE", "REVOKED", "REJECTED"}
RETRYABLE_STATES = {"FAILURE", "REVOKED", "REJECTED"}


class TaskControlError(ValueError):
    """The request cannot be carried out (wrong state, unknown task, ...)."""


def _load_spec(workflow: Workflow) -> tuple[Optional[dict], Optional[dict]]:
    """(whole spec, its root "workflow" node); (None, None) if there is no usable spec."""
    try:
        spec = json.loads(workflow.spec_json or "")
    except (TypeError, ValueError):
        return None, None
    if not isinstance(spec, dict) or not isinstance(spec.get("workflow"), dict):
        return None, None
    return spec, spec["workflow"]


def _spec(workflow: Workflow) -> Optional[dict]:
    return _load_spec(workflow)[1]


def _children(node: dict) -> list[dict]:
    children = list(node.get("tasks") or [])
    if isinstance(node.get("callback"), dict):
        children.append(node["callback"])
    return children


def find_node(node: dict, task_uuid: str, parent: Optional[dict] = None):
    """(node, parent) for the task with this uuid in a spec tree, or (None, None)."""
    if node.get("type") == "task" and node.get("uuid") == task_uuid:
        return node, parent
    for child in _children(node):
        found, found_parent = find_node(child, task_uuid, node)
        if found is not None:
            return found, found_parent
    return None, None


def subtree_uuids(node: dict) -> Iterator[str]:
    """The uuids of a task node and of every task below it."""
    if node.get("type") == "task" and node.get("uuid"):
        yield node["uuid"]
    for child in _children(node):
        yield from subtree_uuids(child)


def spec_task_uuids(workflow: Workflow) -> Optional[set[str]]:
    """Uuids of the tasks in the current spec, or None if the spec has none."""
    root = _spec(workflow)
    if root is None:
        return None
    uuids = set(subtree_uuids(root))
    return uuids or None


def _hex(value) -> str:
    """A task uuid as 32 hex characters (Task.uuid is a UUID; specs hold hex strings)."""
    return value.hex if hasattr(value, "hex") else str(value).replace("-", "")


def replaced_uuids(workflow: Workflow) -> set[str]:
    """Uuids of tasks a retry replaced (kept in spec_json under "replaced_tasks")."""
    spec, _ = _load_spec(workflow)
    return set((spec or {}).get("replaced_tasks") or [])


def current_tasks(workflow: Workflow) -> list[Task]:
    """The workflow's tasks without the attempts a retry replaced."""
    replaced = replaced_uuids(workflow)
    if not replaced:
        return list(workflow.tasks)
    return [t for t in workflow.tasks if not (t.uuid and _hex(t.uuid) in replaced)]


def _tasks_by_uuid(workflow: Workflow) -> dict[str, Task]:
    return {_hex(t.uuid): t for t in workflow.tasks if t.uuid}


def cancel_task(db: Session, workflow: Workflow, task: Task, username: str, celery_app) -> list[Task]:
    """Revoke a task that has not finished, plus its unfinished descendants.

    Returns the tasks that were cancelled. Raises TaskControlError if the task is done.
    """
    if task.status_short in TERMINAL_STATES:
        raise TaskControlError(f"The task has already finished ({task.status_short}).")
    uuids = [_hex(task.uuid)]
    root = _spec(workflow)
    if root is not None:
        node, _ = find_node(root, _hex(task.uuid))
        if node is not None:
            uuids = list(subtree_uuids(node))
    by_uuid = _tasks_by_uuid(workflow)
    to_cancel = [
        by_uuid[u] for u in uuids if u in by_uuid and by_uuid[u].status_short not in TERMINAL_STATES
    ]
    if task not in to_cancel:
        to_cancel.insert(0, task)
    # terminate=True stops a task that is already running; queued ones are discarded
    # by the worker when they arrive.
    celery_app.control.revoke([_hex(t.uuid) for t in to_cancel], terminate=True, signal="SIGTERM")
    for t in to_cancel:
        t.status_short = "REVOKED"
        t.status_detail = (
            f"Cancelled by {username}."
            if t is task
            else f"Cancelled by {username} together with the task it was waiting for."
        )
    db.commit()
    return to_cancel


def retry_task(db: Session, workflow: Workflow, task: Task, user, celery_app=None) -> list[Task]:
    """Run a failed or cancelled task (and the tasks below it) again.

    Returns the new Task rows. Raises TaskControlError when the retry is not possible.
    """
    # Imported here: workflow_utils builds a Celery app at import time.
    from lib import workflow_utils

    if task.status_short not in RETRYABLE_STATES:
        raise TaskControlError(
            f"Only failed or cancelled tasks can be retried (this one is {task.status_short})."
        )
    spec, root = _load_spec(workflow)
    node, parent = find_node(root, _hex(task.uuid)) if root is not None else (None, None)
    if node is None:
        raise TaskControlError("The task is not part of the workflow's current run.")

    by_uuid = _tasks_by_uuid(workflow)
    if parent is None or parent.get("type") == "chain":
        input_files = workflow_utils.workflow_input_files(workflow)
    elif parent.get("type") == "task":
        parent_task = by_uuid.get(parent.get("uuid"))
        if parent_task is None or parent_task.status_short != "SUCCESS" or not parent_task.result:
            raise TaskControlError("The task's parent did not finish, so it has no input to retry with.")
        try:
            input_files = json.loads(parent_task.result).get("output_files", [])
        except (TypeError, ValueError, AttributeError):
            raise TaskControlError("The parent task's result could not be read.")
    else:
        raise TaskControlError("Tasks inside a chord cannot be retried on their own; run the workflow again.")

    old_tasks = [by_uuid[u] for u in subtree_uuids(node) if u in by_uuid]
    running = [t for t in old_tasks if t.status_short not in TERMINAL_STATES | {"PENDING"}]
    if running:
        raise TaskControlError("A task below this one is still running; cancel it first.")

    try:
        signature = workflow_utils.create_workflow_signature(
            db, user, node, input_files, workflow.folder.path, workflow
        )
    except ValueError as error:  # e.g. the worker is no longer registered
        db.rollback()
        raise TaskControlError(str(error))

    stale = [t for t in old_tasks if t.status_short == "PENDING"]
    if stale and celery_app is not None:
        celery_app.control.revoke([_hex(t.uuid) for t in stale])
    for old in old_tasks:
        if old.status_short == "PENDING":
            old.status_short = "REVOKED"
        old.status_detail = f"{old.status_detail or ''} Retried by {user.username}.".strip()

    # create_workflow_signature wrote the new task uuids into the node in place.
    spec["replaced_tasks"] = sorted(
        set(spec.get("replaced_tasks") or []) | {_hex(t.uuid) for t in old_tasks}
    )
    workflow.spec_json = json.dumps(spec)
    signature.apply_async()
    db.add(workflow)
    db.commit()
    new_uuids = set(subtree_uuids(node))
    return [t for t in workflow.tasks if t.uuid and _hex(t.uuid) in new_uuids]
