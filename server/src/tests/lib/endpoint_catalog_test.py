# TetraTrace endpoint catalog tests — b1tw1z:3
"""Grouping, ordering, access and descriptions of the endpoint catalog."""

from lib import endpoint_catalog as ec

CSRF = [{"name": "x-csrf-token", "in": "header"}, {"name": "csrf_token", "in": "cookie"}]


def op(tags, summary="Do Thing", description="", params=CSRF):
    return {"tags": tags, "summary": summary, "description": description, "operationId": summary.lower().replace(" ", "_"),
            "parameters": params}


def test_catalog_groups_orders_and_marks_access():
    root = {"paths": {"/auth/local": {"post": op([], "Login", "Sign in with a password.", [])},
                      "/healthz": {"get": op([], "Healthz", "", [])}}}
    v1 = {"paths": {
        "/cases/{folder_id}/timeline": {"get": op(["cases"], "Get Case Timeline", "Every dated event.\n\nMore text.")},
        "/cases/{folder_id}/custody/verify": {"post": op(["cases"], "Verify", "Re-hash every file.")},
        "/folders/{folder_id}": {"delete": op(["folders"])},
        "/admin/audit": {"get": op(["admin"])},
        "/admin/users": {"post": op(["admin"])},
        "/assistant/faq": {"get": op(["assistant"], "Get Faq", "The built-in FAQ.", [])},
        "/weird": {"get": op(["zzz"])},
    }}
    cat = ec.build_catalog(root, v1, ["/custody/verify"])
    assert [c["tag"] for c in cat] == ["auth", "health", "folders", "cases", "assistant", "admin", "zzz"]
    by_path = {e["path"]: e for c in cat for e in c["endpoints"]}
    assert by_path["/auth/local"]["access"] == "public"
    assert by_path["/api/v1/assistant/faq"]["access"] == "public"
    assert by_path["/api/v1/cases/{folder_id}/timeline"]["access"] == "signed in (case access)"
    assert by_path["/api/v1/cases/{folder_id}/timeline"]["summary"] == "Every dated event."
    assert by_path["/api/v1/cases/{folder_id}/custody/verify"]["access"] == "signed in (case access)"
    assert by_path["/api/v1/folders/{folder_id}"]["summary"].startswith("Delete a case or folder")
    assert by_path["/api/v1/admin/audit"]["access"] == "admin, lead, auditor"
    assert by_path["/api/v1/admin/users"]["access"] == "admin"
    assert cat[-1]["name"] == "Zzz"


def test_endpoint_route_serves_the_catalog(mocker):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from api.v1 import endpoints

    endpoints._cache.clear()
    mocker.patch.object(endpoints, "_root_schema", return_value={"paths": {}})
    app = FastAPI()
    app.include_router(endpoints.router, prefix="/endpoints", tags=["reference"])
    body = TestClient(app).get("/endpoints").json()
    assert body[0]["name"] == "API reference" and body[0]["endpoints"][0]["path"] == "/api/v1/endpoints"
    endpoints._cache.clear()
