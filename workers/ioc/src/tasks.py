# TetraTrace — b1tw1z:3
"""TetraTrace IOC extractor: indicators of compromise from any file.

Finds IP addresses, domains, URLs, email addresses, file hashes, Bitcoin
addresses, Windows paths and registry keys in raw bytes (evidence or other
workers' reports). Defanged text ("example[.]com", "hxxp://") is refanged before
matching, and every indicator is written defanged so reports are safe to click.
"""

import csv
import hashlib
import ipaddress
import json
import re
import urllib.request
from collections import Counter
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-ioc.tasks.extract"
CHUNK_SIZE = 8 * 1024 * 1024
CHUNK_OVERLAP = 512  # so indicators split across chunk borders are still found
DEFAULT_MAX_MB = 2048
HASHLOOKUP_URL = "https://hashlookup.circl.lu/lookup/sha256/{}"
HASHLOOKUP_LIMIT = 50

TASK_METADATA = {
    "display_name": "TetraTrace IOC Extractor",
    "description": (
        "Extract IPs, domains, URLs, emails, hashes, Bitcoin addresses, Windows paths "
        "and registry keys from any file, defanged, with a CSV for other tools."
    ),
    "task_config": [
        {
            "name": "include_private",
            "label": "Include private IP addresses",
            "description": "Also list RFC 1918, loopback and link-local addresses.",
            "type": "checkbox",
            "required": False,
        },
        {
            "name": "hashlookup",
            "label": "Check hashes against CIRCL hashlookup",
            "description": (
                "Look up the input file and up to 50 extracted SHA-256 hashes in the public "
                "CIRCL hashlookup service (known-good software, NSRL). Sends hashes to the "
                "internet; off by default."
            ),
            "type": "checkbox",
            "required": False,
        },
        {
            "name": "max_mb",
            "label": "Maximum MB to scan per file",
            "description": f"Default {DEFAULT_MAX_MB}. Large images are scanned up to this size.",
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


# File extensions that look like domains ("report.txt") and are not.
NOT_TLDS = {
    "exe", "dll", "sys", "txt", "log", "ini", "cfg", "conf", "dat", "tmp", "bak", "bin",
    "py", "js", "json", "xml", "html", "htm", "php", "asp", "aspx", "jsp", "css", "csv",
    "doc", "docx", "xls", "xlsx", "ppt", "pptx", "pdf", "rtf", "zip", "rar", "gz", "tar",
    "jpg", "jpeg", "png", "gif", "bmp", "ico", "svg", "mp3", "mp4", "avi", "mov", "wav",
    "lnk", "pf", "evtx", "evt", "reg", "ps1", "bat", "cmd", "vbs", "msi", "jar", "class",
    "so", "o", "h", "c", "cpp", "go", "rs", "rb", "pl", "sh", "md", "yml", "yaml", "toml",
    "db", "sqlite", "pcap", "pcapng", "img", "raw", "vmem", "mem", "e01", "dd", "iso",
    "local", "localdomain", "lan", "internal", "arpa",
}

KNOWN_TLDS = {
    "com", "net", "org", "edu", "gov", "mil", "int", "info", "biz", "name", "pro", "aero", "coop",
    "museum", "mobi", "asia", "tel", "travel", "jobs", "cat", "xxx", "post", "arpa", "app", "dev",
    "page", "xyz", "top", "site", "online", "club", "shop", "store", "tech", "cloud", "live", "news",
    "blog", "web", "art", "fun", "icu", "vip", "work", "life", "world", "today", "space", "website",
    "link", "click", "help", "email", "host", "press", "zip", "mov", "bond", "cyou", "cfd", "sbs",
    "rest", "monster", "buzz", "guru", "ltd", "group", "agency", "media", "design", "digital",
    "network", "systems", "company", "support", "services", "solutions", "download", "finance",
    "capital", "exchange", "storage", "hosting", "software", "technology", "security", "domains",
    "pictures", "science", "invalid", "example", "test", "onion", "bank", "money", "pay", "loan",
    "win", "bid", "trade", "date", "party", "review", "stream", "racing", "men", "loan", "gdn", "lol",
}
# Generic TLDs longer than six letters that show up in real cases.
LONG_TLDS = {"invalid", "network", "website", "digital", "systems", "company", "support",
             "services", "solutions", "download", "finance", "capital", "exchange", "storage",
             "hosting", "software", "technology", "security", "domains", "pictures", "science"}

# DNS names on the wire (PCAPs, memory): length-prefixed labels ending in a zero byte,
# e.g. b"\x07example\x03com\x00".
# Length bytes are limited to 1-44 so they can never be a digit or "-" (0x2d+): that
# keeps the pattern unambiguous and linear on binary data. Longer labels are rare.
DNS_WIRE_NAME = re.compile(rb"(?:[\x01-\x2c][A-Za-z0-9-]{1,63}+){2,10}+\x00")


def _parse_labels(raw):
    """Labels if `raw` is exactly a sequence of length-prefixed labels, else None."""
    labels, i = [], 0
    while i < len(raw):
        length = raw[i]
        label = raw[i + 1:i + 1 + length]
        if not 1 <= length <= 63 or len(label) != length or not label.replace(b"-", b"").isalnum():
            return None
        labels.append(label.decode("ascii"))
        i += 1 + length
    return labels if len(labels) >= 2 else None


def dns_wire_names(data):
    for match in DNS_WIRE_NAME.finditer(data):
        raw = match.group(0)[:-1]
        # The match can start early (on bytes before the name), so try each start.
        for start in range(len(raw) - 3):
            labels = _parse_labels(raw[start:])
            if labels:
                yield ".".join(labels)
                break


PATTERNS = {
    "url": re.compile(r"\b(?:https?|ftp)://[A-Za-z0-9\-._~:/?#@!$&*+,;=%]{4,2000}", re.I),
    "email": re.compile(r"\b[A-Za-z0-9._%+-]{1,64}@(?:[A-Za-z0-9-]{1,63}\.)+[A-Za-z]{2,24}\b"),
    "ipv4": re.compile(r"(?<![\d.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\d.])"),
    "ipv6": re.compile(r"(?<![:\w])(?:[0-9a-f]{0,4}:){2,7}[0-9a-f]{0,4}(?![:\w])", re.I),  # validated with ipaddress
    "domain": re.compile(r"\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z][a-z0-9-]{1,23}\b", re.I),
    "sha256": re.compile(r"(?<![0-9a-f])[0-9a-f]{64}(?![0-9a-f])", re.I),
    "sha1": re.compile(r"(?<![0-9a-f])[0-9a-f]{40}(?![0-9a-f])", re.I),
    "md5": re.compile(r"(?<![0-9a-f])[0-9a-f]{32}(?![0-9a-f])", re.I),
    "bitcoin": re.compile(r"\b(?:bc1[a-z0-9]{25,59}|[13][a-km-zA-HJ-NP-Z1-9]{25,34})\b"),
    "windows_path": re.compile(r"\b[A-Za-z]:\\(?:[^\\/:*?\"<>|\r\n\x00]{1,255}\\)*[^\\/:*?\"<>|\r\n\x00 ]{1,255}"),
    "registry_key": re.compile(
        r"\b(?:HKEY_(?:LOCAL_MACHINE|CURRENT_USER|CLASSES_ROOT|USERS|CURRENT_CONFIG)|HK(?:LM|CU|CR|U|CC))"
        r"\\[A-Za-z0-9_\\ .{}-]{3,255}"
    ),
}
# Word boundaries must be ASCII: in decoded binary data the byte before an indicator
# is often a CJK or other non-ASCII "letter", which would hide the match.
PATTERNS = {kind: re.compile(p.pattern, (p.flags & ~re.UNICODE) | re.ASCII) for kind, p in PATTERNS.items()}
ORDER = ["url", "domain", "ipv4", "ipv6", "email", "sha256", "sha1", "md5", "bitcoin",
         "registry_key", "windows_path"]

REFANG = [
    (re.compile(r"\[\.\]|\(\.\)|\{\.\}|\[dot\]", re.I), "."),
    (re.compile(r"\[:\]"), ":"),
    (re.compile(r"\bhxxp", re.I), "http"),
    (re.compile(r"\[@\]|\[at\]", re.I), "@"),
]


def refang(text):
    for pattern, replacement in REFANG:
        text = pattern.sub(replacement, text)
    return text


def defang(kind, value):
    if kind in ("url", "domain", "email", "ipv4"):
        value = value.replace(".", "[.]")
    if kind == "url":
        value = re.sub(r"^http", "hxxp", value, flags=re.I)
    return value


def is_public_ip(value):
    try:
        ip = ipaddress.ip_address(value)
    except ValueError:
        return False
    return not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                or ip.is_reserved or ip.is_unspecified)


def plausible_domain(value):
    labels = value.lower().rstrip(".").split(".")
    if len(labels) < 2 or labels[-1] in NOT_TLDS or labels[-1].isdigit():
        return False
    tld = labels[-1]
    # Two-letter country codes are all real; longer TLDs must be known ones, otherwise
    # names like "alice.nguyen" or "System.Net.WebClient" would count as domains.
    if len(tld) != 2 and tld not in KNOWN_TLDS:
        return False
    # Version strings and numeric junk ("1.2.3a") are not domains.
    return not all(label.isdigit() for label in labels[:-1])


def scan_text(text, counts, include_private):
    """Add indicators found in one decoded chunk to `counts` (Counter of (kind, value))."""
    text = refang(text)
    for kind in ORDER:
        for match in PATTERNS[kind].finditer(text):
            value = match.group(0).rstrip(".,;:)'\"")
            if kind == "url":
                value = value.replace("&amp;", "&")  # URLs copied out of HTML
            if kind == "domain":
                if not plausible_domain(value):
                    continue
                value = value.lower()
            elif kind in ("ipv4", "ipv6"):
                if kind == "ipv6":
                    if not re.search(r"[0-9a-f]", value, re.I):
                        continue
                    try:
                        ipaddress.IPv6Address(value)  # rejects times like 01:58:33
                    except ValueError:
                        continue
                if not include_private and not is_public_ip(value):
                    continue
            elif kind in ("sha256", "sha1", "md5"):
                value = value.lower()
                if len(set(value)) < 4:  # 000000..., ffff...
                    continue
            elif kind == "email":
                value = value.lower()
            counts[(kind, value)] += 1


def scan_file(path, include_private=False, max_bytes=DEFAULT_MAX_MB * 1024 * 1024):
    """Return (Counter of (kind, value), bytes scanned, sha256 of the whole file)."""
    counts = Counter()
    sha256 = hashlib.sha256()
    scanned = 0
    tail = b""
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            sha256.update(chunk)
            if scanned < max_bytes:
                data = tail + chunk
                # latin-1 maps every byte, so binary files still yield their ASCII strings.
                scan_text(data.decode("latin-1"), counts, include_private)
                wire = " ".join(dns_wire_names(data))
                if wire:
                    scan_text(wire, counts, include_private)
                # UTF-16LE strings (common in Windows binaries and memory).
                if b"\x00" in data:
                    for start in (0, 1):  # UTF-16 strings can start at either byte offset
                        scan_text(data[start:].decode("utf-16-le", errors="ignore"), counts, include_private)
                tail = chunk[-CHUNK_OVERLAP:]
                scanned += len(chunk)
    # Indicators inside the overlap were counted twice at most; dedupe per value is fine
    # for reporting, counts are an approximation on files larger than one chunk.
    return counts, scanned, sha256.hexdigest()


def hashlookup(hashes, opener=urllib.request.urlopen):
    """Look up SHA-256 hashes in CIRCL hashlookup. Returns {hash: name or None}."""
    results = {}
    for value in hashes[:HASHLOOKUP_LIMIT]:
        try:
            with opener(HASHLOOKUP_URL.format(value), timeout=10) as response:
                data = json.loads(response.read())
                results[value] = data.get("FileName") or data.get("ProductName") or "known file"
        except Exception:  # 404 = unknown, or no network
            results[value] = None
    return results


def format_report(filename, counts, scanned, size_note, file_sha256, lookups):
    by_kind = {kind: sorted(((v, n) for (k, v), n in counts.items() if k == kind),
                            key=lambda item: (-item[1], item[0])) for kind in ORDER}
    titles = {
        "url": "URLs", "domain": "Domains", "ipv4": "IPv4 addresses", "ipv6": "IPv6 addresses",
        "email": "Email addresses", "sha256": "SHA-256 hashes", "sha1": "SHA-1 hashes",
        "md5": "MD5 hashes", "bitcoin": "Bitcoin addresses", "registry_key": "Registry keys",
        "windows_path": "Windows paths",
    }
    lines = [
        "=" * 65,
        "               TETRATRACE IOC EXTRACTION REPORT",
        "=" * 65,
        "",
        "1. SUMMARY",
        "-" * 65,
        f"Input File       : {filename}",
        f"SHA-256          : {file_sha256}",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "Status           : SUCCESS",
        f"Bytes Scanned    : {scanned}{size_note}",
        f"Indicators       : {len(counts)} unique",
    ]
    for kind in ORDER:
        if by_kind[kind]:
            lines.append(f"  {titles[kind]:<18} {len(by_kind[kind])}")
    if lookups is not None:
        known = sum(1 for v in lookups.values() if v)
        lines.append(f"Hashlookup       : {known} of {len(lookups)} hash(es) are known software")
    section = 2
    for kind in ORDER:
        if not by_kind[kind]:
            continue
        lines += ["", f"{section}. {titles[kind].upper()} (defanged; count)", "-" * 65]
        for value, count in by_kind[kind][:500]:
            extra = ""
            if lookups and kind == "sha256" and lookups.get(value):
                extra = f"  [known: {lookups[value]}]"
            lines.append(f"{count:>6}  {defang(kind, value)}{extra}")
        if len(by_kind[kind]) > 500:
            lines.append(f"... {len(by_kind[kind]) - 500} more in the CSV")
        section += 1
    if not counts:
        lines += ["", "No indicators found."]
    lines += [
        "",
        "NOTE: Indicators are extracted by pattern and are not verdicts. Check them",
        "against threat intelligence before acting on them.",
        "",
        "=" * 65,
        "              END OF IOC EXTRACTION REPORT",
        "=" * 65,
    ]
    return "\n".join(lines) + "\n"


def write_csv(path, counts):
    with open(path, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["type", "value", "defanged", "count"])
        for (kind, value), count in sorted(counts.items(), key=lambda i: (ORDER.index(i[0][0]), -i[1])):
            writer.writerow([kind, value, defang(kind, value), count])


def task_report(results):
    report = Report("IOC extraction")
    failed = [name for name, r, _ in results if r is None]
    totals = Counter()
    for _, counts, _ in results:
        if counts:
            for (kind, _value) in counts:
                totals[kind] += 1
    network = totals["url"] + totals["domain"] + totals["ipv4"] + totals["ipv6"]
    report.priority = Priority.LOW if network else Priority.INFO
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} file(s) could not be scanned"
    else:
        report.summary = (
            f"SUCCESS: {sum(totals.values())} indicator(s): {totals['url']} URLs, "
            f"{totals['domain']} domains, {totals['ipv4'] + totals['ipv6']} public IPs, "
            f"{totals['sha256'] + totals['sha1'] + totals['md5']} hashes"
        )
    section = report.add_section()
    for name, counts, error in results:
        section.add_bullet(f"{name}: {len(counts)} indicator(s)" if counts is not None else f"FAILED {name}: {error}")
    return report.to_dict()


def _truthy(value):
    return value is True or str(value).lower() in ("true", "1", "yes", "on")


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def extract(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Extract indicators of compromise from every input file."""
    log_root.bind(workflow_id=workflow_id)
    task_config = task_config or {}
    include_private = _truthy(task_config.get("include_private"))
    use_hashlookup = _truthy(task_config.get("hashlookup"))
    try:
        max_mb = int(task_config.get("max_mb") or DEFAULT_MAX_MB)
    except ValueError:
        max_mb = DEFAULT_MAX_MB
    input_files = get_input_files(pipe_result, input_files or [])
    output_files, results = [], []
    csv_files = []

    for input_file in input_files:
        filename = input_file.get("display_name") or "Input File"
        report_file = create_output_file(output_path, display_name=f"{filename}-iocs", extension="txt",
                                         data_type="openrelik:file:text")
        try:
            counts, scanned, file_sha256 = scan_file(input_file["path"], include_private, max_mb * 1024 * 1024)
            size_note = f" (limit {max_mb} MB reached)" if scanned >= max_mb * 1024 * 1024 else ""
            lookups = None
            if use_hashlookup:
                hashes = [file_sha256] + [v for (k, v) in counts if k == "sha256"]
                lookups = hashlookup(hashes)
            text = format_report(filename, counts, scanned, size_note, file_sha256, lookups)
            csv_file = create_output_file(output_path, display_name=f"{filename}-iocs", extension="csv",
                                          data_type="openrelik:file:csv")
            write_csv(csv_file.path, counts)
            csv_files.append(csv_file.to_dict())
            results.append((filename, counts, None))
        except Exception as e:
            logger.exception(f"IOC extraction failed for {filename}")
            text = (f"TETRATRACE IOC EXTRACTION REPORT\n\nInput File : {filename}\nStatus     : FAILED\n"
                    f"Error      : {e}\n")
            results.append((filename, None, str(e)))
        with open(report_file.path, "w", encoding="utf-8") as fh:
            fh.write(text)
        output_files.append(report_file.to_dict())
    output_files += csv_files  # reports first, then the CSVs for other tools

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="ioc extract",
        meta={},
        task_report=task_report(results),
    )
