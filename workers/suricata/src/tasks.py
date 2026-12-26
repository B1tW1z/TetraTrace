# TetraTrace — b1tw1z:3
"""TetraTrace Suricata worker: IDS alerts and protocol metadata from PCAPs.

Runs Suricata offline (-r) with the ET Open rules fetched by suricata-update and
reads its eve.json: alerts (signature, severity, category, endpoints, time) plus
DNS queries, HTTP hosts and TLS server names. eve.json is kept as an output file.
"""

import json
import os
import shutil
import subprocess
import tempfile
from collections import Counter
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-suricata.tasks.analyze"
RULES = "/var/lib/suricata/rules/suricata.rules"
TIMEOUT_SECONDS = 3600
PCAP_MAGIC = (b"\xd4\xc3\xb2\xa1", b"\xa1\xb2\xc3\xd4", b"\x4d\x3c\xb2\xa1", b"\xa1\xb2\x3c\x4d", b"\x0a\x0d\x0d\x0a")

TASK_METADATA = {
    "display_name": "TetraTrace Suricata IDS",
    "description": "Suricata with the ET Open rules on packet captures: alerts by severity, DNS, HTTP and TLS metadata.",
    "task_config": [
        {
            "name": "bpf",
            "label": "BPF filter",
            "description": "Optional capture filter, e.g. 'host 10.0.0.5' or 'port 53'.",
            "type": "text",
            "required": False,
        },
    ],
}

log_root = Logger()
logger = log_root.get_logger(__name__, get_task_logger(__name__))


@signals.task_prerun.connect
def on_task_prerun(sender, task_id, task, args, kwargs, **_):
    log_root.bind(task_id=task_id, task_name=task.name, worker_name=TASK_METADATA["display_name"])


def is_pcap(path):
    with open(path, "rb") as fh:
        return fh.read(4) in PCAP_MAGIC


def run_suricata(pcap, log_dir, bpf=""):
    cmd = ["suricata", "-r", pcap, "-l", log_dir, "-k", "none", "--runmode", "single"]
    if os.path.exists(RULES):
        cmd += ["-S", RULES]
    if bpf:
        cmd.append(bpf)
    return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=TIMEOUT_SECONDS)


SEVERITY = {1: ("HIGH", Priority.HIGH), 2: ("MEDIUM", Priority.MEDIUM), 3: ("LOW", Priority.LOW)}


def parse_eve(lines):
    """Summarise eve.json lines. Returns a dict for the report."""
    alerts, event_types = [], Counter()
    dns, http, tls, protos = Counter(), Counter(), Counter(), Counter()
    first = last = None
    for line in lines:
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("event_type", "?")
        event_types[kind] += 1
        ts = event.get("timestamp", "")[:19]
        if ts:
            first = min(first or ts, ts)
            last = max(last or ts, ts)
        if event.get("app_proto"):
            protos[event["app_proto"]] += 1
        if kind == "alert":
            a = event.get("alert", {})
            alerts.append({
                "time": ts, "signature": a.get("signature", "?"), "sid": a.get("signature_id"),
                "severity": a.get("severity", 3), "category": a.get("category", ""),
                "src": f"{event.get('src_ip')}:{event.get('src_port', '')}".rstrip(":"),
                "dst": f"{event.get('dest_ip')}:{event.get('dest_port', '')}".rstrip(":"),
                "proto": event.get("proto", ""),
            })
        elif kind == "dns":
            q = event.get("dns", {})
            name = q.get("rrname") or next((x.get("rrname") for x in q.get("queries", []) if x.get("rrname")), None)
            if name:
                dns[name] += 1
        elif kind == "http":
            host = event.get("http", {}).get("hostname")
            if host:
                http[host] += 1
        elif kind == "tls":
            sni = event.get("tls", {}).get("sni")
            if sni:
                tls[sni] += 1
    return {"alerts": alerts, "event_types": event_types, "dns": dns, "http": http, "tls": tls,
            "protos": protos, "first": first, "last": last}


def summary_priority(summary):
    return max((SEVERITY.get(a["severity"], ("LOW", Priority.LOW))[1] for a in summary["alerts"]), default=Priority.INFO)


def format_report(filename, summary, status, rules_note, error=""):
    lines = ["=" * 65, "                TETRATRACE SURICATA IDS REPORT", "=" * 65, "",
             "1. SUMMARY", "-" * 65, f"Input File       : {filename}", f"Status           : {status}",
             f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", f"Rules            : {rules_note}"]
    if status != "SUCCESS":
        lines += ["", "2. ERROR", "-" * 65, error.strip()[-3000:] or "Suricata failed."]
    else:
        alerts = summary["alerts"]
        by_sig = Counter((a["severity"], a["signature"], a["category"]) for a in alerts)
        lines += [f"Traffic Window   : {summary['first'] or '-'}  to  {summary['last'] or '-'}",
                  f"Alerts           : {len(alerts)} ({len(by_sig)} distinct signatures)",
                  f"Protocols        : " + (", ".join(f"{p} {n}" for p, n in summary["protos"].most_common(8)) or "-"),
                  f"Events           : " + ", ".join(f"{k} {n}" for k, n in summary["event_types"].most_common(10)),
                  "", "2. ALERTS BY SIGNATURE (severity 1 = highest)", "-" * 65]
        for (sev, sig, cat), count in sorted(by_sig.items(), key=lambda i: (i[0][0], -i[1])):
            lines.append(f"[{SEVERITY.get(sev, ('LOW',))[0]}] {sig}  x{count}")
            if cat:
                lines.append(f"      category: {cat}")
        if not alerts:
            lines.append("No alerts.")
        lines += ["", "3. ALERT TIMELINE (first 100)", "-" * 65]
        lines += [f"{a['time']}  {a['src']} -> {a['dst']} {a['proto']}  {a['signature']}" for a in alerts[:100]] or ["None."]
        for title, counter in (("4. DNS QUERIES", summary["dns"]), ("5. HTTP HOSTS", summary["http"]), ("6. TLS SERVER NAMES (SNI)", summary["tls"])):
            lines += ["", title, "-" * 65]
            lines += [f"{n:>6}  {name.replace('.', '[.]')}" for name, n in counter.most_common(50)] or ["None."]
    lines += ["", "=" * 65, "               END OF SURICATA IDS REPORT", "=" * 65]
    return "\n".join(lines) + "\n"


def task_report(results):
    report = Report("Suricata IDS")
    ok = [(n, s) for n, s, e in results if s is not None]
    failed = [n for n, s, e in results if e]
    skipped = [n for n, s, e in results if s is None and not e]
    report.priority = max((summary_priority(s) for _, s in ok), default=Priority.INFO)
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} capture(s) could not be analysed"
    elif not ok:
        report.summary = f"SUCCESS: no packet captures among {len(results)} file(s)"
    else:
        total = sum(len(s["alerts"]) for _, s in ok)
        report.summary = f"SUCCESS: {total} alert(s) in {len(ok)} capture(s)"
    section = report.add_section()
    for name, s in ok:
        sigs = Counter(a["signature"] for a in s["alerts"])
        section.add_bullet(f"{name}: {len(s['alerts'])} alert(s)")
        for sig, count in sigs.most_common(5):
            section.add_bullet(f"{sig} x{count}", level=2)
    if skipped:
        section.add_bullet(f"Skipped (not a PCAP): {', '.join(skipped[:20])}")
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def analyze(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Run Suricata on every packet capture among the inputs."""
    log_root.bind(workflow_id=workflow_id)
    bpf = ((task_config or {}).get("bpf") or "").strip()
    rules_note = "ET Open (suricata-update)" if os.path.exists(RULES) else "none found: protocol metadata only"
    input_files = get_input_files(pipe_result, input_files or [])
    output_files, results = [], []
    for input_file in input_files:
        filename = input_file.get("display_name") or "capture"
        if not is_pcap(input_file["path"]):
            results.append((filename, None, None))
            continue
        log_dir = tempfile.mkdtemp(prefix="suricata-")
        summary, error = None, ""
        try:
            process = run_suricata(input_file["path"], log_dir, bpf)
            eve = os.path.join(log_dir, "eve.json")
            if process.returncode != 0 or not os.path.exists(eve):
                error = process.stderr or process.stdout or f"exit code {process.returncode}"
            else:
                with open(eve, encoding="utf-8", errors="replace") as fh:
                    summary = parse_eve(fh)
                eve_out = create_output_file(output_path, display_name=f"{filename}-eve", extension="json",
                                             data_type="suricata:eve:json")
                shutil.copyfile(eve, eve_out.path)
        except subprocess.TimeoutExpired:
            error = f"Timed out after {TIMEOUT_SECONDS} seconds."
        except Exception as e:
            logger.exception(f"Suricata failed for {filename}")
            error = str(e)
        finally:
            shutil.rmtree(log_dir, ignore_errors=True)
        report_file = create_output_file(output_path, display_name=f"{filename}-suricata", extension="txt",
                                         data_type="openrelik:file:text")
        with open(report_file.path, "w", encoding="utf-8") as fh:
            fh.write(format_report(filename, summary, "SUCCESS" if summary else "FAILED", rules_note, error))
        output_files.append(report_file.to_dict())
        if summary:
            output_files.append(eve_out.to_dict())
        results.append((filename, summary, None if summary else (error or "unknown error")))
    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="suricata -r",
        meta={},
        task_report=task_report(results),
    )
