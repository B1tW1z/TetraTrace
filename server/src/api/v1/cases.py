# TetraTrace case API — b1tw1z:3
"""Case timeline, chain of custody, case export and the home dashboard."""

import os
import re

from celery.app import Celery
from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.concurrency import run_in_threadpool
from sqlalchemy.orm import Session

from auth.common import get_current_active_user
from datastores.sql.crud.authz import check_user_access, require_access
from datastores.sql.crud.folder import (
    get_folder_from_db,
    get_root_folders_from_db,
    get_shared_folders_from_db,
)
from datastores.sql.database import get_db_connection
from datastores.sql.models.audit import AuditLog
from datastores.sql.models.role import Role
from lib import case_tools, task_control

from . import schemas

router = APIRouter()
dashboard_router = APIRouter()
celery = Celery(broker=os.getenv("REDIS_URL"), backend=os.getenv("REDIS_URL"))

READ_ROLES = [Role.VIEWER, Role.EDITOR, Role.OWNER]


def _case(db, folder_id):
    folder = get_folder_from_db(db, folder_id)
    if not folder or folder.is_deleted:
        raise HTTPException(status_code=404, detail="Case not found")
    return folder


@router.get("/{folder_id}/timeline")
@require_access(allowed_roles=READ_ROLES)
async def get_case_timeline(
    folder_id: int,
    limit: int = 5000,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> dict:
    """Every dated event the workers reported for this case, oldest first (UTC)."""
    folder = _case(db, folder_id)
    return await run_in_threadpool(case_tools.build_timeline, db, folder, max(1, min(limit, 20000)))


@router.get("/{folder_id}/custody")
@require_access(allowed_roles=READ_ROLES)
async def get_case_custody(
    folder_id: int,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> dict:
    """Files with hashes and origin, and the audit events that touched the case."""
    folder = _case(db, folder_id)

    def build():
        folders = case_tools.case_folders(db, folder)
        files = case_tools.case_files(db, folders)
        return case_tools.custody_record(db, folder, case_tools.case_audit_entries(db, folders, files))

    return await run_in_threadpool(build)


@router.post("/{folder_id}/custody/verify")
@require_access(allowed_roles=READ_ROLES)
async def verify_case_evidence(
    folder_id: int,
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> dict:
    """Re-hash every file of the case and compare with the hashes recorded when it was added.

    The result is written to the audit log (action evidence.verify) as part of the custody record.
    """
    folder = _case(db, folder_id)

    def run():
        files = case_tools.case_files(db, case_tools.case_folders(db, folder))
        results = case_tools.verify_files(files)
        bad = [r for r in results if r["status"] not in ("verified",)]
        detail = (f"{len(results) - len(bad)} of {len(results)} file(s) verified"
                  + (f"; problems: " + ", ".join(f"{r['name']} ({r['status']})" for r in bad[:20]) if bad else ""))
        db.add(AuditLog(user_id=current_user.id, username=current_user.username, action="evidence.verify",
                        method="POST", path=f"/api/v1/cases/{folder.id}/custody/verify", status_code=200,
                        detail=detail[:2000]))
        db.commit()
        return {"results": results, "verified": len(results) - len(bad), "total": len(results), "detail": detail}

    return await run_in_threadpool(run)


@router.get("/{folder_id}/export.zip")
@require_access(allowed_roles=READ_ROLES)
async def export_case(
    folder_id: int,
    tz: str = "UTC",
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> Response:
    """One ZIP: custody record, timeline, evidence hashes, every report and a PDF per workflow."""
    folder = _case(db, folder_id)
    data = await run_in_threadpool(case_tools.build_case_export, db, folder, current_user, tz)
    safe = re.sub(r"[^\w.-]+", "-", folder.display_name or "case").strip("-")[:80] or "case"
    return Response(content=data, media_type="application/zip",
                    headers={"Content-Disposition": f'attachment; filename="tetratrace-case-{safe}.zip"'})


def _worker_health():
    """Workers answering right now, named by the queue they serve (hostnames are container ids)."""
    try:
        queues = celery.control.inspect(timeout=1.0).active_queues() or {}
    except Exception:  # pylint: disable=broad-except  # broker down: report no workers
        return []
    workers = []
    for host, served in queues.items():
        names = sorted(q.get("name", "") for q in served or [] if q.get("name") and q.get("name") != "celery")
        workers.append({"name": names[0] if names else re.sub(r"^celery@", "", host), "ok": True})
    return sorted(workers, key=lambda w: w["name"])


@dashboard_router.get("/")
async def get_dashboard(
    db: Session = Depends(get_db_connection),
    current_user: schemas.User = Depends(get_current_active_user),
) -> dict:
    """Open cases, flagged findings, recent activity and worker health for the home page."""

    def build():
        cases = {f.id: f for f in get_root_folders_from_db(db, current_user)}
        for f in get_shared_folders_from_db(db, current_user):
            cases.setdefault(f.id, f)
        rows, flagged, recent = [], [], []
        totals = {"workflows": 0, "tasks": 0, "running": 0, "failed": 0}
        for folder in sorted(cases.values(), key=lambda f: f.id, reverse=True)[:50]:
            if folder.is_deleted or not check_user_access(db, current_user, READ_ROLES, folder=folder):
                continue
            workflows = case_tools.case_workflows(db, case_tools.case_folders(db, folder))
            top, running, failed, tasks, last = 0, 0, 0, 0, folder.updated_at
            for wf in workflows:
                # Attempts replaced by a retry no longer count (lib/task_control.py).
                for task in task_control.current_tasks(wf):
                    tasks += 1
                    report = task.task_report
                    prio = (report.priority or 0) if report else 0
                    top = max(top, prio)
                    summary = (report.summary or "") if report else ""
                    outcome = case_tools.task_outcome(task)
                    if outcome == "failed":
                        failed += 1
                    elif outcome == "running":
                        running += 1
                    if task.updated_at and (last is None or task.updated_at > last):
                        last = task.updated_at
                    if task.status_short in ("SUCCESS", "FAILURE") and task.updated_at:
                        recent.append({"time": task.updated_at.isoformat(), "case_id": folder.id,
                                       "case": folder.display_name, "folder_id": wf.folder_id,
                                       "workflow": wf.display_name, "task": task.display_name,
                                       "priority": prio, "status": task.status_short})
                    if prio >= 40:
                        flagged.append({
                            "case_id": folder.id, "case": folder.display_name,
                            "folder_id": wf.folder_id, "workflow_id": wf.id, "workflow": wf.display_name,
                            "task": task.display_name, "priority": prio,
                            "summary": re.sub(r"^SUCCESS:\s*", "", summary)[:240],
                            "time": task.updated_at.isoformat() if task.updated_at else None,
                        })
            totals["workflows"] += len(workflows)
            totals["tasks"] += tasks
            totals["running"] += running
            totals["failed"] += failed
            rows.append({"id": folder.id, "name": folder.display_name, "workflows": len(workflows),
                         "tasks": tasks, "running": running, "failed": failed, "top_priority": top,
                         "last_activity": last.isoformat() if last else None})
        flagged.sort(key=lambda f: (f["priority"], f["time"] or ""), reverse=True)
        rows.sort(key=lambda r: r["last_activity"] or "", reverse=True)
        recent.sort(key=lambda r: r["time"], reverse=True)
        return {"cases": rows, "flagged": flagged[:12], "recent": recent[:8], "totals": totals}

    data = await run_in_threadpool(build)
    data["workers"] = await run_in_threadpool(_worker_health)
    return data
