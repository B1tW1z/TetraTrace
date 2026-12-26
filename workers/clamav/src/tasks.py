# TetraTrace — b1tw1z:3
"""TetraTrace ClamAV worker: signature-based antivirus verdicts.

All input files are scanned in one clamscan run (loading the signature database
is the slow part). Detections map to priorities: real signatures are high,
heuristic and potentially-unwanted (PUA) hits are medium, the EICAR test file is
informational.
"""

import shlex
import subprocess
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-clamav.tasks.scan"
SCAN_TIMEOUT_SECONDS = 3600

TASK_METADATA = {
    "display_name": "TetraTrace ClamAV Scan",
    "description": "Scan files with the ClamAV antivirus engine (signatures updated by freshclam).",
    "task_config": [
        {
            "name": "detect_pua",
            "label": "Detect potentially unwanted applications (PUA)",
            "description": "Also flag adware, hacking tools and similar (more noise).",
            "type": "checkbox",
            "required": False,
        },
        {
            "name": "no_archives",
            "label": "Do not look inside archives",
            "description": "By default ClamAV unpacks ZIP, RAR, 7z, MSI, OLE and more.",
            "type": "checkbox",
            "required": False,
        },
    ],
}

log_root = Logger()
logger = log_root.get_logger(__name__, get_task_logger(__name__))


@signals.task_prerun.connect
def on_task_prerun(sender, task_id, task, args, kwargs, **_):
    log_root.bind(task_id=task_id, task_name=task.name, worker_name=TASK_METADATA["display_name"])


def _truthy(value):
    return value is True or str(value).lower() in ("true", "1", "yes", "on")


def build_command(paths, detect_pua=False, archives=True):
    cmd = [
        "clamscan", "--stdout", "--no-summary", "--infected",
        "--max-filesize=4000M", "--max-scansize=4000M",
        "--alert-encrypted=yes", "--heuristic-alerts=yes",
        f"--scan-archive={'yes' if archives else 'no'}",
    ]
    if detect_pua:
        cmd.append("--detect-pua=yes")
    return cmd + list(paths)


def parse_output(stdout, paths):
    """Map clamscan "<path>[!member]: <signature> FOUND" lines to {path: [signatures]}."""
    found = {path: [] for path in paths}
    for line in stdout.splitlines():
        if not line.endswith(" FOUND"):
            continue
        location, _, signature = line[: -len(" FOUND")].rpartition(": ")
        for path in sorted(paths, key=len, reverse=True):  # longest first: /a/b before /a
            if location == path or location.startswith(path + "!") or location.startswith(path + "/"):
                member = location[len(path):].lstrip("!/")
                found[path].append((signature, member))
                break
    return found


def signature_priority(signature):
    name = signature.lower()
    if "eicar" in name:
        return Priority.INFO
    if name.startswith(("heuristics.", "pua.")):
        return Priority.MEDIUM
    return Priority.HIGH


def engine_version():
    try:
        return subprocess.run(["clamscan", "--version"], capture_output=True, text=True,
                              timeout=60).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def format_report(filename, detections, status, version, error=""):
    lines = [
        "=" * 65,
        "                TETRATRACE CLAMAV SCAN REPORT",
        "=" * 65,
        "",
        "1. SCAN DETAILS",
        "-" * 65,
        f"Input File       : {filename}",
        f"Engine           : {version}",
        f"Scan Time        : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status           : {status}",
        "",
        "2. RESULT",
        "-" * 65,
    ]
    if status != "SUCCESS":
        lines.append(error.strip() or "Scan failed.")
    elif detections:
        lines.append(f"{len(detections)} detection(s):")
        for signature, member in detections:
            where = f"  (inside: {member})" if member else ""
            lines.append(f"  {signature}{where}")
    else:
        lines.append("No signatures matched. (No match does not mean the file is safe.)")
    lines += ["", "=" * 65, "              END OF CLAMAV SCAN REPORT", "=" * 65]
    return "\n".join(lines) + "\n"


def task_report(results):
    report = Report("ClamAV scan")
    failed = [n for n, d, ok in results if not ok]
    hits = {n: d for n, d, ok in results if ok and d}
    report.priority = max(
        (signature_priority(sig) for d in hits.values() for sig, _ in d), default=Priority.INFO
    )
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} file(s) could not be scanned"
    elif hits:
        report.summary = f"SUCCESS: detections in {len(hits)} of {len(results)} file(s)"
    else:
        report.summary = f"SUCCESS: {len(results)} file(s) scanned, no detections"
    section = report.add_section()
    for name, detections, ok in results:
        if not ok:
            section.add_bullet(f"FAILED {name}")
        else:
            section.add_bullet(f"{name}: " + (", ".join(s for s, _ in detections) or "clean"))
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def scan(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Scan all input files with ClamAV."""
    log_root.bind(workflow_id=workflow_id)
    task_config = task_config or {}
    input_files = get_input_files(pipe_result, input_files or [])
    paths = [f["path"] for f in input_files]
    cmd = build_command(paths, _truthy(task_config.get("detect_pua")),
                        not _truthy(task_config.get("no_archives")))

    error = ""
    found = {path: [] for path in paths}
    ok = bool(paths)
    if paths:
        logger.info(f"Running: {shlex.join(cmd[:10])} ... ({len(paths)} file(s))")
        try:
            process = subprocess.run(cmd, capture_output=True, text=True, errors="replace",
                                     timeout=SCAN_TIMEOUT_SECONDS)
            # Exit codes: 0 clean, 1 something found, 2 error.
            if process.returncode in (0, 1):
                found = parse_output(process.stdout, paths)
            else:
                ok, error = False, process.stderr or process.stdout
        except subprocess.TimeoutExpired:
            ok, error = False, f"Timed out after {SCAN_TIMEOUT_SECONDS} seconds."
        except OSError as e:
            ok, error = False, str(e)

    version = engine_version()
    output_files, results = [], []
    for input_file in input_files:
        filename = input_file.get("display_name") or "Input File"
        detections = found.get(input_file["path"], [])
        output_file = create_output_file(output_path, display_name=f"{filename}-clamav",
                                         extension="txt", data_type="openrelik:file:text")
        with open(output_file.path, "w", encoding="utf-8") as fh:
            fh.write(format_report(filename, detections, "SUCCESS" if ok else "FAILED", version, error))
        output_files.append(output_file.to_dict())
        results.append((filename, detections, ok))

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="clamscan",
        meta={"detections": {name: [s for s, _ in d] for name, d, _ in results}},
        task_report=task_report(results),
    )
