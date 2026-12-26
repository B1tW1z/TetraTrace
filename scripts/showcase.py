#!/usr/bin/env python3
"""Run TetraTrace end to end on the sample sets and capture what it shows.

For each sample set (samples/benign, samples/malicious) this uploads the evidence
into its own case folder, runs the matching ready-made workflow on each kind of
evidence, waits for every task, saves every text report, then signs in to the UI
in a headless browser (dark mode) and screenshots the case, each workflow and
each report.

    API_KEY=$(docker exec tetratrace-server python admin.py create-api-key admin -n showcase) \
    ADMIN_PASSWORD=... python3 scripts/showcase.py --out showcase-output

Needs a running stack (./start.sh) and, for screenshots, Python Playwright with
Chromium (pip install playwright && playwright install chromium). Without
Playwright it still runs the workflows and saves the reports.
"""

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path

API = os.environ.get("TETRATRACE_API", "http://localhost:8710")
UI = os.environ.get("TETRATRACE_UI", "http://localhost:8711")
ROOT = Path(__file__).resolve().parent.parent

# Evidence folder -> template that handles it. Files with no template get the
# "files" chain built below.
TEMPLATE_FOR = {
    "disk": ["TetraTrace: Disk image triage", "TetraTrace: Disk deep dive (extras)"],
    "network": ["TetraTrace: Network triage"],
    "email": ["TetraTrace: Phishing email"],
    "documents": ["TetraTrace: Suspicious document"],
    "logs": ["TetraTrace: Log review"],
}
FILES_CHAIN = [
    "tetratrace-worker-malware.tasks.analyze",
    "tetratrace-worker-clamav.tasks.scan",
    "tetratrace-worker-ioc.tasks.extract",
]
SKIP = re.compile(r"(LICENSE|README)", re.I)


class Api:
    def __init__(self, api_key):
        req = urllib.request.Request(f"{API}/auth/refresh", headers={"x-openrelik-refresh-token": api_key})
        with urllib.request.urlopen(req) as resp:
            self.token = json.loads(resp.read())["new_access_token"]

    def call(self, method, path, body=None, raw=None, headers=None, params=None):
        url = f"{API}/api/v1{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
        h = {"x-openrelik-access-token": self.token, **(headers or {})}
        data = raw
        if body is not None:
            data = json.dumps(body).encode()
            h["Content-Type"] = "application/json"
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=300) as resp:
                content = resp.read()
        except urllib.error.HTTPError as e:
            raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()[:400]}")
        try:
            return json.loads(content)
        except ValueError:
            return content.decode("utf-8", errors="replace")

    def upload(self, folder_id, path):
        size, chunk, ident = path.stat().st_size, 8 * 1024 * 1024, uuid.uuid4().hex
        total = max(1, -(-size // chunk))
        result = None
        with open(path, "rb") as fh:
            for i in range(total):
                part = fh.read(chunk)
                boundary = uuid.uuid4().hex
                body = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{path.name}\"\r\n"
                        f"Content-Type: application/octet-stream\r\n\r\n").encode() + part + f"\r\n--{boundary}--\r\n".encode()
                result = self.call("POST", "/files/upload", raw=body,
                                   headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
                                   params={"resumableChunkNumber": i + 1, "resumableChunkSize": chunk,
                                           "resumableCurrentChunkSize": len(part), "resumableTotalChunks": total,
                                           "resumableTotalSize": size, "resumableIdentifier": ident,
                                           "resumableFilename": path.name, "folder_id": folder_id})
        return result


def registered_tasks(api):
    return {t["task_name"]: t for t in api.call("GET", "/taskqueue/tasks/registered")}


def files_chain_spec(registered):
    tasks = []
    for name in FILES_CHAIN:
        info = registered.get(name)
        if info:
            tasks.append({**info, "type": "task", "uuid": uuid.uuid4().hex, "tasks": []})
    return {"workflow": {"type": "chain", "isRoot": True, "uuid": uuid.uuid4().hex, "tasks": tasks}}


def run_workflow(api, folder_id, file_ids, template_id=None, spec=None, name=None):
    wf = api.call("POST", f"/folders/{folder_id}/workflows/",
                  {"folder_id": folder_id, "file_ids": file_ids, "template_id": template_id})
    if name:
        api.call("PATCH", f"/folders/{folder_id}/workflows/{wf['id']}", {"display_name": name})
    if spec is None:
        spec = json.loads(api.call("GET", f"/folders/{folder_id}/workflows/{wf['id']}")["spec_json"])
    api.call("POST", f"/folders/{folder_id}/workflows/{wf['id']}/run/", {"workflow_spec": spec})
    return wf


def wait(api, folder_id, workflow_ids, timeout=3600):
    deadline = time.time() + timeout
    while time.time() < deadline:
        states = []
        for wid in workflow_ids:
            wf = api.call("GET", f"/folders/{folder_id}/workflows/{wid}")
            states += [t.get("status_short") for t in wf.get("tasks", [])]
        pending = [s for s in states if s not in ("SUCCESS", "FAILURE")]
        print(f"  {len(states) - len(pending)}/{len(states)} tasks finished", flush=True)
        if states and not pending:
            return
        time.sleep(10)
    print("  timed out waiting; continuing with what finished")


def save_reports(api, folder_id, workflows, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    summary, report_files = [], []
    for wid in workflows:
        wf = api.call("GET", f"/folders/{folder_id}/workflows/{wid}")
        summary.append(f"## {wf['display_name']}\n")
        for task in wf.get("tasks", []):
            report = task.get("task_report") or {}
            summary.append(f"- **{task.get('display_name')}**: {task.get('status_short')}"
                           f" | {report.get('summary', '-')} (priority {report.get('priority', '-')})")
            for out in task.get("output_files", []):
                name = out["display_name"]
                if not name.endswith((".txt", ".csv", ".json")) or out.get("filesize", 0) > 5_000_000:
                    continue
                content = api.call("GET", f"/files/{out['id']}/content")
                safe = re.sub(r"[^\w.-]", "_", f"{wf['display_name']}__{name}")[:180]
                (out_dir / safe).write_text(content if isinstance(content, str) else json.dumps(content, indent=2))
                report_files.append((out["id"], wf["folder"]["id"] if isinstance(wf.get("folder"), dict) else folder_id, name))
        summary.append("")
    (out_dir / "SUMMARY.md").write_text("\n".join(summary))
    return report_files


def screenshots(set_name, folder_id, workflow_folders, report_files, shots, password):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("  Playwright not installed: skipping screenshots")
        return
    shots.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        context = browser.new_context(viewport={"width": 1600, "height": 1000}, color_scheme="dark")
        context.add_init_script("localStorage.setItem('theme', 'dark')")
        page = context.new_page()
        page.goto(f"{UI}/login")
        page.wait_for_timeout(1500)
        page.screenshot(path=str(shots / "00-sign-in.png"))
        page.get_by_label("Username").first.fill("admin")
        page.get_by_label("Password").first.fill(password)
        page.get_by_role("button", name="Sign in").first.click()
        page.wait_for_timeout(3000)
        page.goto(f"{UI}/folder/{folder_id}")
        page.wait_for_timeout(4000)
        page.screenshot(path=str(shots / "01-case-folder.png"), full_page=True)
        for n, (wname, wfolder) in enumerate(workflow_folders, start=2):
            page.goto(f"{UI}/folder/{wfolder}")
            page.wait_for_timeout(4000)
            page.screenshot(path=str(shots / f"{n:02d}-workflow-{re.sub(r'[^\w]+', '-', wname)[:60]}.png"), full_page=True)
        for m, (file_id, fold, name) in enumerate(report_files, start=1):
            page.goto(f"{UI}/folder/{fold}/file/{file_id}")
            page.wait_for_timeout(2500)
            page.screenshot(path=str(shots / f"report-{m:03d}-{re.sub(r'[^\w.]+', '-', name)[:80]}.png"), full_page=True)
        if set_name == "malicious":
            for tab in ("users", "audit"):
                page.goto(f"{UI}/admin")
                page.wait_for_timeout(2500)
                if tab == "audit":
                    page.get_by_role("tab", name="Audit log").click()
                    page.wait_for_timeout(2000)
                page.screenshot(path=str(shots / f"zz-admin-{tab}.png"), full_page=True)
        browser.close()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="showcase-output")
    parser.add_argument("--sets", nargs="*", default=["benign", "malicious"])
    parser.add_argument("--no-extras", action="store_true", help="skip the deep-dive template")
    args = parser.parse_args()
    api = Api("".join(os.environ["API_KEY"].split()))
    password = os.environ.get("ADMIN_PASSWORD", "")
    templates = {t["display_name"]: t["id"] for t in api.call("GET", "/workflows/templates/")}
    registered = registered_tasks(api)
    out_root = Path(args.out)

    for set_name in args.sets:
        base = ROOT / "samples" / set_name
        print(f"== {set_name}: uploading from {base}")
        folder = api.call("POST", "/folders/", {"display_name": f"{set_name.title()} evidence ({time.strftime('%d %b %H:%M')})"})
        fid = folder["id"]
        started, workflow_folders = [], []
        for kind_dir in sorted(p for p in base.iterdir() if p.is_dir()):
            files = [f for f in sorted(kind_dir.iterdir()) if f.is_file() and not SKIP.search(f.name)]
            if not files:
                continue
            ids = [api.upload(fid, f)["id"] for f in files]
            print(f"  {kind_dir.name}: {len(ids)} file(s)")
            names = TEMPLATE_FOR.get(kind_dir.name)
            if names:
                for tname in names:
                    if tname not in templates or (args.no_extras and "extras" in tname):
                        continue
                    if "deep dive" in tname and set_name != "malicious":
                        continue
                    wf = run_workflow(api, fid, ids, template_id=templates[tname], name=f"{tname.split(': ')[1]}: {kind_dir.name}")
                    started.append(wf["id"])
            else:
                wf = run_workflow(api, fid, ids, spec=files_chain_spec(registered), name=f"Files: YARA, ClamAV, IOCs")
                started.append(wf["id"])
        print(f"  running {len(started)} workflow(s)")
        wait(api, fid, started)
        for wid in started:
            wf = api.call("GET", f"/folders/{fid}/workflows/{wid}")
            workflow_folders.append((wf["display_name"], wf.get("folder", {}).get("id", fid) if isinstance(wf.get("folder"), dict) else fid))
        reports = save_reports(api, fid, started, out_root / set_name / "reports")
        print(f"  saved {len(reports)} report(s)")
        screenshots(set_name, fid, workflow_folders, reports, out_root / set_name / "screenshots", password)
    print(f"Done: {out_root.resolve()}")


if __name__ == "__main__":
    sys.exit(main())
