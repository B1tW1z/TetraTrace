# TetraTrace — b1tw1z:3
"""TetraTrace email analysis: .eml and .msg phishing triage.

Reports sender authentication (SPF, DKIM, DMARC from Authentication-Results),
header mismatches (From vs Reply-To vs Return-Path), the relay path, links (with
text/target mismatches) and attachments. Attachments are written as output files
so the malware, ClamAV and document workers can run on them next.
"""

import email
import hashlib
import html
import ipaddress
import re
from datetime import datetime
from email import policy
from email.utils import getaddresses, parseaddr
from urllib.parse import urlparse

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-email.tasks.analyze"

TASK_METADATA = {
    "display_name": "TetraTrace Email Analysis",
    "description": (
        "Email files (.eml, .msg): SPF/DKIM/DMARC, spoofing, relay path, links and "
        "attachments; attachments are extracted for the next workers."
    ),
    "task_config": [
        {
            "name": "no_attachments",
            "label": "Do not extract attachments",
            "description": "By default attachments become output files for chained workers.",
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


RISKY_EXTENSIONS = {"exe", "scr", "pif", "com", "bat", "cmd", "js", "jse", "vbs", "vbe", "wsf", "hta",
                    "ps1", "lnk", "iso", "img", "msi", "jar", "dll", "cpl", "one", "xll", "docm",
                    "xlsm", "pptm", "dotm", "xlam", "html", "htm", "svg", "chm", "reg"}
ARCHIVES = {"zip", "rar", "7z", "gz", "tar", "cab", "ace"}
SHORTENERS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "is.gd", "ow.ly", "rebrand.ly", "cutt.ly", "shorturl.at"}
URGENCY = re.compile(r"\b(urgent|immediately|within 24 hours|account (will be )?(suspended|locked|closed)|"
                     r"verify your (account|identity|password)|invoice|payment (is )?overdue|wire transfer|"
                     r"gift card|unusual sign-in|password (expires|expired))\b", re.I)
HREF = re.compile(r"<a\b[^>]*href\s*=\s*[\"']([^\"']+)[\"'][^>]*>(.*?)</a>", re.I | re.S)
URL = re.compile(r"https?://[^\s<>\"')\]]+", re.I)
TAG = re.compile(r"<[^>]+>")


def detect(path):
    with open(path, "rb") as fh:
        head = fh.read(4096)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1") and path.lower().endswith(".msg"):
        return "msg"
    text = head.decode("latin-1")
    headers = sum(bool(re.search(rf"^{h}:", text, re.I | re.M)) for h in
                  ("From", "To", "Subject", "Date", "Received", "Message-ID", "MIME-Version"))
    return "eml" if headers >= 3 else None


def load_message(path, kind):
    if kind == "eml":
        with open(path, "rb") as fh:
            return email.message_from_binary_file(fh, policy=policy.default)
    import extract_msg  # .msg (Outlook)

    msg = extract_msg.Message(path)
    try:
        raw = msg.asEmailMessage() if hasattr(msg, "asEmailMessage") else None
    except Exception:
        raw = None
    if raw is not None:
        return raw
    # Fallback: rebuild a minimal message from the MSG properties.
    built = email.message.EmailMessage()
    for name, value in (("From", msg.sender), ("To", msg.to), ("Subject", msg.subject), ("Date", str(msg.date))):
        if value:
            built[name] = value
    built.set_content(msg.body or "")
    for att in msg.attachments:
        data = getattr(att, "data", b"") or b""
        if isinstance(data, bytes):
            built.add_attachment(data, maintype="application", subtype="octet-stream",
                                 filename=getattr(att, "longFilename", None) or "attachment")
    return built


def domain_of(address):
    return address.rsplit("@", 1)[-1].lower().strip(">") if "@" in address else ""


def auth_results(msg):
    text = " ".join(str(v) for v in msg.get_all("Authentication-Results", []) + msg.get_all("ARC-Authentication-Results", []))
    results = {}
    for mech in ("spf", "dkim", "dmarc"):
        m = re.search(rf"\b{mech}=(\w+)", text, re.I)
        results[mech] = m.group(1).lower() if m else "none"
    received_spf = msg.get("Received-SPF")
    if results["spf"] == "none" and received_spf:
        results["spf"] = str(received_spf).split()[0].lower()
    return results


def relay_path(msg):
    hops = []
    for value in reversed(msg.get_all("Received", [])):  # oldest first
        value = " ".join(str(value).split())
        ips = re.findall(r"\[(\d{1,3}(?:\.\d{1,3}){3})\]", value)
        frm = re.search(r"from\s+(\S+)", value, re.I)
        hops.append((frm.group(1) if frm else "?", ips[0] if ips else "", value[-40:]))
    return hops


def body_parts(msg):
    text, htmlbody = [], []
    for part in msg.walk():
        if part.is_multipart() or part.get_content_disposition() == "attachment":
            continue
        ctype = part.get_content_type()
        try:
            content = part.get_content()
        except Exception:
            payload = part.get_payload(decode=True) or b""
            content = payload.decode("utf-8", errors="replace")
        if not isinstance(content, str):
            continue
        (htmlbody if ctype == "text/html" else text if ctype == "text/plain" else []).append(content)
    return "\n".join(text), "\n".join(htmlbody)


def link_findings(plain, htmlbody):
    links, findings = [], []
    for href, label in HREF.findall(htmlbody):
        label_text = html.unescape(TAG.sub("", label)).strip()
        links.append((href, label_text))
    seen = {h for h, _ in links}
    for url in URL.findall(plain + " " + TAG.sub(" ", htmlbody)):
        if url not in seen:
            links.append((url, ""))
            seen.add(url)
    for href, label in links:
        host = (urlparse(href).hostname or "").lower()
        if not host:
            continue
        shown = URL.search(label) or re.search(r"\b[\w-]+(\.[\w-]+)+\b", label)
        if shown:
            shown_host = (urlparse(shown.group(0) if shown.group(0).startswith("http") else "http://" + shown.group(0)).hostname or "").lower()
            if shown_host and shown_host != host and not host.endswith("." + shown_host):
                findings.append(("HIGH", "Link text shows a different site than it opens", f"shows {shown_host}, opens {host}"))
        try:
            ipaddress.ip_address(host)
            findings.append(("MEDIUM", "Link to a bare IP address", href))
        except ValueError:
            pass
        if host in SHORTENERS:
            findings.append(("LOW", "Link through a URL shortener", href))
        if host.startswith("xn--") or ".xn--" in host:
            findings.append(("MEDIUM", "Punycode (look-alike) domain in link", host))
    return links, findings


def analyse(msg):
    """Return (summary dict, findings, links, attachments) for one message."""
    findings = []
    from_name, from_addr = parseaddr(str(msg.get("From", "")))
    reply_to = parseaddr(str(msg.get("Reply-To", "")))[1]
    return_path = parseaddr(str(msg.get("Return-Path", "")))[1]
    from_domain = domain_of(from_addr)
    auth = auth_results(msg)

    for mech in ("spf", "dkim", "dmarc"):
        if auth[mech] in ("fail", "softfail", "permerror"):
            findings.append(("HIGH" if mech == "dmarc" else "MEDIUM", f"{mech.upper()} {auth[mech]}", f"sender domain {from_domain}"))
    if reply_to and domain_of(reply_to) != from_domain:
        findings.append(("MEDIUM", "Reply-To goes to a different domain", f"From {from_addr}, Reply-To {reply_to}"))
    if return_path and from_domain and domain_of(return_path) not in (from_domain, "") and not domain_of(return_path).endswith("." + from_domain):
        findings.append(("LOW", "Return-Path domain differs from From", f"{return_path}"))
    name_domain = re.search(r"[\w-]+\.(com|net|org|io|co|gov|edu)\b", from_name or "", re.I)
    if name_domain and name_domain.group(0).lower() not in from_domain:
        findings.append(("HIGH", "Display name claims another domain", f'"{from_name}" <{from_addr}>'))

    plain, htmlbody = body_parts(msg)
    if URGENCY.search(plain + " " + TAG.sub(" ", htmlbody) + " " + str(msg.get("Subject", ""))):
        findings.append(("LOW", "Urgent or payment wording", URGENCY.search(plain + " " + TAG.sub(" ", htmlbody) + " " + str(msg.get("Subject", ""))).group(0)))
    links, link_issues = link_findings(plain, htmlbody)
    findings += link_issues

    attachments = []
    for part in msg.iter_attachments():
        name = part.get_filename() or "attachment.bin"
        data = part.get_payload(decode=True) or b""
        ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
        parts = name.lower().split(".")
        attachments.append({
            "name": name, "size": len(data), "type": part.get_content_type(),
            "sha256": hashlib.sha256(data).hexdigest(), "data": data,
        })
        if len(parts) >= 3 and parts[-2] in ("pdf", "doc", "docx", "xls", "jpg", "png", "txt") and ext in RISKY_EXTENSIONS:
            findings.append(("HIGH", "Attachment with a double extension", name))
        elif ext in RISKY_EXTENSIONS:
            findings.append(("HIGH" if ext not in ("html", "htm", "svg") else "MEDIUM", "Risky attachment type", name))
        elif ext in ARCHIVES:
            findings.append(("LOW", "Archive attachment (check its contents)", name))

    summary = {
        "From": f"{from_name} <{from_addr}>" if from_name else from_addr,
        "Reply-To": reply_to or "-",
        "Return-Path": return_path or "-",
        "To": ", ".join(a for _, a in getaddresses([str(v) for v in msg.get_all("To", [])])) or "-",
        "Subject": str(msg.get("Subject", "")),
        "Date": str(msg.get("Date", "")),
        "Message-ID": str(msg.get("Message-ID", "")),
        "SPF / DKIM / DMARC": f"{auth['spf']} / {auth['dkim']} / {auth['dmarc']}",
    }
    return summary, findings, links, attachments, relay_path(msg)


ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2}


def message_priority(findings):
    highs = sum(1 for s, _, _ in findings if s == "HIGH")
    mediums = sum(1 for s, _, _ in findings if s == "MEDIUM")
    if highs >= 2 or (highs and mediums):
        return Priority.CRITICAL
    if highs or mediums >= 2:
        return Priority.HIGH
    if mediums:
        return Priority.MEDIUM
    return Priority.LOW if findings else Priority.INFO


VERDICT = {Priority.CRITICAL: "LIKELY PHISHING", Priority.HIGH: "SUSPICIOUS",
           Priority.MEDIUM: "SOME RED FLAGS", Priority.LOW: "MINOR RED FLAGS", Priority.INFO: "NO RED FLAGS FOUND"}


def format_report(filename, summary, findings, links, attachments, hops, priority):
    lines = ["=" * 65, "              TETRATRACE EMAIL ANALYSIS REPORT", "=" * 65, "",
             "1. MESSAGE", "-" * 65, f"Input File       : {filename}", "Status           : SUCCESS",
             f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
             f"Assessment       : {VERDICT[priority]}"]
    lines += [f"{k:<17}: {v}" for k, v in summary.items()]
    lines += ["", "2. FINDINGS", "-" * 65]
    lines += [f"[{s}] {t}: {e}" for s, t, e in sorted(findings, key=lambda f: ORDER[f[0]])] or ["No red flags found by the current checks."]
    lines += ["", f"3. RELAY PATH ({len(hops)} hop(s), oldest first)", "-" * 65]
    lines += [f"  {i}. {frm}  {ip}" for i, (frm, ip, _) in enumerate(hops, 1)] or ["  No Received headers."]
    lines += ["", f"4. LINKS ({len(links)})", "-" * 65]
    lines += [f"  {href.replace('http', 'hxxp', 1)}" + (f'   text: "{label[:60]}"' if label else "") for href, label in links[:100]] or ["  None."]
    lines += ["", f"5. ATTACHMENTS ({len(attachments)})", "-" * 65]
    lines += [f"  {a['name']}  {a['size']} bytes  {a['type']}\n      sha256 {a['sha256']}" for a in attachments] or ["  None."]
    lines += ["", "=" * 65, "             END OF EMAIL ANALYSIS REPORT", "=" * 65]
    return "\n".join(lines) + "\n"


def safe_name(name):
    return re.sub(r"[^\w.\- ]", "_", name)[:120] or "attachment"


def task_report(results):
    report = Report("Email analysis")
    analysed = [(n, p, s) for n, p, s, e in results if p is not None]
    failed = [n for n, p, s, e in results if e]
    skipped = [n for n, p, s, e in results if p is None and not e]
    report.priority = max((p for _, p, _ in analysed), default=Priority.INFO)
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} message(s) could not be read"
    elif not analysed:
        report.summary = f"SUCCESS: no email files among {len(results)} file(s)"
    else:
        phishy = sum(1 for _, p, _ in analysed if p >= Priority.HIGH)
        report.summary = f"SUCCESS: {len(analysed)} message(s), {phishy} suspicious"
    section = report.add_section()
    for name, p, subject in analysed:
        section.add_bullet(f"{name}: {VERDICT[p]} ({subject[:80]})")
    if skipped:
        section.add_bullet(f"Skipped (not email): {', '.join(skipped[:20])}")
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def analyze(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Analyse every email file among the inputs."""
    log_root.bind(workflow_id=workflow_id)
    extract = str((task_config or {}).get("no_attachments", "")).lower() not in ("true", "1", "yes", "on")
    input_files = get_input_files(pipe_result, input_files or [])
    # Reports are task files (kept and shown, not passed on); only the extracted
    # attachments are output files, so chained workers scan the attachments alone.
    output_files, task_files, results = [], [], []
    for input_file in input_files:
        filename = input_file.get("display_name") or "message"
        try:
            kind = detect(input_file["path"])
            if not kind:
                results.append((filename, None, "", None))
                continue
            msg = load_message(input_file["path"], kind)
            summary, findings, links, attachments, hops = analyse(msg)
            priority = message_priority(findings)
            text = format_report(filename, summary, findings, links, attachments, hops, priority)
            results.append((filename, priority, summary["Subject"], None))
        except Exception as e:
            logger.exception(f"Email analysis failed for {filename}")
            text = f"TETRATRACE EMAIL ANALYSIS REPORT\n\nInput File : {filename}\nStatus     : FAILED\nError      : {e}\n"
            attachments = []
            results.append((filename, None, "", str(e)))
        report_file = create_output_file(output_path, display_name=f"{filename}-email-analysis",
                                         extension="txt", data_type="openrelik:file:text")
        with open(report_file.path, "w", encoding="utf-8") as fh:
            fh.write(text)
        task_files.append(report_file.to_dict())
        if extract:
            for attachment in attachments:
                out = create_output_file(output_path, display_name=safe_name(attachment["name"]))
                with open(out.path, "wb") as fh:
                    fh.write(attachment["data"])
                output_files.append(out.to_dict())
    return create_task_result(
        output_files=output_files,
        task_files=task_files,
        workflow_id=workflow_id,
        command="email analysis",
        meta={},
        task_report=task_report(results),
    )
