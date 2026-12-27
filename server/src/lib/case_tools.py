# TetraTrace case tools — b1tw1z:3
"""Case-level views: merged timeline, chain of custody, case export.

A case is a top-level folder; each workflow lives in a subfolder of it. Everything here
reads what the workers already wrote: no evidence is changed.
"""

import csv
import hashlib
import html
import io
import json
import re
import zipfile
from datetime import datetime, timedelta, timezone

from lib.pdf_report import build_workflow_pdf

MAX_DEPTH = 4
MAX_REPORT_BYTES = 5 * 1024 * 1024
TEXT_EXTENSIONS = {"txt", "log", "csv", "md", "json", "html", "htm", "tsv"}
SEVERITY_RANK = {"CRITICAL": 80, "HIGH": 40, "MEDIUM": 20, "LOW": 10, "INFO": 5}
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}

# Times that describe the analysis run, not the evidence.
NOISE = re.compile(r"(Analysis Time|Analysis time|Scan Time|Engine\s*:|Traffic Window|Generated|"
                   r"\[System\]|FileModifyDate|FileAccessDate|FileInodeChangeDate|Last Checked)")

_TZ = r"(Z|[+-]\d{2}:?\d{2})?"
PATTERNS = [
    # 2026-11-24T02:11:13, 2026-12-20 02:47:00 (UTC), with optional fraction and offset
    ("iso", re.compile(r"(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2}):(\d{2})(?:\.\d+)?" + _TZ)),
    # ExifTool 2026:12:26 17:08:28+00:00
    ("exif", re.compile(r"(\d{4}):(\d{2}):(\d{2}) (\d{2}):(\d{2}):(\d{2})" + _TZ)),
    # Apache 24/Nov/2026:02:16:57 +0000
    ("apache", re.compile(r"(\d{2})/([A-Z][a-z]{2})/(\d{4}):(\d{2}):(\d{2}):(\d{2})(?: ([+-]\d{4}))?")),
    # RFC 2822 Tue, 24 Nov 2026 01:58:33 +0000
    ("rfc2822", re.compile(r"(\d{1,2}) ([A-Z][a-z]{2}) (\d{4}) (\d{2}):(\d{2}):(\d{2})(?: ([+-]\d{4}))?")),
    # syslog Nov 24 02:20:23 (no year)
    ("syslog", re.compile(r"\b([A-Z][a-z]{2}) +(\d{1,2}) (\d{2}):(\d{2}):(\d{2})\b")),
]
HEADING = re.compile(r"^\s*\[(CRITICAL|HIGH|MEDIUM|LOW|INFO)\]\s*(.*)")


def _offset(text):
    if not text or text == "Z":
        return timezone.utc
    sign = -1 if text[0] == "-" else 1
    digits = text[1:].replace(":", "")
    return timezone(sign * timedelta(hours=int(digits[:2]), minutes=int(digits[2:4] or 0)))


def parse_time(line, reference_year):
    """First timestamp in a line -> (aware datetime, matched text, approximate) or None."""
    for kind, pattern in PATTERNS:
        m = pattern.search(line)
        if not m:
            continue
        g = m.groups()
        try:
            if kind in ("iso", "exif"):
                dt = datetime(int(g[0]), int(g[1]), int(g[2]), int(g[3]), int(g[4]), int(g[5]),
                              tzinfo=_offset(g[6]))
            elif kind == "apache":
                dt = datetime(int(g[2]), MONTHS[g[1]], int(g[0]), int(g[3]), int(g[4]), int(g[5]),
                              tzinfo=_offset(g[6]))
            elif kind == "rfc2822":
                dt = datetime(int(g[2]), MONTHS[g[1]], int(g[0]), int(g[3]), int(g[4]), int(g[5]),
                              tzinfo=_offset(g[6]))
            else:  # syslog: no year; take the reference year, or the one before for later months
                month = MONTHS[g[0]]
                year = reference_year.year - (1 if month > reference_year.month else 0)
                dt = datetime(year, month, int(g[1]), int(g[2]), int(g[3]), int(g[4]), tzinfo=timezone.utc)
        except (KeyError, ValueError):
            continue
        if not 1990 <= dt.year <= reference_year.year + 1:
            continue
        return dt.astimezone(timezone.utc), m.group(0), kind == "syslog"
    return None


def report_text(raw):
    """Worker reports are often HTML-wrapped <pre> text: strip tags and entities."""
    text = raw.decode("utf-8", errors="replace")
    if "<pre" in text[:2000] or "<html" in text[:500]:
        text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text)


def events_from_report(text, source, workflow, file_name, reference):
    """Dated lines of one report as timeline events."""
    events, heading, severity = [], None, None
    for line in text.splitlines():
        h = HEADING.match(line)
        if h:
            severity, heading = h.group(1), h.group(2).strip()
        elif line.strip() and not line.startswith((" ", "\t")):
            heading, severity = None, None  # a new unindented section
        if NOISE.search(line):
            continue
        found = parse_time(line, reference)
        if not found:
            continue
        when, matched, approx = found
        detail = re.sub(r"\s+", " ", line.replace(matched, " ")).strip(" -:|")
        if heading and not h:
            title = f"{heading}: {detail}" if detail else heading
        else:
            title = detail or heading or "(event)"
        events.append({
            "time": when.isoformat(),
            "approximate": approx,
            "severity": severity or "INFO",
            "source": source,
            "workflow": workflow,
            "file": file_name,
            "text": title[:400],
        })
    return events


# Upstream workers (EZ Tools, FLOSS, ...) raise when a step gets no file it can read,
# e.g. LECmd on a case with no .lnk files or FLOSS on a script. The step had nothing to
# analyse: that is "not applicable", not a broken tool, so it does not count as failed.
NOT_APPLICABLE_PATTERNS = (
    re.compile(r"No input files provided", re.I),
    re.compile(r"currently supports the following formats", re.I),
    re.compile(r"no (?:supported|matching|compatible) (?:input )?files?", re.I),
)
CANCELLED_STATES = {"REVOKED", "REJECTED"}


def is_not_applicable(task) -> bool:
    """A failed task whose error says it had no input it could analyse."""
    if getattr(task, "status_short", None) != "FAILURE":
        return False
    text = f"{getattr(task, 'error_exception', '') or ''}"
    return any(p.search(text) for p in NOT_APPLICABLE_PATTERNS)


def task_outcome(task) -> str:
    """One of done, failed, not_applicable, cancelled, running, for counts and stamps."""
    status = getattr(task, "status_short", None)
    report = getattr(task, "task_report", None)
    summary = (getattr(report, "summary", None) or "") if report else ""
    if status in CANCELLED_STATES:
        return "cancelled"
    if is_not_applicable(task):
        return "not_applicable"
    if status == "FAILURE" or summary.startswith("FAILED"):
        return "failed"
    if status == "SUCCESS":
        return "done"
    return "running"


def case_folders(db, folder, depth=0):
    from datastores.sql.crud.folder import get_subfolders_from_db

    folders = [folder]
    if depth < MAX_DEPTH:
        for sub in get_subfolders_from_db(db, folder.id):
            if not sub.is_deleted:
                folders += case_folders(db, sub, depth + 1)
    return folders


def case_workflows(db, folders):
    from datastores.sql.crud.workflow import get_folder_workflows_from_db

    return [wf for f in folders for wf in get_folder_workflows_from_db(db, f.id) if not wf.is_deleted]


def case_files(db, folders):
    from datastores.sql.crud.file import get_files_from_db

    return [fl for f in folders for fl in get_files_from_db(db, f.id) if not fl.is_deleted]


def _is_text(file):
    return (file.extension or "").lower().lstrip(".") in TEXT_EXTENSIONS or (file.data_type or "").endswith(
        ("report", "txt", "text", "markdown", "csv"))


def _read(file, limit=MAX_REPORT_BYTES):
    try:
        with open(file.path, "rb") as fh:
            return fh.read(limit)
    except (OSError, TypeError):
        return None


def build_timeline(db, folder, limit=5000):
    """Platform events plus every dated line in the workers' text reports, oldest first."""
    folders = case_folders(db, folder)
    events = []
    for f in case_files(db, folders):
        if f.task_output_id is None:
            events.append({"time": f.created_at.replace(tzinfo=f.created_at.tzinfo or timezone.utc).isoformat(),
                           "approximate": False, "severity": "INFO", "source": "TetraTrace",
                           "workflow": None, "file": f.display_name,
                           "text": f"Evidence added: {f.display_name} (SHA256 {f.hash_sha256 or 'pending'})"})
    for wf in case_workflows(db, folders):
        for task in wf.tasks or []:
            source = task.display_name or "task"
            for out in task.output_files or []:
                if not _is_text(out) or (out.filesize or 0) > MAX_REPORT_BYTES:
                    continue
                raw = _read(out)
                if raw is None:
                    continue
                reference = (out.created_at or datetime.now(timezone.utc))
                events += events_from_report(report_text(raw), source, wf.display_name, out.display_name, reference)
                if len(events) > limit * 2:
                    break
    events.sort(key=lambda e: e["time"])
    truncated = len(events) > limit
    return {"events": events[:limit], "total": len(events), "truncated": truncated}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def verify_files(files):
    """Re-hash files on disk against the hashes recorded at upload."""
    results = []
    for f in files:
        row = {"id": f.id, "name": f.display_name, "size": f.filesize, "expected_sha256": f.hash_sha256,
               "evidence": f.task_output_id is None}
        try:
            actual = sha256_file(f.path)
        except (OSError, TypeError):
            row.update(actual_sha256=None, status="missing")
        else:
            row["actual_sha256"] = actual
            if not f.hash_sha256:
                row["status"] = "no recorded hash"
            else:
                row["status"] = "verified" if actual == f.hash_sha256 else "MISMATCH"
        results.append(row)
    return results


def custody_record(db, folder, audit_entries):
    """Every file with its hashes and origin, plus the audit events that touched the case."""
    folders = case_folders(db, folder)
    files = case_files(db, folders)
    rows = []
    for f in sorted(files, key=lambda x: x.id):
        origin = "evidence upload" if f.task_output_id is None else (
            f"output of task {f.task_output.display_name}" if f.task_output else "worker output")
        rows.append({
            "id": f.id, "name": f.display_name, "size": f.filesize, "origin": origin,
            "added": f.created_at.isoformat() if f.created_at else None,
            "added_by": f.user.username if f.user else None,
            "md5": f.hash_md5, "sha1": f.hash_sha1, "sha256": f.hash_sha256,
        })
    return {
        "case": {"id": folder.id, "name": folder.display_name,
                 "created": folder.created_at.isoformat() if folder.created_at else None},
        "files": rows,
        "events": audit_entries,
        "generated": datetime.now(timezone.utc).isoformat(),
    }


def case_audit_entries(db, folders, files):
    """Audit log entries whose path names one of the case's folders or files."""
    from datastores.sql.models.audit import AuditLog

    folder_ids = {f.id for f in folders}
    file_ids = {f.id for f in files}
    pattern = re.compile(r"/api/v1/(folders|files|cases)/(\d+)")
    out = []
    query = db.query(AuditLog).order_by(AuditLog.id.asc())
    for entry in query.yield_per(500):
        m = pattern.search(entry.path or "")
        if not m:
            continue
        kind, ident = m.group(1), int(m.group(2))
        if (kind == "files" and ident in file_ids) or (kind in ("folders", "cases") and ident in folder_ids):
            out.append({"time": entry.created_at.isoformat() if entry.created_at else None,
                        "user": entry.username, "action": entry.action, "method": entry.method,
                        "path": entry.path, "status": entry.status_code, "ip": entry.ip_address,
                        "detail": entry.detail})
    return out


def _csv(rows, fields):
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return buf.getvalue()


def _safe(name):
    return re.sub(r"[^\w.-]+", "-", name or "item").strip("-")[:80] or "item"


def build_case_export(db, folder, user, tz_name="UTC"):
    """A ZIP with the custody record, timeline, evidence hashes, every report and a PDF per workflow.

    Evidence files themselves are not included (they can be huge); their hashes are.
    """
    folders = case_folders(db, folder)
    files = case_files(db, folders)
    workflows = case_workflows(db, folders)
    custody = custody_record(db, folder, case_audit_entries(db, folders, files))
    timeline = build_timeline(db, folder)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("README.txt", (
            f"TetraTrace case export: {folder.display_name}\n"
            f"Generated {custody['generated']} by {user.username}\n\n"
            "custody.json / custody.csv   every file with MD5, SHA1, SHA256, origin and who added it,\n"
            "                             plus the audit events that touched this case\n"
            "evidence-hashes.csv          the original evidence only\n"
            "timeline.csv                 dated events from every worker report, oldest first (UTC)\n"
            "workflows/<name>/            the PDF report and every text report of each workflow\n\n"
            "Evidence files are not included; verify them against evidence-hashes.csv.\n"
            "TetraTrace - made by b1tw1z:3\n"))
        z.writestr("custody.json", json.dumps(custody, indent=2))
        fields = ["id", "name", "size", "origin", "added", "added_by", "md5", "sha1", "sha256"]
        z.writestr("custody.csv", _csv(custody["files"], fields))
        z.writestr("evidence-hashes.csv",
                   _csv([r for r in custody["files"] if r["origin"] == "evidence upload"], fields))
        z.writestr("timeline.csv", _csv(timeline["events"],
                                        ["time", "approximate", "severity", "source", "workflow", "file", "text"]))
        used = set()
        for wf in workflows:
            base = _safe(wf.display_name)
            name, n = base, 2
            while name in used:
                name, n = f"{base}-{n}", n + 1
            used.add(name)
            try:
                z.writestr(f"workflows/{name}/report.pdf",
                           build_workflow_pdf(wf, wf.folder, user, tz_name, folder.display_name))
            except Exception as exc:  # pylint: disable=broad-except  # keep exporting the rest
                z.writestr(f"workflows/{name}/report-error.txt", f"PDF could not be built: {exc}")
            for task in wf.tasks or []:
                for out in task.output_files or []:
                    if _is_text(out) and (out.filesize or 0) <= MAX_REPORT_BYTES:
                        raw = _read(out)
                        if raw is not None:
                            z.writestr(f"workflows/{name}/{_safe(out.display_name)}", raw)
    return buf.getvalue()
