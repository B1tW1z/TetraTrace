# TetraTrace — b1tw1z:3
"""Tests for the Suricata worker (suricata is mocked; eve.json is synthetic)."""

import base64
import json
import os
import subprocess

from src import tasks
from src.tasks import Priority

EVE = [
    {"timestamp": "2026-12-26T03:12:01.000000+0000", "event_type": "alert", "src_ip": "10.10.0.66", "src_port": 51000,
     "dest_ip": "10.10.0.20", "dest_port": 22, "proto": "TCP",
     "alert": {"signature": "ET SCAN Potential SSH Scan", "signature_id": 2001219, "severity": 2, "category": "Attempted Information Leak"}},
    {"timestamp": "2026-12-26T03:14:09.000000+0000", "event_type": "alert", "src_ip": "10.10.0.15", "src_port": 49200,
     "dest_ip": "203.0.113.50", "dest_port": 80, "proto": "TCP",
     "alert": {"signature": "ET MALWARE Possible PowerShell Download", "signature_id": 2999999, "severity": 1, "category": "A Network Trojan was detected"}},
    {"timestamp": "2026-12-26T03:14:08.000000+0000", "event_type": "dns", "dns": {"type": "query", "rrname": "invoice-pay.top"}},
    {"timestamp": "2026-12-26T03:14:09.000000+0000", "event_type": "http", "app_proto": "http", "http": {"hostname": "invoice-pay.top"}},
    {"timestamp": "2026-12-26T03:15:00.000000+0000", "event_type": "tls", "app_proto": "tls", "tls": {"sni": "cdn.example.com"}},
]


def test_parse_eve():
    s = tasks.parse_eve(json.dumps(e) for e in EVE)
    assert len(s["alerts"]) == 2 and s["dns"]["invoice-pay.top"] == 1
    assert s["http"]["invoice-pay.top"] == 1 and s["tls"]["cdn.example.com"] == 1
    assert s["first"] == "2026-12-26T03:12:01" and s["last"] == "2026-12-26T03:15:00"
    assert tasks.summary_priority(s) == Priority.HIGH


def test_report_lists_alerts_and_defangs():
    s = tasks.parse_eve(json.dumps(e) for e in EVE)
    text = tasks.format_report("c.pcap", s, "SUCCESS", "ET Open")
    assert "[HIGH] ET MALWARE Possible PowerShell Download  x1" in text
    assert "invoice-pay[.]top" in text
    assert "10.10.0.15:49200 -> 203.0.113.50:80" in text


def test_task_runs_suricata_and_keeps_eve(tmp_path, monkeypatch):
    pcap = tmp_path / "c.pcap"
    pcap.write_bytes(b"\xd4\xc3\xb2\xa1" + b"\x00" * 20)
    note = tmp_path / "n.txt"
    note.write_text("not a pcap")
    out = tmp_path / "out"
    out.mkdir()

    def fake(pcap_path, log_dir, bpf=""):
        with open(os.path.join(log_dir, "eve.json"), "w") as fh:
            fh.write("\n".join(json.dumps(e) for e in EVE))
        return subprocess.CompletedProcess([], 0, "", "")

    monkeypatch.setattr(tasks, "run_suricata", fake)
    result = json.loads(base64.b64decode(tasks.analyze.run(
        input_files=[{"path": str(pcap), "display_name": "c.pcap", "uuid": "a"},
                     {"path": str(note), "display_name": "n.txt", "uuid": "b"}],
        output_path=str(out))))
    names = [f["display_name"] for f in result["output_files"]]
    assert names == ["c.pcap-suricata.txt", "c.pcap-eve.json"]
    assert result["task_report"]["summary"] == "SUCCESS: 2 alert(s) in 1 capture(s)"
    assert result["task_report"]["priority"] >= 40


def test_suricata_failure_writes_failed_report(tmp_path, monkeypatch):
    pcap = tmp_path / "c.pcap"
    pcap.write_bytes(b"\xd4\xc3\xb2\xa1" + b"\x00" * 20)
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(tasks, "run_suricata", lambda *a, **k: subprocess.CompletedProcess([], 1, "", "E: pcap: truncated"))
    result = json.loads(base64.b64decode(tasks.analyze.run(
        input_files=[{"path": str(pcap), "display_name": "c.pcap", "uuid": "a"}], output_path=str(out))))
    text = open(result["output_files"][0]["path"]).read()
    assert "Status           : FAILED" in text and "truncated" in text
    assert result["task_report"]["summary"].startswith("FAILED")
