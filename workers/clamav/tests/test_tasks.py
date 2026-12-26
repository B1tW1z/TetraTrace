# TetraTrace — b1tw1z:3
"""Tests for the ClamAV worker (clamscan is mocked)."""

import base64
import json
import subprocess

from src import tasks
from src.tasks import Priority


def test_build_command():
    cmd = tasks.build_command(["/a", "/b"], detect_pua=True, archives=False)
    assert cmd[0] == "clamscan" and cmd[-2:] == ["/a", "/b"]
    assert "--detect-pua=yes" in cmd and "--scan-archive=no" in cmd


def test_parse_output_maps_members_to_files():
    out = (
        "/data/x/invoice.zip!(1)invoice.exe: Win.Trojan.AgentTesla-1 FOUND\n"
        "/data/x/eicar.com: Win.Test.EICAR_HDB-1 FOUND\n"
        "/data/x/eicar.com.bak: OK\n"
    )
    found = tasks.parse_output(out, ["/data/x/invoice.zip", "/data/x/eicar.com", "/data/x/eicar.com.bak"])
    assert found["/data/x/invoice.zip"] == [("Win.Trojan.AgentTesla-1", "(1)invoice.exe")]
    assert found["/data/x/eicar.com"] == [("Win.Test.EICAR_HDB-1", "")]
    assert found["/data/x/eicar.com.bak"] == []


def test_priorities():
    assert tasks.signature_priority("Win.Test.EICAR_HDB-1") == Priority.INFO
    assert tasks.signature_priority("Heuristics.Encrypted.Zip") == Priority.MEDIUM
    assert tasks.signature_priority("PUA.Win.Tool.Mimikatz") == Priority.MEDIUM
    assert tasks.signature_priority("Win.Trojan.Emotet-9") == Priority.HIGH


def _run(tmp_path, monkeypatch, returncode, stdout="", stderr=""):
    files = []
    for name in ("a.exe", "b.txt"):
        p = tmp_path / name
        p.write_bytes(b"x")
        files.append({"path": str(p), "display_name": name, "uuid": name})
    out = tmp_path / "out"
    out.mkdir()

    def fake_run(cmd, **kwargs):
        if "--version" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "ClamAV 1.4.1/27500/Thu Dec 25 2026", "")
        return subprocess.CompletedProcess(cmd, returncode, stdout.format(a=files[0]["path"]), stderr)

    monkeypatch.setattr(tasks.subprocess, "run", fake_run)
    result = json.loads(base64.b64decode(tasks.scan.run(input_files=files, output_path=str(out))))
    return result, [open(f["path"]).read() for f in result["output_files"]]


def test_detection_flags_task(tmp_path, monkeypatch):
    result, texts = _run(tmp_path, monkeypatch, 1, "{a}: Win.Trojan.Agent-1 FOUND\n")
    assert "Win.Trojan.Agent-1" in texts[0] and "No signatures matched" in texts[1]
    assert result["task_report"]["priority"] >= 40
    assert result["task_report"]["summary"] == "SUCCESS: detections in 1 of 2 file(s)"


def test_engine_error_gives_failed_reports(tmp_path, monkeypatch):
    result, texts = _run(tmp_path, monkeypatch, 2, stderr="LibClamAV Error: cli_loaddbdir(): No supported database files found")
    assert all("Status           : FAILED" in t and "No supported database" in t for t in texts)
    assert result["task_report"]["summary"].startswith("FAILED")
