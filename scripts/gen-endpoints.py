#!/usr/bin/env python3
# TetraTrace — b1tw1z:3
"""Write docs/ENDPOINTS.md: every API endpoint grouped by category, from the live OpenAPI schemas.

Usage: python3 scripts/gen-endpoints.py [SERVER_URL]   (default http://localhost:8710)

Reads SERVER_URL/openapi.json (sign-in routes) and SERVER_URL/api/v1/openapi.json (the API),
and the read-only POST list from server/src/lib/platform_roles.py, so the access column
follows the code. Re-run after adding endpoints.
"""

import ast
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
SERVER = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8710").rstrip("/")
METHODS = ["get", "post", "put", "patch", "delete"]

# Category order and one-line descriptions; unknown tags are appended alphabetically.
CATEGORIES = {
    "auth": ("Sign-in and tokens", "Local sign-in, registration, token refresh (API keys), logout. Outside /api/v1."),
    "health": ("Health", "Liveness check for load balancers and scripts."),
    "folders": ("Cases and folders", "Case folders, subfolders, sharing with users and groups."),
    "files": ("Evidence and files", "Upload, download, rename, previews, hashes, summaries, chat and SQL on files."),
    "workflows": ("Workflows and templates", "Build, copy, run and inspect workflows; templates; PDF reports."),
    "cases": ("Case tools", "Timeline, chain of custody, evidence verification, case export ZIP."),
    "dashboard": ("Dashboard", "Home page summary: cases, flagged findings, recent activity, worker health."),
    "assistant": ("Assistant", "Built-in FAQ and the local-model case assistant."),
    "users": ("Users and API keys", "Your profile, user search, your API keys."),
    "groups": ("Groups", "Groups used for sharing cases."),
    "admin": ("Administration", "Accounts, roles, approval, password resets, audit log."),
    "maintenance": ("Maintenance", "Retention clean-up of deleted files and empty folders."),
    "taskqueue": ("Workers and task queue", "Registered tasks, worker status, active/scheduled/reserved tasks."),
    "metrics": ("Metrics", "Prometheus-backed task metrics."),
    "configs": ("Configuration", "Server configuration the UI needs (active models, previews)."),
}

# Descriptions for endpoints whose code has no docstring (mostly upstream OpenRelik).
DESCRIPTIONS = {
    "DELETE /api/v1/folders/{folder_id}": "Delete a case or folder (owner of the folder only).",
    "GET /api/v1/folders/{folder_id}/files/": "Files in a folder.",
    "POST /api/v1/folders/{folder_id}/investigations/init": "Experimental AI investigation session (needs an external agent server).",
    "POST /api/v1/folders/{folder_id}/investigations/{session_id}": "Experimental AI investigation event stream (needs an external agent server).",
    "DELETE /api/v1/folders/{folder_id}/roles/groups/{role_id}": "Stop sharing a folder with a group.",
    "GET /api/v1/folders/{folder_id}/roles/me": "Your role on a folder (owner, editor, viewer).",
    "DELETE /api/v1/folders/{folder_id}/roles/users/{role_id}": "Stop sharing a folder with a user.",
    "PATCH /api/v1/files/{file_id}": "Rename a file (display name only; content and hashes unchanged).",
    "DELETE /api/v1/files/{file_id}": "Delete a file.",
    "POST /api/v1/files/{file_id}/sql/query": "Run a read-only SQL query on a SQLite or DuckDB file.",
    "POST /api/v1/files/{file_id}/sql/query/generate": "Ask the local model to write a SQL query for a question.",
    "GET /api/v1/files/{file_id}/sql/schemas": "Tables and columns of a SQLite or DuckDB file.",
    "POST /api/v1/files/{file_id}/summaries": "Start a local-model summary of a file.",
    "GET /api/v1/files/{file_id}/summaries/{summary_id}": "A file summary and its status.",
    "GET /api/v1/files/{file_id}/workflows": "Workflows that used a file.",
    "GET /api/v1/files/{file_id}/workflows/{workflow_id}/tasks/{task_id}": "A task of a workflow that used the file.",
    "GET /api/v1/workflows/{workflow_id}/report/": "Markdown report of a workflow.",
    "POST /api/v1/assistant/chat": "Ask the assistant: greetings and FAQ offline, case or workflow summaries, FAQ-grounded answers.",
    "GET /api/v1/taskqueue/queues/active/": "Queues each worker listens on.",
    "GET /api/v1/taskqueue/tasks/active/": "Tasks running right now, per worker.",
    "GET /api/v1/taskqueue/tasks/registered": "Every task the workers offer (fills the workflow editor).",
    "GET /api/v1/taskqueue/tasks/reserved/": "Tasks a worker has taken but not started.",
    "GET /api/v1/taskqueue/tasks/revoked/": "Tasks that were revoked (cancelled).",
    "GET /api/v1/taskqueue/tasks/scheduled/": "Tasks scheduled for later.",
    "GET /api/v1/taskqueue/workers/configurations/": "Celery configuration of each worker.",
    "GET /api/v1/taskqueue/workers/ping/": "Which workers answer right now.",
    "GET /api/v1/taskqueue/workers/reports/": "Celery report of each worker.",
    "GET /api/v1/taskqueue/workers/stats/": "Worker statistics (pool, processed tasks, uptime).",
    "GET /api/v1/configs/system/": "Server settings the UI needs: active models, preview types.",
}


def fetch(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return json.load(r)


def read_only_posts():
    src = open(os.path.join(ROOT, "server", "src", "lib", "platform_roles.py"), encoding="utf-8").read()
    for node in ast.walk(ast.parse(src)):
        if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "READ_ONLY_POST_SUFFIXES" for t in node.targets):
            return tuple(s.rstrip("/") for s in ast.literal_eval(node.value))
    return ()


def access(method, full_path, op, ro_posts):
    names = {p.get("name") for p in op.get("parameters", [])}
    signed_in = "x-csrf-token" in names or "csrf_token" in names
    if full_path.startswith("/auth/") or full_path in ("/healthz", "/login/google"):
        return "public" if full_path not in ("/auth/logout",) else "signed in"
    if not signed_in:
        return "public"
    path = full_path.rstrip("/")
    if "/admin/" in full_path or "/maintenance/" in full_path:
        if method == "get" and path.endswith("/audit"):
            return "admin, lead, auditor"
        return "admin"
    if method == "get" or (method == "post" and path.endswith(ro_posts)):
        return "signed in (case access)" if "{folder_id}" in full_path or "{file_id}" in full_path else "signed in"
    return "write: admin, lead, analyst"


def summary(op):
    text = (op.get("summary") or "").strip()
    para = re.split(r"\n\s*\n", (op.get("description") or "").strip())[0]
    para = re.sub(r"\s+", " ", para).strip()
    desc = re.split(r"(?<=[.!?])\s", para)[0] if para else ""
    if desc and (not text or text.lower().replace(" ", "") in op.get("operationId", "").replace("_", "")):
        text = desc
    return text.replace("|", "\\|")


def main():
    ro_posts = read_only_posts()
    rows = {}
    for prefix, schema in (("", fetch(f"{SERVER}/openapi.json")), ("/api/v1", fetch(f"{SERVER}/api/v1/openapi.json"))):
        for path, ops in schema.get("paths", {}).items():
            full = prefix + path
            if prefix == "" and full.startswith("/api/"):
                continue
            for method in METHODS:
                op = ops.get(method)
                if not op:
                    continue
                tag = (op.get("tags") or ["auth" if full.startswith(("/auth", "/login")) else "health"])[0]
                text = DESCRIPTIONS.get(f"{method.upper()} {full}") or summary(op)
                rows.setdefault(tag, []).append((full, method.upper(), text, access(method, full, op, ro_posts)))

    order = [t for t in CATEGORIES if t in rows] + sorted(t for t in rows if t not in CATEGORIES)
    total = sum(len(v) for v in rows.values())
    out = ["<!-- TetraTrace — b1tw1z:3 -->", "# API endpoints by category", "",
           f"{total} endpoints in {len(order)} categories, generated from the server's OpenAPI schemas by",
           "`scripts/gen-endpoints.py` (re-run it after adding endpoints). Interactive docs with curl",
           "examples: http://localhost:8711/api; the setup and recipes: [API.md](API.md).", "",
           "Scripts authenticate with an API key: `GET /auth/refresh` with header `x-openrelik-refresh-token: <key>`",
           "returns `new_access_token`; send it as `x-openrelik-access-token`. **Access** below: *public* needs no",
           "sign-in; *signed in (case access)* also needs the case shared with you; *write* is refused (403) for the",
           "read-only roles auditor and viewer.", "", "## Contents", ""]
    for tag in order:
        name = CATEGORIES.get(tag, (tag.title(), ""))[0]
        out.append(f"- [{name}](#{name.lower().replace(' ', '-').replace(',', '')}) ({len(rows[tag])})")
    for tag in order:
        name, desc = CATEGORIES.get(tag, (tag.title(), ""))
        out += ["", f"## {name}", ""] + ([desc, ""] if desc else [])
        out += ["| Method | Path | What it does | Access |", "|---|---|---|---|"]
        for full, method, text, acc in sorted(rows[tag], key=lambda r: (r[0], METHODS.index(r[1].lower()))):
            out.append(f"| `{method}` | `{full}` | {text} | {acc} |")
    path = os.path.join(ROOT, "docs", "ENDPOINTS.md")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(out) + "\n")
    print(f"Wrote {path}: {total} endpoints, {len(order)} categories")


if __name__ == "__main__":
    main()
