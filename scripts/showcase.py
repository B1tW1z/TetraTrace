#!/usr/bin/env python3
# TetraTrace — b1tw1z:3
"""Run TetraTrace end to end on the sample sets and capture what it shows.

For each sample set (samples/benign, samples/malicious) this uploads the evidence
into its own case folder, runs the matching ready-made workflow on each kind of
evidence, waits for every task, saves every text report, then signs in to the UI
in a headless browser (dark mode) and screenshots the case, each workflow and
each report.

Memory triage runs too when scripts/get-memory-sample.sh has put the clean memory
image in samples/benign/memory/ (skipped otherwise). To run only that part:
    python3 scripts/showcase.py --sets benign --only memory --out showcase-output

    API_KEY=$(docker exec tetratrace-server python admin.py create-api-key admin -n showcase) \
        python3 scripts/showcase.py --out showcase-output
    ADMIN_PASSWORD=... node scripts/showcase-screens.mjs showcase-output/manifest.json

Needs a running stack (./start.sh). The screenshot step needs Node with
puppeteer-core (npm install puppeteer-core) and a Chrome or Chromium (CHROME=path).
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
    # Memory images are not in git: scripts/get-memory-sample.sh downloads a clean
    # one to samples/benign/memory/. Without it the folder is empty and skipped.
    "memory": ["TetraTrace: Memory triage"],
}
FILES_CHAIN = [
    "tetratrace-worker-malware.tasks.analyze",
    "tetratrace-worker-clamav.tasks.scan",
    "tetratrace-worker-ioc.tasks.extract",
    "tetratrace-worker-metadata.tasks.extract",
]
SKIP = re.compile(r"(^\.|LICENSE|README)", re.I)  # dotfiles: partial downloads


class Api:
    def __init__(self, api_key):
        self.api_key = api_key
        self.refresh()

    def refresh(self):
        # Access tokens are short-lived; long runs (memory triage) outlast them.
        req = urllib.request.Request(f"{API}/auth/refresh", headers={"x-openrelik-refresh-token": self.api_key})
        with urllib.request.urlopen(req) as resp:
            self.token = json.loads(resp.read())["new_access_token"]

    def call(self, method, path, body=None, raw=None, headers=None, params=None, retry=True):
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
            if e.code == 401 and retry:
                self.refresh()
                return self.call(method, path, body, raw, headers, params, retry=False)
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
                # /download is the raw file; /content is an HTML page for the browser.
                content = api.call("GET", f"/files/{out['id']}/download")
                safe = re.sub(r"[^\w.-]", "_", f"{wf['display_name']}__{name}")[:180]
                (out_dir / safe).write_text(content if isinstance(content, str) else json.dumps(content, indent=2))
                report_files.append((out["id"], wf["folder"]["id"] if isinstance(wf.get("folder"), dict) else folder_id, name))
        summary.append("")
    (out_dir / "SUMMARY.md").write_text("\n".join(summary))
    return report_files


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="showcase-output")
    parser.add_argument("--sets", nargs="*", default=["benign", "malicious"])
    parser.add_argument("--no-extras", action="store_true", help="skip the deep-dive template")
    parser.add_argument("--only", nargs="*", metavar="KIND",
                        help="only these evidence folders, e.g. --sets benign --only memory")
    args = parser.parse_args()
    api = Api("".join(os.environ["API_KEY"].split()))
    templates = {t["display_name"]: t["id"] for t in api.call("GET", "/workflows/templates/")}
    registered = registered_tasks(api)
    out_root = Path(args.out)
    manifest = []

    for set_name in args.sets:
        base = ROOT / "samples" / set_name
        print(f"== {set_name}: uploading from {base}")
        title = f"{set_name.title()} evidence" + (f" - {', '.join(args.only)}" if args.only else "")
        folder = api.call("POST", "/folders/", {"display_name": f"{title} ({time.strftime('%d %b %H:%M')})"})
        fid = folder["id"]
        started, workflow_folders = [], []
        for kind_dir in sorted(p for p in base.iterdir() if p.is_dir()):
            if args.only and kind_dir.name not in args.only:
                continue
            files = [f for f in sorted(kind_dir.iterdir()) if f.is_file() and not SKIP.search(f.name)]
            if not files:
                if kind_dir.name == "memory":
                    print("  memory: no image, skipped (get one with scripts/get-memory-sample.sh)")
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
                wf = run_workflow(api, fid, ids, spec=files_chain_spec(registered), name="Files: YARA, ClamAV, IOCs, metadata")
                started.append(wf["id"])
        print(f"  running {len(started)} workflow(s)")
        wait(api, fid, started)
        for wid in started:
            wf = api.call("GET", f"/folders/{fid}/workflows/{wid}")
            workflow_folders.append((wf["display_name"], wf.get("folder", {}).get("id", fid) if isinstance(wf.get("folder"), dict) else fid))
        reports = save_reports(api, fid, started, out_root / set_name / "reports")
        print(f"  saved {len(reports)} report(s)")
        manifest.append({"set": set_name, "folder_id": fid, "workflows": workflow_folders,
                         "reports": [{"file_id": f, "folder_id": d, "name": n} for f, d, n in reports]})
    (out_root / "manifest.json").write_text(json.dumps(manifest, indent=2))
    print("Screenshots: node scripts/showcase-screens.mjs " + str(out_root / "manifest.json"))
    print(f"Done: {out_root.resolve()}")


if __name__ == "__main__":
    sys.exit(main())
