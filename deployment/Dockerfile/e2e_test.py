#!/usr/bin/env python3
"""End-to-end check: run each TetraTrace worker through the real server API.

Usage:
    API_KEY=$(docker exec tetratrace-server python admin.py create-api-key admin -n e2e) \
        python3 e2e_test.py SAMPLE_DIR

SAMPLE_DIR must contain: disk.img (ext4 image), capture.pcap, memory image
(memory.*, optional), and the script creates the YARA sample itself.
Only the Python standard library is used.
"""

import json
import os
import sys
import time
import urllib.parse
import urllib.request
import uuid

API = os.environ.get("TETRATRACE_API", "http://localhost:8710")
YARA_RULE = 'rule TetraTrace_Test { strings: $a = "TETRATRACE_TEST_STRING" condition: $a }'


def request(method, path, token, body=None, files=None, params=None):
    url = f"{API}{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {"x-openrelik-access-token": token} if token else {}
    data = None
    if files:
        boundary = uuid.uuid4().hex
        name, content = files
        data = (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; "
            f"filename=\"{name}\"\r\nContent-Type: application/octet-stream\r\n\r\n"
        ).encode() + content + f"\r\n--{boundary}--\r\n".encode()
        headers["Content-Type"] = f"multipart/form-data; boundary={boundary}"
    elif body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            raw = resp.read()
    except urllib.error.HTTPError as e:
        raise SystemExit(f"{method} {path} -> {e.code}: {e.read().decode()[:500]}")
    try:
        return json.loads(raw)
    except ValueError:
        return raw.decode(errors="replace")


def access_token(api_key):
    req = urllib.request.Request(
        f"{API}/auth/refresh", headers={"x-openrelik-refresh-token": api_key}
    )
    with urllib.request.urlopen(req) as resp:
        return json.loads(resp.read())["new_access_token"]


def upload(token, folder_id, path):
    content = open(path, "rb").read()
    chunk = 8 * 1024 * 1024
    total = max(1, -(-len(content) // chunk))
    ident = uuid.uuid4().hex
    result = None
    for i in range(total):
        part = content[i * chunk:(i + 1) * chunk]
        result = request(
            "POST", "/api/v1/files/upload", token, files=(os.path.basename(path), part),
            params={
                "resumableChunkNumber": i + 1, "resumableChunkSize": chunk,
                "resumableCurrentChunkSize": len(part), "resumableTotalChunks": total,
                "resumableTotalSize": len(content), "resumableIdentifier": ident,
                "resumableFilename": os.path.basename(path), "folder_id": folder_id,
            },
        )
    return result


def run(token, folder_id, file_id, task_name, display_name, config):
    wf = request("POST", f"/api/v1/folders/{folder_id}/workflows/", token,
                 {"folder_id": folder_id, "file_ids": [file_id]})
    spec = {"workflow": {"type": "chain", "isRoot": True, "tasks": [{
        "type": "task", "task_name": task_name, "display_name": display_name,
        "task_config": [{"name": k, "value": v} for k, v in config.items()],
        "tasks": [],
    }]}}
    request("POST", f"/api/v1/folders/{folder_id}/workflows/{wf['id']}/run/", token,
            {"workflow_spec": spec})
    for _ in range(300):
        wf = request("GET", f"/api/v1/folders/{folder_id}/workflows/{wf['id']}", token)
        task = wf["tasks"][0]
        if task["status_short"] in ("SUCCESS", "FAILURE"):
            break
        time.sleep(2)
    if task["status_short"] != "SUCCESS":
        return task["status_short"], task.get("error_exception") or ""
    contents = []
    for out in task["output_files"]:  # triage produces several reports
        if out["display_name"].endswith(".txt.txt"):
            return "BAD OUTPUT NAME", out["display_name"]
        contents.append(request("GET", f"/api/v1/files/{out['id']}/content", token))
    return "SUCCESS", "\n".join(contents)


def main():
    samples = sys.argv[1]
    token = access_token("".join(os.environ["API_KEY"].split()))
    folder = request("POST", "/api/v1/folders/", token, {"display_name": f"e2e {time.ctime()}"})
    fid = folder["id"]

    yara_sample = os.path.join(samples, "yara-sample.txt")
    with open(yara_sample, "w") as fh:
        fh.write("harmless test file containing TETRATRACE_TEST_STRING\n")

    cases = [
        ("disk", "disk.img", {"command": "fsstat"}, "File System Type: Ext4"),
        ("disk", "disk.img", {"command": "fls", "arguments": "-r"}, "lost+found"),
        ("network", "capture.pcap", {}, "OVERALL RISK ASSESSMENT"),
        ("malware", "yara-sample.txt", {"rules": YARA_RULE}, "Rule: TetraTrace_Test"),
    ]
    mem = [f for f in os.listdir(samples) if f.startswith("memory.")]
    if mem:
        cases.append(("memory", mem[0], {"plugin": os.environ.get("MEM_PLUGIN", "windows.info.info")}, "Scan Status      : SUCCESS"))
        # Blank plugin field = one-click triage (summary + one report per plugin).
        cases.append(("memory", mem[0], {}, "TETRATRACE MEMORY TRIAGE SUMMARY"))

    uploaded, failed = {}, 0
    for worker, name, config, expect in cases:
        if name not in uploaded:
            uploaded[name] = upload(token, fid, os.path.join(samples, name))["id"]
        status, content = run(
            token, fid, uploaded[name], f"tetratrace-worker-{worker}.tasks.analyze",
            f"TetraTrace {worker.title()} Analysis", config,
        )
        ok = status == "SUCCESS" and expect in content
        failed += not ok
        print(f"[{'PASS' if ok else 'FAIL'}] {worker:<8} {name:<16} {config}")
        if not ok or os.environ.get("VERBOSE"):
            print(str(content)[:3000])
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
