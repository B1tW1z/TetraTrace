#!/usr/bin/env python3
# TetraTrace — b1tw1z:3
"""End-to-end check: run each TetraTrace worker through the real server API.

Usage:
    API_KEY=$(docker exec tetratrace-server python admin.py create-api-key admin -n e2e) \
        python3 e2e_test.py SAMPLE_DIR

SAMPLE_DIR is the repository's samples/ folder (with benign/ and malicious/) (see samples/README.md). A memory
image in samples/benign/memory/ (scripts/get-memory-sample.sh) is optional. Nothing is written into SAMPLE_DIR.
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
    # Read one chunk at a time: memory images are often several GB.
    size = os.path.getsize(path)
    chunk = 8 * 1024 * 1024
    total = max(1, -(-size // chunk))
    ident = uuid.uuid4().hex
    result = None
    with open(path, "rb") as fh:
        for i in range(total):
            part = fh.read(chunk)
            result = request(
                "POST", "/api/v1/files/upload", token, files=(os.path.basename(path), part),
                params={
                    "resumableChunkNumber": i + 1, "resumableChunkSize": chunk,
                    "resumableCurrentChunkSize": len(part), "resumableTotalChunks": total,
                    "resumableTotalSize": size, "resumableIdentifier": ident,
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

    def sample(*parts):
        return os.path.join(samples, *parts)

    cases = [
        # Disk: auto mode reads both partitions of the compromised server image.
        ("disk", sample("malicious", "disk", "web01-compromised.img"), {}, "NOT cleanly unmounted"),
        ("disk", sample("benign", "disk", "workstation.img"), {}, "Cleanly unmounted"),
        ("disk", sample("malicious", "disk", "web01-compromised.img"), {"command": "mmls"}, "DOS Partition Table"),
        # Refused arguments still give a FAILED report.
        ("disk", sample("malicious", "disk", "web01-compromised.img"), {"command": "fls", "arguments": "/etc/passwd"}, "Status           : FAILED"),
        ("network", sample("malicious", "network", "suspicious-traffic.pcap"), {}, "Overall Risk Level: HIGH"),
        ("network", sample("malicious", "network", "suspicious-traffic.pcap"), {"filter": "dns"}, "Packets analysed: 24"),
        ("network", sample("benign", "network", "office-day.pcap"), {}, "Status: SUCCESS"),
        ("malware", sample("malicious", "files", "yara-test-sample.txt"), {"rules": YARA_RULE}, "Rule: TetraTrace_Test"),
        ("malware", sample("malicious", "files", "benign-test.exe"), {}, "Suspicious_Process_Injection_APIs"),
        ("malware", sample("benign", "files", "clean-document.txt"), {"rules": "rule broken {"}, "Status           : FAILED"),
    ]
    # Memory images are not in git: scripts/get-memory-sample.sh downloads one.
    mem_dir = sample("benign", "memory")
    mem = sorted(f for f in os.listdir(mem_dir) if not f.startswith(".")) if os.path.isdir(mem_dir) else []
    if mem:
        mem_path = os.path.join(mem_dir, mem[0])
        cases.append(("memory", mem_path, {"plugin": os.environ.get("MEM_PLUGIN", "windows.info.info")}, "Scan Status      : SUCCESS"))
        # Blank plugin field = one-click triage (summary + one report per plugin).
        cases.append(("memory", mem_path, {}, "TETRATRACE MEMORY TRIAGE SUMMARY"))

    uploaded, failed = {}, 0
    for worker, path, config, expect in cases:
        if path not in uploaded:
            uploaded[path] = upload(token, fid, path)["id"]
        status, content = run(
            token, fid, uploaded[path], f"tetratrace-worker-{worker}.tasks.analyze",
            f"TetraTrace {worker.title()} Analysis", config,
        )
        ok = status == "SUCCESS" and expect in content
        failed += not ok
        print(f"[{'PASS' if ok else 'FAIL'}] {worker:<8} {os.path.basename(path):<24} {config}")
        if not ok or os.environ.get("VERBOSE"):
            print(str(content)[:3000])
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
