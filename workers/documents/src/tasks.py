# TetraTrace — b1tw1z:3
"""TetraTrace document analysis: Office macros and PDF actions.

Office files (OLE .doc/.xls/.ppt, OpenXML .docm/.xlsm/..., RTF) are checked with
oletools: VBA macros, auto-exec triggers, suspicious calls, IOCs in macro code,
DDE fields and embedded objects. PDFs are scanned for the names that make them
active: JavaScript, OpenAction/AA, Launch, embedded files, forms and URIs.
Anything else is listed as skipped.
"""

import hashlib
import re
import zipfile
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-documents.tasks.analyze"

TASK_METADATA = {
    "display_name": "TetraTrace Document Analysis",
    "description": (
        "Office documents (VBA macros, auto-exec, suspicious calls, DDE, embedded objects) "
        "and PDFs (JavaScript, OpenAction, Launch, embedded files)."
    ),
    "task_config": [],
}

log_root = Logger()
logger = log_root.get_logger(__name__, get_task_logger(__name__))


@signals.task_prerun.connect
def on_task_prerun(sender, task_id, task, args, kwargs, **_):
    log_root.bind(task_id=task_id, task_name=task.name, worker_name=TASK_METADATA["display_name"])


OLE_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
OFFICE_ZIP_MARKERS = ("word/", "xl/", "ppt/", "[Content_Types].xml")


def detect(path):
    with open(path, "rb") as fh:
        head = fh.read(1024)
    if head.startswith(b"%PDF") or b"%PDF-" in head:
        return "pdf"
    if head.startswith(OLE_MAGIC):
        return "ole"
    if head.startswith(b"{\\rt"):
        return "rtf"
    if head.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(path) as zf:
                names = zf.namelist()
            if any(n.startswith(OFFICE_ZIP_MARKERS) for n in names):
                return "ooxml"
        except zipfile.BadZipFile:
            return None
    return None


# --- Office ----------------------------------------------------------------------------
DDE = re.compile(rb"DDEAUTO|\bDDE\b\s|QUOTE\s+\d+", re.I)
# Macros that run without any user action. Event handlers like Button1_Click need a
# click and are rated lower.
TRUE_AUTOEXEC = re.compile(r"auto_?open|auto_?close|autoexec|document_(open|close|new)|workbook_(open|activate|close)|"
                           r"auto_?exec|presentation_?open", re.I)


def analyse_office(path):
    from oletools.olevba import VBA_Parser

    findings, macros = [], []
    parser = VBA_Parser(path)
    try:
        if parser.detect_vba_macros():
            for (_, stream, vba_name, code) in parser.extract_macros():
                code = code if isinstance(code, str) else code.decode("latin-1", "replace")
                macros.append((vba_name or stream, len(code.splitlines()), code))
            results = parser.analyze_macros() or []
            for kw_type, keyword, description in results:
                severity = {"AutoExec": "HIGH" if TRUE_AUTOEXEC.search(keyword) else "MEDIUM", "Suspicious": "MEDIUM", "IOC": "MEDIUM",
                            "Hex String": "LOW", "Base64 String": "LOW", "Dridex String": "MEDIUM",
                            "VBA string": "LOW"}.get(kw_type, "LOW")
                findings.append((severity, f"{kw_type}: {keyword}", description))
            findings.insert(0, ("MEDIUM", "Document contains VBA macros", f"{len(macros)} module(s)"))
        detect_xlm = getattr(parser, "detect_xlm_macros", None)
        if detect_xlm and detect_xlm():
            findings.append(("HIGH", "Excel 4.0 (XLM) macros", "macro sheet formulas run like VBA"))
    finally:
        parser.close()

    with open(path, "rb") as fh:
        data = fh.read(50 * 1024 * 1024)
    kind = detect(path)
    if kind == "ooxml":
        try:
            with zipfile.ZipFile(path) as zf:
                for name in zf.namelist():
                    if name.startswith("xl/macrosheets/"):
                        findings.append(("HIGH", "Excel 4.0 (XLM) macro sheet", name))
                    if name.endswith(".xml") and DDE.search(zf.read(name)):
                        findings.append(("HIGH", "DDE field (runs a command when fields update)", name))
                    if "embeddings/" in name or name.endswith(".bin") and "vbaProject" not in name:
                        findings.append(("LOW", "Embedded object", name))
                    if name.endswith(".rels"):
                        rels = zf.read(name).decode("utf-8", "replace")
                        for target in re.findall(r'Target="(https?://[^"]+)"[^>]*TargetMode="External"', rels):
                            sev = "HIGH" if "attachedTemplate" in rels or target.lower().endswith((".dotm", ".dot")) else "LOW"
                            findings.append((sev, "External relationship (remote template or link)", target))
        except zipfile.BadZipFile:
            pass
    elif DDE.search(data):
        findings.append(("HIGH", "DDE field (runs a command when fields update)", "in document body"))
    # One line per distinct finding (the same DDE field can sit in several XML parts).
    seen, unique = set(), []
    for finding in findings:
        key = finding[:2]
        if key not in seen:
            seen.add(key)
            unique.append(finding)
    findings = unique
    if kind == "rtf":
        objects = len(re.findall(rb"\\objdata|\\object\b", data))
        if objects:
            findings.append(("MEDIUM", "RTF with embedded objects", f"{objects} object(s)"))
        if re.search(rb"equation\.3|0002ce02-0000-0000-c000-000000000046", data, re.I):
            findings.append(("HIGH", "Equation Editor object (CVE-2017-11882 exploit carrier)", "RTF object class"))
    return findings, macros


# --- PDF --------------------------------------------------------------------------------
PDF_NAMES = {
    "/JavaScript": ("HIGH", "JavaScript"),
    "/JS": ("HIGH", "JavaScript"),
    "/OpenAction": ("MEDIUM", "Action when the document opens"),
    "/AA": ("MEDIUM", "Automatic actions (on page or field events)"),
    "/Launch": ("HIGH", "Launches a program or file"),
    "/EmbeddedFile": ("MEDIUM", "Embedded file"),
    "/RichMedia": ("MEDIUM", "Embedded Flash or media"),
    "/XFA": ("LOW", "XFA form"),
    "/AcroForm": ("LOW", "Interactive form"),
    "/URI": ("LOW", "Links (URI actions)"),
    "/SubmitForm": ("MEDIUM", "Submits form data to a server"),
    "/ObjStm": ("LOW", "Object streams (can hide objects)"),
    "/Encrypt": ("LOW", "Encrypted"),
}
PDF_NAME = re.compile(rb"/(?:[A-Za-z]|#[0-9a-fA-F]{2})+")


def _decode_name(raw):
    """PDF names may hide letters as #xx (/J#61vaScript)."""
    return re.sub(rb"#([0-9a-fA-F]{2})", lambda m: bytes([int(m.group(1), 16)]), raw).decode("latin-1")


def analyse_pdf(path):
    with open(path, "rb") as fh:
        data = fh.read(200 * 1024 * 1024)
    counts = {}
    obfuscated = 0
    for raw in PDF_NAME.findall(data):
        name = _decode_name(raw)
        if b"#" in raw and name in PDF_NAMES:
            obfuscated += 1
        if name in PDF_NAMES:
            counts[name] = counts.get(name, 0) + 1
    findings = []
    for name, count in counts.items():
        severity, title = PDF_NAMES[name]
        findings.append((severity, f"{name} {title}", f"{count} occurrence(s)"))
    if obfuscated:
        findings.append(("HIGH", "Obfuscated PDF names (#xx escapes)", f"{obfuscated} name(s)"))
    if ("/JavaScript" in counts or "/JS" in counts) and ("/OpenAction" in counts or "/AA" in counts):
        findings.append(("HIGH", "JavaScript that runs automatically", "/JS together with /OpenAction or /AA"))
    uris = sorted({u.decode("latin-1") for u in re.findall(rb"/URI\s*\(([^)]{4,300})\)", data)})
    version = re.match(rb"%PDF-(\d\.\d)", data[data.find(b"%PDF"):][:8])
    stats = {
        "PDF version": version.group(1).decode() if version else "?",
        "Objects": len(re.findall(rb"\d+\s+\d+\s+obj\b", data)),
        "Pages": len(re.findall(rb"/Type\s*/Page\b", data)),
        "Streams": data.count(b"stream\r") + data.count(b"stream\n"),
        "Incremental updates": max(0, data.count(b"%%EOF") - 1),
    }
    return findings, uris, stats


# --- Report -------------------------------------------------------------------------------
ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}
PRIORITY = {"HIGH": Priority.HIGH, "MEDIUM": Priority.MEDIUM, "LOW": Priority.LOW}


def doc_priority(findings):
    highs = sum(1 for s, _, _ in findings if s == "HIGH")
    if highs >= 2:
        return Priority.CRITICAL
    return max((PRIORITY[s] for s, _, _ in findings), default=Priority.INFO)


VERDICT = {Priority.CRITICAL: "MALICIOUS-LOOKING (several active-content red flags)",
           Priority.HIGH: "SUSPICIOUS (active content)", Priority.MEDIUM: "ACTIVE CONTENT PRESENT",
           Priority.LOW: "MINOR NOTES", Priority.INFO: "NO ACTIVE CONTENT FOUND"}


def format_report(filename, kind, sha256, findings, macros, extra, priority):
    lines = ["=" * 65, "             TETRATRACE DOCUMENT ANALYSIS REPORT", "=" * 65, "",
             "1. DOCUMENT", "-" * 65, f"Input File       : {filename}",
             f"Format           : {kind.upper()}", f"SHA-256          : {sha256}",
             f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
             "Status           : SUCCESS", f"Assessment       : {VERDICT[priority]}"]
    for key, value in extra.get("stats", {}).items():
        lines.append(f"{key:<17}: {value}")
    lines += ["", "2. FINDINGS", "-" * 65]
    lines += [f"[{s}] {t}" + (f": {e}" if e else "") for s, t, e in sorted(findings, key=lambda f: ORDER[f[0]])] \
        or ["No macros, scripts or active content found."]
    if extra.get("uris"):
        lines += ["", "3. LINKS", "-" * 65] + [f"  {u.replace('http', 'hxxp', 1)}" for u in extra["uris"][:100]]
    if macros:
        lines += ["", "4. MACRO CODE (first 60 lines per module)", "-" * 65]
        for name, count, code in macros:
            lines += [f"--- {name} ({count} lines) ---"] + code.splitlines()[:60]
    lines += ["", "=" * 65, "            END OF DOCUMENT ANALYSIS REPORT", "=" * 65]
    return "\n".join(lines) + "\n"


def task_report(results):
    report = Report("Document analysis")
    analysed = [(n, p) for n, p, e in results if p is not None]
    failed = [n for n, p, e in results if e]
    skipped = [n for n, p, e in results if p is None and not e]
    report.priority = max((p for _, p in analysed), default=Priority.INFO)
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} document(s) could not be read"
    elif not analysed:
        report.summary = f"SUCCESS: no Office or PDF documents among {len(results)} file(s)"
    else:
        flagged = sum(1 for _, p in analysed if p >= Priority.HIGH)
        report.summary = f"SUCCESS: {len(analysed)} document(s), {flagged} with suspicious active content"
    section = report.add_section()
    for name, p in analysed:
        section.add_bullet(f"{name}: {VERDICT[p]}")
    if skipped:
        section.add_bullet(f"Skipped (not a document): {', '.join(skipped[:20])}")
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def analyze(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Analyse every Office document and PDF among the inputs."""
    log_root.bind(workflow_id=workflow_id)
    input_files = get_input_files(pipe_result, input_files or [])
    output_files, results = [], []
    for input_file in input_files:
        filename = input_file.get("display_name") or "document"
        path = input_file["path"]
        kind = detect(path)
        if not kind:
            results.append((filename, None, None))
            continue
        try:
            with open(path, "rb") as fh:
                sha256 = hashlib.file_digest(fh, "sha256").hexdigest()
            if kind == "pdf":
                findings, uris, stats = analyse_pdf(path)
                macros, extra = [], {"uris": uris, "stats": stats}
            else:
                findings, macros = analyse_office(path)
                extra = {}
            priority = doc_priority(findings)
            text = format_report(filename, kind, sha256, findings, macros, extra, priority)
            results.append((filename, priority, None))
        except Exception as e:
            logger.exception(f"Document analysis failed for {filename}")
            text = f"TETRATRACE DOCUMENT ANALYSIS REPORT\n\nInput File : {filename}\nStatus     : FAILED\nError      : {e}\n"
            results.append((filename, None, str(e)))
        out = create_output_file(output_path, display_name=f"{filename}-document-analysis",
                                 extension="txt", data_type="openrelik:file:text")
        with open(out.path, "w", encoding="utf-8") as fh:
            fh.write(text)
        output_files.append(out.to_dict())
    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="document analysis",
        meta={},
        task_report=task_report(results),
    )
