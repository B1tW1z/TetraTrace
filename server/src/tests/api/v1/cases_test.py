# TetraTrace case API tests — b1tw1z:3
"""Endpoints for timeline, custody, export and the dashboard."""

from types import SimpleNamespace as NS


def test_timeline_and_custody(fastapi_test_client, mocker, folder_db_model):
    mocker.patch("api.v1.cases.get_folder_from_db", return_value=folder_db_model)
    mocker.patch("api.v1.cases.case_tools.build_timeline", return_value={"events": [], "total": 0, "truncated": False})
    assert fastapi_test_client.get("/cases/1/timeline").json()["total"] == 0
    mocker.patch("api.v1.cases.case_tools.case_folders", return_value=[folder_db_model])
    mocker.patch("api.v1.cases.case_tools.case_files", return_value=[])
    mocker.patch("api.v1.cases.case_tools.case_audit_entries", return_value=[])
    body = fastapi_test_client.get("/cases/1/custody").json()
    assert body["case"]["name"] == folder_db_model.display_name and body["files"] == []


def test_verify_writes_an_audit_entry(fastapi_test_client, mocker, folder_db_model, db):
    mocker.patch("api.v1.cases.get_folder_from_db", return_value=folder_db_model)
    mocker.patch("api.v1.cases.case_tools.case_folders", return_value=[folder_db_model])
    mocker.patch("api.v1.cases.case_tools.case_files", return_value=[])
    mocker.patch("api.v1.cases.case_tools.verify_files",
                 return_value=[{"name": "a", "status": "verified"}, {"name": "b", "status": "MISMATCH"}])
    body = fastapi_test_client.post("/cases/1/custody/verify").json()
    assert body["verified"] == 1 and body["total"] == 2 and "b (MISMATCH)" in body["detail"]
    entry = db.add.call_args[0][0]
    assert entry.action == "evidence.verify" and "1 of 2" in entry.detail


def test_export_zip(fastapi_test_client, mocker, folder_db_model):
    mocker.patch("api.v1.cases.get_folder_from_db", return_value=folder_db_model)
    mocker.patch("api.v1.cases.case_tools.build_case_export", return_value=b"PK\x03\x04")
    r = fastapi_test_client.get("/cases/1/export.zip")
    assert r.status_code == 200 and r.headers["content-type"] == "application/zip"
    assert 'filename="tetratrace-case-' in r.headers["content-disposition"]


def test_missing_case_is_404(fastapi_test_client, mocker):
    mocker.patch("datastores.sql.crud.authz.Folder")
    mocker.patch("api.v1.cases.get_folder_from_db", return_value=None)
    assert fastapi_test_client.get("/cases/99/timeline").status_code in (403, 404)


def test_dashboard(fastapi_test_client, mocker, folder_db_model):
    from datetime import datetime
    task = NS(status_short="SUCCESS", updated_at=datetime(2026, 12, 27, 10, 0), display_name="Email",
              task_report=NS(priority=80, summary="SUCCESS: 2 suspicious"))
    failed = NS(status_short="FAILURE", updated_at=None, display_name="X", task_report=None)
    wf = NS(id=3, folder_id=4, display_name="Phishing", tasks=[task, failed], spec_json="")
    mocker.patch("api.v1.cases.get_root_folders_from_db", return_value=[folder_db_model])
    mocker.patch("api.v1.cases.get_shared_folders_from_db", return_value=[])
    mocker.patch("api.v1.cases.check_user_access", return_value=True)
    mocker.patch("api.v1.cases.case_tools.case_folders", return_value=[folder_db_model])
    mocker.patch("api.v1.cases.case_tools.case_workflows", return_value=[wf])
    mocker.patch("api.v1.cases._worker_health", return_value=[{"name": "w1", "ok": True}])
    body = fastapi_test_client.get("/dashboard/").json()
    assert body["totals"] == {"workflows": 1, "tasks": 2, "running": 0, "failed": 1}
    assert body["cases"][0]["top_priority"] == 80
    assert body["flagged"][0]["summary"] == "2 suspicious" and body["workers"][0]["name"] == "w1"
    assert body["recent"][0]["task"] == "Email" and body["recent"][0]["priority"] == 80


# TetraTrace — b1tw1z:3 · QA pass B: a step with no input it can read is "not applicable",
# a cancelled task is not "running", and attempts replaced by a retry do not count.
def test_dashboard_counts_not_applicable_cancelled_and_replaced(fastapi_test_client, mocker, folder_db_model):
    import json

    ok = NS(uuid=NS(hex="a" * 32), status_short="SUCCESS", updated_at=None, display_name="A",
            task_report=None, error_exception=None)
    na = NS(uuid=NS(hex="b" * 32), status_short="FAILURE", updated_at=None, display_name="LECmd",
            task_report=None, error_exception="ValueError('No input files provided to LECmd.exe.')")
    floss = NS(uuid=NS(hex="c" * 32), status_short="FAILURE", updated_at=None, display_name="FLOSS",
               task_report=None,
               error_exception="RuntimeError('FLOSS currently supports the following formats ...: PE')")
    cancelled = NS(uuid=NS(hex="d" * 32), status_short="REVOKED", updated_at=None, display_name="C",
                   task_report=None, error_exception=None)
    old_try = NS(uuid=NS(hex="e" * 32), status_short="FAILURE", updated_at=None, display_name="Old",
                 task_report=None, error_exception="boom")
    broken = NS(uuid=NS(hex="f" * 32), status_short="FAILURE", updated_at=None, display_name="B",
                task_report=None, error_exception="boom")
    spec = json.dumps({"workflow": {"type": "chain", "tasks": []}, "replaced_tasks": ["e" * 32]})
    wf = NS(id=3, folder_id=4, display_name="W", spec_json=spec,
            tasks=[ok, na, floss, cancelled, old_try, broken])
    mocker.patch("api.v1.cases.get_root_folders_from_db", return_value=[folder_db_model])
    mocker.patch("api.v1.cases.get_shared_folders_from_db", return_value=[])
    mocker.patch("api.v1.cases.check_user_access", return_value=True)
    mocker.patch("api.v1.cases.case_tools.case_folders", return_value=[folder_db_model])
    mocker.patch("api.v1.cases.case_tools.case_workflows", return_value=[wf])
    mocker.patch("api.v1.cases._worker_health", return_value=[])
    body = fastapi_test_client.get("/dashboard/").json()
    assert body["totals"] == {"workflows": 1, "tasks": 5, "running": 0, "failed": 1}
    assert body["cases"][0]["failed"] == 1 and body["cases"][0]["running"] == 0
