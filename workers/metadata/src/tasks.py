# TetraTrace — b1tw1z:3
"""TetraTrace metadata worker: ExifTool on every input file.

Reports who made a file and with what (authors, last editor, company, software),
when (every date tag, in order), where (GPS) and on what (camera / device make,
model, serial), document properties, and anomalies: a real type that does not
match the extension (an executable named .pdf), modified-before-created, future
dates and remote templates or hyperlink bases. Works on any file type ExifTool
knows (images, Office, PDF, media, executables, archives, ...).
"""

import json
import os
import re
import subprocess
from datetime import datetime, timezone

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-metadata.tasks.extract"
TIMEOUT_SECONDS = 900
MAX_TAG_LINES = 400

TASK_METADATA = {
    "display_name": "TetraTrace Metadata (ExifTool)",
    "description": (
        "File metadata with ExifTool: authors, software, dates, GPS, camera/device details, "
        "document properties, and anomalies such as a type that does not match the extension."
    ),
    "task_config": [],
}

log_root = Logger()
logger = log_root.get_logger(__name__, get_task_logger(__name__))


@signals.task_prerun.connect
def on_task_prerun(sender, task_id, task, args, kwargs, **_):
    log_root.bind(task_id=task_id, task_name=task.name, worker_name=TASK_METADATA["display_name"])


# Tag names (without the group prefix) shown in each section.
PEOPLE = ["Author", "Creator", "LastModifiedBy", "Company", "Manager", "Owner", "Artist", "Copyright",
          "Producer", "CreatorTool", "Software", "Application", "AppVersion", "HistorySoftwareAgent",
          "CompObjUserType", "Generator", "XMPToolkit", "OriginalFileName", "InternalName",
          "CompanyName", "ProductName", "FileDescription", "LegalCopyright"]
DOCUMENT = ["Title", "Subject", "Description", "Keywords", "Comments", "Category", "Pages", "PageCount",
            "Words", "Characters", "Revision", "RevisionNumber", "TotalEditTime", "Template",
            "HyperlinkBase", "Language", "PDFVersion", "Encryption", "Linearized", "ProductVersion",
            "FileVersion", "MachineType", "Subsystem", "LinkerVersion"]
DEVICE = ["Make", "Model", "SerialNumber", "LensModel", "BodySerialNumber", "OwnerName", "DeviceModel",
          "HostComputer", "CameraModelName"]
GPS = ["GPSLatitude", "GPSLongitude", "GPSAltitude", "GPSPosition", "GPSDateTime"]
DATE_TAG = re.compile(r"(Date|Time)", re.I)
SKIP_DATE_TAGS = {"FileAccessDate", "FileInodeChangeDate", "TotalEditTime", "ExposureTime",
                  "TimeZoneOffset", "OffsetTime", "OffsetTimeOriginal", "OffsetTimeDigitized",
                  "TimeStamp", "Duration", "MediaDuration"}
FILESYSTEM_TAGS = {"FileModifyDate", "FileAccessDate", "FileInodeChangeDate", "FilePermissions",
                   "Directory", "FileName", "SourceFile"}
# Extensions that are the same type.
SAME = [{"jpg", "jpeg", "jpe"}, {"tif", "tiff"}, {"htm", "html", "xhtml"}, {"mpg", "mpeg"},
        {"exe", "dll", "sys", "scr", "cpl", "ocx", "com"}, {"txt", "log", "csv", "md", "ini", "conf"},
        {"docx", "docm", "dotx", "dotm"}, {"xlsx", "xlsm", "xltx", "xltm"}, {"pptx", "pptm"},
        {"doc", "xls", "ppt", "msg", "dot", "fla"}, {"eml", "mbox"}, {"pcap", "pcapng", "cap"},
        {"evtx", "evt"}, {"img", "dd", "raw", "bin", "e01"}]
# Formats that are ZIP containers, and extensions that are fine for plain text content.
ZIP_CONTAINERS = {"docx", "docm", "dotx", "dotm", "xlsx", "xlsm", "xltx", "pptx", "pptm", "odt", "ods", "odp",
                  "jar", "apk", "xpi", "epub", "vsdx", "kmz", "ipa", "whl", "nupkg", "zip"}
BINARY_CLAIMS = {"exe", "dll", "sys", "com", "scr", "msi", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
                 "jpg", "jpeg", "png", "gif", "bmp", "tif", "tiff", "mp3", "mp4", "avi", "mov", "zip",
                 "rar", "7z", "gz", "iso", "img", "pcap", "pcapng", "evtx", "db", "sqlite"}
EXECUTABLE_TYPES = {"exe", "dll", "sys", "elf", "macho", "com", "msi", "scr", "jar", "class", "ps1",
                    "vbs", "js", "hta", "bat", "lnk"}
NUMERIC_DATE = re.compile(r"^(\d{4}):(\d{2}):(\d{2})[ T](\d{2}):(\d{2}):(\d{2})")


def run_exiftool(paths):
    """ExifTool JSON for every path, in the same order. Raises RuntimeError on failure."""
    cmd = ["exiftool", "-json", "-G1", "-a", "-c", "%.6f", "-api", "LargeFileSupport=1", "-charset",
           "filename=utf8", *paths]
    try:
        process = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"ExifTool timed out after {TIMEOUT_SECONDS} seconds") from e
    except OSError as e:
        raise RuntimeError(f"Could not run ExifTool: {e}") from e
    # Exit code 1 only means "no metadata for some files"; output is still valid JSON.
    if not process.stdout.strip():
        raise RuntimeError(process.stderr.strip() or f"ExifTool exited with {process.returncode}")
    return json.loads(process.stdout)


def flatten(record):
    """{'Group:Tag': value} -> list of (group, tag, value)."""
    items = []
    for key, value in record.items():
        group, _, tag = key.rpartition(":")
        items.append((group or "-", tag, value))
    return items


def pick(items, names):
    found = []
    seen = set()
    for name in names:
        for group, tag, value in items:
            if tag == name and str(value).strip() and (tag, str(value)) not in seen:
                seen.add((tag, str(value)))
                found.append((tag, group, value))
    return found


def parse_date(value):
    m = NUMERIC_DATE.match(str(value))
    if not m:
        return None
    try:
        return datetime(*(int(x) for x in m.groups()), tzinfo=timezone.utc)
    except ValueError:
        return None


def ext_of(name):
    name = (name or "").lower()
    return name.rsplit(".", 1)[-1] if "." in name else ""


def same_type(a, b):
    return a == b or any(a in group and b in group for group in SAME)


def anomalies(display_name, items, now=None):
    """[(severity, text)] for one file."""
    now = now or datetime.now(timezone.utc)
    found = []
    real = ""
    for group, tag, value in items:
        if tag == "FileTypeExtension" and value:
            real = str(value).lower()
    claimed = ext_of(display_name)
    benign_text = real == "txt" and claimed not in BINARY_CLAIMS  # .eml, .log, .ps1, ... are text
    zip_container = real == "zip" and claimed in ZIP_CONTAINERS
    if real and claimed and not same_type(claimed, real) and not benign_text and not zip_container:
        severe = real in EXECUTABLE_TYPES
        found.append(("HIGH" if severe else "MEDIUM",
                      f"Named .{claimed} but the content is {real.upper()}" + (" (executable)" if severe else "")))

    dates = {}
    for group, tag, value in items:
        if tag in FILESYSTEM_TAGS or tag in SKIP_DATE_TAGS:
            continue
        when = parse_date(value)
        if when:
            dates.setdefault(tag, when)
            if when > now:
                found.append(("MEDIUM", f"{tag} is in the future: {value}"))
    created = dates.get("CreateDate") or dates.get("DateTimeOriginal")
    modified = dates.get("ModifyDate")
    if created and modified and modified < created:
        found.append(("LOW", f"Modified ({modified:%Y-%m-%d %H:%M}) before created ({created:%Y-%m-%d %H:%M})"))

    for group, tag, value in items:
        text = str(value)
        if tag in ("Template", "AttachedTemplate", "HyperlinkBase") and re.match(r"(https?|file|\\\\)", text, re.I):
            found.append(("MEDIUM", f"{tag} points outside the file: {text[:200]}"))
        if tag in ("Warning", "Error") and text and "Unknown file type" not in text and "Install " not in text:
            found.append(("LOW", f"ExifTool {tag.lower()}: {text[:200]}"))
    creator = " ".join(str(v) for g, t, v in items if t in ("Creator", "CreatorTool", "Application"))
    producer = " ".join(str(v) for g, t, v in items if t == "Producer")
    if re.search(r"word|excel|powerpoint|office|acrobat|libreoffice", creator, re.I) and re.search(
        r"pypdf|reportlab|fpdf|tcpdf|mpdf|pdfkit|wkhtmltopdf|itext|pdfsharp|prince|python", producer, re.I
    ):
        found.append(("MEDIUM", f"Claims to come from {creator[:60]} but was written by {producer[:60]} (crafted or re-saved file)"))
    if pick(items, ["GPSLatitude", "GPSPosition"]):
        found.append(("LOW", "Contains GPS location"))
    # One line per distinct anomaly.
    unique = []
    for item in found:
        if item not in unique:
            unique.append(item)
    return unique


SEVERITY_PRIORITY = {"HIGH": Priority.HIGH, "MEDIUM": Priority.MEDIUM, "LOW": Priority.LOW}


def file_priority(found):
    return max((SEVERITY_PRIORITY[s] for s, _ in found), default=Priority.INFO)


def section(title, rows):
    lines = ["", title, "-" * 65]
    if not rows:
        return lines + ["  (none)"]
    return lines + [f"  {tag:<24} {value}" + (f"   [{group}]" if group else "") for tag, group, value in rows]


def format_file(display_name, record, found):
    items = flatten(record)
    lines = [
        "=" * 65,
        f"FILE: {display_name}",
        "=" * 65,
        "",
        "Identity",
        "-" * 65,
    ]
    for tag in ("FileType", "FileTypeExtension", "MIMEType", "FileSize", "ImageSize", "Megapixels"):
        for group, t, value in items:
            if t == tag:
                lines.append(f"  {tag:<24} {value}")
                break
    lines += section("People and software", pick(items, PEOPLE))
    date_rows = sorted(
        ((tag, group, value) for group, tag, value in items
         if DATE_TAG.search(tag) and tag not in SKIP_DATE_TAGS and tag not in ("FileAccessDate", "FileInodeChangeDate")),
        key=lambda r: str(r[2]),
    )
    lines += section("Dates (oldest first)", date_rows)
    gps = pick(items, GPS)
    lines += section("Location", gps)
    if gps:
        lat = next((v for t, g, v in gps if t == "GPSLatitude"), None)
        lon = next((v for t, g, v in gps if t == "GPSLongitude"), None)
        if lat is not None and lon is not None:
            lines.append(f"  Map: hxxps://www.openstreetmap[.]org/?mlat={lat}&mlon={lon}")
    lines += section("Device", pick(items, DEVICE))
    lines += section("Document", pick(items, DOCUMENT))
    lines += ["", "Anomalies", "-" * 65]
    lines += [f"  [{s}] {t}" for s, t in found] or ["  None found."]
    lines += ["", f"All tags ({len(items)})", "-" * 65]
    for group, tag, value in sorted(items)[:MAX_TAG_LINES]:
        if tag in ("SourceFile", "Directory"):
            continue
        lines.append(f"  [{group}] {tag}: {str(value)[:300]}")
    if len(items) > MAX_TAG_LINES:
        lines.append(f"  ... {len(items) - MAX_TAG_LINES} more tags in the JSON output")
    return lines


def format_report(results, version, status="SUCCESS", error=""):
    lines = [
        "=" * 65,
        "             TETRATRACE METADATA REPORT (EXIFTOOL)",
        "=" * 65,
        "",
        f"Engine           : ExifTool {version}",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status           : {status}",
        f"Files            : {len(results)}",
    ]
    if status != "SUCCESS":
        lines += ["", "ERROR", "-" * 65, error]
    for name, record, found in results:
        lines += [""] + format_file(name, record, found)
    lines += ["", "NOTE: Metadata is written by software and people and can be edited or forged;",
              "treat it as a lead to corroborate.", "", "=" * 65,
              "                 END OF METADATA REPORT", "=" * 65]
    return "\n".join(lines) + "\n"


def exiftool_version():
    try:
        return subprocess.run(["exiftool", "-ver"], capture_output=True, text=True, timeout=30).stdout.strip() or "?"
    except Exception:
        return "?"


def task_report(results, failed_error=None):
    report = Report("Metadata (ExifTool)")
    if failed_error:
        report.priority = Priority.INFO
        report.summary = f"FAILED: {failed_error[:200]}"
        return report.to_dict()
    report.priority = max((file_priority(found) for _, _, found in results), default=Priority.INFO)
    with_people = sum(1 for _, rec, _ in results if pick(flatten(rec), PEOPLE))
    with_gps = sum(1 for _, rec, _ in results if pick(flatten(rec), ["GPSLatitude", "GPSPosition"]))
    flagged = [(n, f) for n, _, f in results if any(s in ("HIGH", "MEDIUM") for s, _ in f)]
    report.summary = (f"SUCCESS: {len(results)} file(s), {with_people} with author/software info, "
                      f"{with_gps} with GPS, {len(flagged)} with anomalies")
    sec = report.add_section()
    for name, rec, found in results:
        items = flatten(rec)
        kind = next((v for g, t, v in items if t == "FileType"), "unknown type")
        people = ", ".join(str(v) for t, g, v in pick(items, ["Author", "LastModifiedBy", "Creator", "Software", "Producer"])[:3])
        sec.add_bullet(f"{name}: {kind}" + (f" ({people})" if people else ""))
        for severity, text in found:
            if severity in ("HIGH", "MEDIUM"):
                sec.add_bullet(f"{severity}: {text}", level=2)
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def extract(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Run ExifTool on every input file."""
    log_root.bind(workflow_id=workflow_id)
    input_files = get_input_files(pipe_result, input_files or [])
    paths = [f["path"] for f in input_files]
    names = {f["path"]: f.get("display_name") or os.path.basename(f["path"]) for f in input_files}
    version = exiftool_version()
    report_file = create_output_file(output_path, display_name="metadata-report", extension="txt",
                                     data_type="openrelik:file:text")
    output_files = []
    error = None
    results = []
    try:
        records = run_exiftool(paths) if paths else []
        by_path = {r.get("SourceFile"): r for r in records}
        for path in paths:
            record = by_path.get(path, {})
            results.append((names[path], record, anomalies(names[path], flatten(record))))
        text = format_report(results, version)
        json_file = create_output_file(output_path, display_name="metadata", extension="json",
                                       data_type="exiftool:json")
        with open(json_file.path, "w", encoding="utf-8") as fh:
            json.dump([{"file": n, "metadata": r} for n, r, _ in results], fh, indent=1, default=str)
        output_files.append(json_file.to_dict())
    except Exception as e:
        logger.exception("Metadata extraction failed")
        error = str(e)
        text = format_report([], version, "FAILED", error)
    with open(report_file.path, "w", encoding="utf-8") as fh:
        fh.write(text)
    output_files.insert(0, report_file.to_dict())
    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="exiftool -json -G1 -a",
        meta={},
        task_report=task_report(results, error),
    )
