# TetraTrace — b1tw1z:3
"""TetraTrace log analysis: Linux auth/syslog, Windows EVTX and web access logs.

The format is detected from the content, so the worker can sit behind an
extraction step and receive a mix of files: anything that is not a log it knows
is listed as skipped instead of failing the task.
"""

import re
from collections import Counter, defaultdict
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_common.logging import Logger
from openrelik_worker_common.file_utils import create_output_file
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

TASK_NAME = "tetratrace-worker-logs.tasks.analyze"
BRUTE_FORCE_THRESHOLD = 10
MAX_LINES = 5_000_000

TASK_METADATA = {
    "display_name": "TetraTrace Log Analysis",
    "description": (
        "Linux auth/syslog, Windows event logs (EVTX) and web access logs: brute force, "
        "logins after failures, new accounts, privilege use, services, log clearing, web attacks."
    ),
    "task_config": [
        {
            "name": "brute_force_threshold",
            "label": "Failed logins that count as brute force",
            "description": f"Per source address. Default {BRUTE_FORCE_THRESHOLD}.",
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


class Findings:
    """Collected findings for one file. Severity is HIGH, MEDIUM, LOW or INFO."""

    def __init__(self, kind):
        self.kind = kind
        self.items = []  # (severity, title, evidence lines)
        self.stats = {}

    def add(self, severity, title, evidence):
        self.items.append((severity, title, evidence[:25]))

    @property
    def priority(self):
        order = {"HIGH": Priority.HIGH, "MEDIUM": Priority.MEDIUM, "LOW": Priority.LOW}
        return max((order.get(s, Priority.INFO) for s, _, _ in self.items), default=Priority.INFO)


# --- Format detection -------------------------------------------------------------------
EVTX_MAGIC = b"ElfFile\x00"
SYSLOG_LINE = re.compile(r"^(?:\w{3}\s+\d+\s+\d\d:\d\d:\d\d|\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)\S*\s+\S+\s+[\w./-]+(?:\[\d+\])?:")
ACCESS_LINE = re.compile(r'^(\S+) \S+ \S+ \[([^\]]+)\] "(\S+) (\S+)[^"]*" (\d{3}) (\S+)(?: "([^"]*)" "([^"]*)")?')


def detect(path):
    with open(path, "rb") as fh:
        head = fh.read(65536)
    if head.startswith(EVTX_MAGIC):
        return "evtx"
    if b"\x00" in head[:4096]:
        return None
    lines = head.decode("utf-8", errors="replace").splitlines()[:50]
    if not lines:
        return None
    if sum(bool(ACCESS_LINE.match(l)) for l in lines) >= max(1, len(lines) // 2):
        return "access"
    if sum(bool(SYSLOG_LINE.match(l)) for l in lines) >= max(1, len(lines) // 2):
        return "syslog"
    return None


# --- Linux auth.log / secure / syslog -----------------------------------------------------
FAILED = re.compile(r"Failed password for (?:invalid user )?(\S+) from (\S+)")
INVALID = re.compile(r"Invalid user (\S+) from (\S+)")
ACCEPTED = re.compile(r"Accepted (password|publickey|keyboard-interactive/pam) for (\S+) from (\S+)")
SUDO = re.compile(r"sudo(?:\[\d+\])?:\s+(\S+) : .*?COMMAND=(.*)$")
SU_ROOT = re.compile(r"su(?:\[\d+\])?: .*(?:session opened for user root|Successful su for root) by (\S+)")
NEW_USER = re.compile(r"useradd(?:\[\d+\])?: new user: name=([^,]+)")
NEW_GROUP_MEMBER = re.compile(r"usermod(?:\[\d+\])?: add '([^']+)' to group '([^']+)'")
PASSWD_CHANGE = re.compile(r"passwd(?:\[\d+\])?: pam_unix\(passwd:chauthtok\): password changed for (\S+)")
SUSPICIOUS_CMD = re.compile(r"(curl|wget)\s+\S+.*\|\s*(ba)?sh|nc\s+-e|/dev/tcp/|base64\s+-d|chmod\s+\+?[0-7]*x?\s+/tmp|crontab", re.I)
PRIV_GROUPS = {"sudo", "wheel", "admin", "root", "docker"}


def analyse_syslog(lines, threshold):
    f = Findings("Linux auth / syslog")
    failed_by_ip, failed_users = Counter(), defaultdict(set)
    first_fail, accepted = {}, []
    sudo_cmds, events = [], Counter()
    for n, line in enumerate(lines, 1):
        if n > MAX_LINES:
            break
        line = line.rstrip("\n")
        if m := FAILED.search(line):
            user, ip = m.groups()
            failed_by_ip[ip] += 1
            failed_users[ip].add(user)
            first_fail.setdefault(ip, line[:15])
            events["failed login"] += 1
        elif m := INVALID.search(line):
            failed_users[m.group(2)].add(m.group(1))
        elif m := ACCEPTED.search(line):
            accepted.append((m.group(2), m.group(3), m.group(1), line[:15]))
            events["successful login"] += 1
        elif m := SUDO.search(line):
            sudo_cmds.append((m.group(1), m.group(2).strip(), line[:15]))
            events["sudo"] += 1
        elif m := SU_ROOT.search(line):
            f.add("MEDIUM", "Switched to root with su", [f"{line[:15]}  by {m.group(1)}"])
        elif m := NEW_USER.search(line):
            f.add("MEDIUM", "New user account created", [f"{line[:15]}  {m.group(1)}"])
            events["user created"] += 1
        elif m := NEW_GROUP_MEMBER.search(line):
            sev = "HIGH" if m.group(2) in PRIV_GROUPS else "LOW"
            f.add(sev, f"User added to group {m.group(2)}", [f"{line[:15]}  {m.group(1)}"])
        elif m := PASSWD_CHANGE.search(line):
            f.add("LOW", "Password changed", [f"{line[:15]}  {m.group(1)}"])
    for ip, count in failed_by_ip.most_common():
        if count >= threshold:
            users = ", ".join(sorted(failed_users[ip])[:8])
            f.add("MEDIUM", "Brute-force login attempts",
                  [f"{ip}: {count} failed logins since {first_fail[ip]} (users: {users})"])
    for user, ip, method, when in accepted:
        if failed_by_ip.get(ip, 0) >= threshold:
            f.add("HIGH", "Successful login after brute force",
                  [f"{when}  {user} from {ip} ({method}) after {failed_by_ip[ip]} failures"])
        elif user == "root":
            f.add("LOW", "Direct root login", [f"{when}  root from {ip} ({method})"])
    suspicious = [s for s in sudo_cmds if SUSPICIOUS_CMD.search(s[1])]
    if suspicious:
        f.add("HIGH", "Suspicious commands run with sudo", [f"{w}  {u}: {c}" for u, c, w in suspicious])
    if sudo_cmds:
        f.add("INFO", "Commands run with sudo", [f"{w}  {u}: {c}" for u, c, w in sudo_cmds])
    f.stats = dict(events) | {"source addresses with failures": len(failed_by_ip)}
    return f


# --- Windows EVTX ------------------------------------------------------------------------------
EVENT_ID = re.compile(r"<EventID[^>]*>(\d+)</EventID>")
TIME = re.compile(r'SystemTime="([^"]+)"')
DATA = re.compile(r'<Data Name="([^"]+)">([^<]*)</Data>')
CHANNEL = re.compile(r"<Channel>([^<]+)</Channel>")
EVTX_RULES = {
    "1102": ("HIGH", "Security log cleared"),
    "104": ("HIGH", "Event log cleared"),
    "4720": ("MEDIUM", "User account created"),
    "4726": ("LOW", "User account deleted"),
    "4728": ("HIGH", "Member added to a security-enabled global group"),
    "4732": ("HIGH", "Member added to a security-enabled local group"),
    "4756": ("HIGH", "Member added to a universal security group"),
    "7045": ("HIGH", "Service installed"),
    "4697": ("HIGH", "Service installed"),
    "4698": ("MEDIUM", "Scheduled task created"),
    "4648": ("LOW", "Logon with explicit credentials"),
}
# Service installs (7045/4697) are routine; the binary path says whether to worry.
SHELL_SERVICE = re.compile(r"(^|[\\/\s\x22])(cmd|powershell|pwsh|rundll32|mshta|regsvr32|wscript|cscript)(\.exe)?\b|%comspec%|"
                           r"\\(temp|tmp|appdata|users|programdata|perflogs)\\|^\\\\|\\admin\$", re.I)
REMOTE_ADMIN_SERVICE = re.compile(r"psexesvc|paexec|remcom|csexec|winexesvc|ateexec", re.I)


def service_severity(image_path):
    if SHELL_SERVICE.search(image_path or ""):
        return "HIGH", "Service installed that runs a shell or lives in a user/temp path"
    if REMOTE_ADMIN_SERVICE.search(image_path or ""):
        return "MEDIUM", "Remote administration service installed (PsExec-style)"
    return "LOW", "Service installed"


SUSPICIOUS_PS = re.compile(r"-enc(odedcommand)?\s|FromBase64String|IEX\b|Invoke-Expression|DownloadString|Net\.WebClient|-nop\b|bypass", re.I)


def evtx_records(path):
    from Evtx.Evtx import Evtx  # python-evtx

    with Evtx(path) as log:
        for record in log.records():
            try:
                yield record.xml()
            except Exception:  # damaged record
                continue


def analyse_evtx(xml_records, threshold):
    f = Findings("Windows event log")
    counts, failed_by_ip, failed_users = Counter(), Counter(), defaultdict(set)
    successes = []
    grouped = defaultdict(list)  # (severity, title) -> evidence, so repeats become one finding
    for xml in xml_records:
        m = EVENT_ID.search(xml)
        if not m:
            continue
        eid = m.group(1)
        counts[eid] += 1
        time_match = TIME.search(xml)
        when = time_match.group(1)[:19] if time_match else ""
        data = dict(DATA.findall(xml))
        if eid == "4625":
            ip = data.get("IpAddress", "-")
            failed_by_ip[ip] += 1
            failed_users[ip].add(data.get("TargetUserName", "?"))
        elif eid == "4624" and data.get("LogonType") in ("3", "10"):
            successes.append((when, data.get("TargetUserName", "?"), data.get("IpAddress", "-"), data.get("LogonType")))
        elif eid in EVTX_RULES:
            sev, title = EVTX_RULES[eid]
            detail = data.get("ServiceName") or data.get("TaskName") or data.get("TargetUserName") or data.get("MemberName") or data.get("MemberSid") or ""
            extra = data.get("ImagePath") or data.get("ServiceFileName") or ""
            if eid in ("7045", "4697"):
                sev, title = service_severity(extra)
            grouped[(sev, f"{title} (event {eid})")].append(f"{when}  {detail} {extra}".strip())
        elif eid in ("4688", "4104", "1"):
            text = data.get("CommandLine") or data.get("ScriptBlockText") or ""
            if SUSPICIOUS_PS.search(text):
                grouped[("HIGH", f"Suspicious PowerShell / command line (event {eid})")].append(f"{when}  {text[:300]}")
    for (sev, title), evidence in grouped.items():
        f.add(sev, f"{title} x{len(evidence)}" if len(evidence) > 1 else title, evidence)
    for ip, count in failed_by_ip.most_common():
        if count >= threshold:
            f.add("MEDIUM", "Brute-force logon attempts (4625)",
                  [f"{ip}: {count} failures (users: {', '.join(sorted(failed_users[ip])[:8])})"])
    for when, user, ip, ltype in successes:
        if failed_by_ip.get(ip, 0) >= threshold:
            f.add("HIGH", "Successful network logon after brute force (4624)",
                  [f"{when}  {user} from {ip} (logon type {ltype})"])
    f.stats = {"records": sum(counts.values())} | {f"event {k}": v for k, v in counts.most_common(12)}
    return f


# --- Web access logs ----------------------------------------------------------------------------
WEB_ATTACKS = [
    ("HIGH", "SQL injection attempts", re.compile(r"union(\s|%20|\+)+select|'\s*or\s*'?1'?\s*=\s*'?1|sleep\(\d+\)|information_schema", re.I)),
    ("HIGH", "Command injection attempts", re.compile(r";\s*(cat|id|whoami|uname)\b|%3B(cat|id|whoami)|\$\(|`", re.I)),
    ("MEDIUM", "Path traversal attempts", re.compile(r"\.\./|%2e%2e%2f|/etc/passwd|win\.ini", re.I)),
    ("MEDIUM", "Cross-site scripting attempts", re.compile(r"<script|%3Cscript|javascript:|onerror=", re.I)),
    ("LOW", "Requests for sensitive files", re.compile(r"/\.git/|/\.env\b|wp-config|/phpmyadmin|/\.aws/", re.I)),
]
SCANNERS = re.compile(r"sqlmap|nikto|nmap|masscan|dirbuster|gobuster|wpscan|nuclei|acunetix|zgrab", re.I)


def analyse_access(lines):
    f = Findings("Web access log")
    statuses, ips, attacks, scanners = Counter(), Counter(), defaultdict(list), defaultdict(set)
    for n, line in enumerate(lines, 1):
        if n > MAX_LINES:
            break
        m = ACCESS_LINE.match(line)
        if not m:
            continue
        ip, when, method, path, status, _size, _ref, agent = m.groups()
        statuses[status[0] + "xx"] += 1
        ips[ip] += 1
        for sev, title, pattern in WEB_ATTACKS:
            if pattern.search(path):
                attacks[(sev, title)].append(f"{when[:20]}  {ip}  {method} {path[:200]} -> {status}")
        if agent and SCANNERS.search(agent):
            scanners[SCANNERS.search(agent).group(0).lower()].add(ip)
    for (sev, title), evidence in attacks.items():
        f.add(sev, f"{title} ({len(evidence)})", evidence)
    for tool, addresses in scanners.items():
        f.add("MEDIUM", f"Scanner user agent: {tool}", [", ".join(sorted(addresses))])
    f.stats = dict(statuses) | {"requests": sum(ips.values()), "client addresses": len(ips)}
    if ips:
        f.stats["busiest client"] = f"{ips.most_common(1)[0][0]} ({ips.most_common(1)[0][1]})"
    return f


# --- Report ---------------------------------------------------------------------------------------
LABEL = {Priority.HIGH: "HIGH", Priority.MEDIUM: "MEDIUM", Priority.LOW: "LOW", Priority.INFO: "INFO"}
SEVERITY_ORDER = {"HIGH": 0, "MEDIUM": 1, "LOW": 2, "INFO": 3}


def format_report(filename, findings, status="SUCCESS", error=""):
    lines = [
        "=" * 65,
        "               TETRATRACE LOG ANALYSIS REPORT",
        "=" * 65,
        "",
        "1. SUMMARY",
        "-" * 65,
        f"Input File       : {filename}",
        f"Log Type         : {findings.kind if findings else 'unknown'}",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status           : {status}",
    ]
    if status != "SUCCESS":
        lines += ["", "2. ERROR", "-" * 65, error or "Unknown error"]
    else:
        lines.append(f"Highest Severity : {LABEL[findings.priority]}")
        for key, value in findings.stats.items():
            lines.append(f"  {key:<30} {value}")
        lines += ["", "2. FINDINGS", "-" * 65]
        items = sorted(findings.items, key=lambda i: SEVERITY_ORDER[i[0]])
        if not [i for i in items if i[0] != "INFO"]:
            lines.append("No suspicious activity found by the current rules.")
        for sev, title, evidence in items:
            lines += ["", f"[{sev}] {title}"] + [f"    {e}" for e in evidence]
    lines += ["", "NOTE: Rule-based findings point to activity worth reviewing; they are not a",
              "verdict on their own.", "", "=" * 65, "             END OF LOG ANALYSIS REPORT", "=" * 65]
    return "\n".join(lines) + "\n"


def analyse_file(path, threshold):
    kind = detect(path)
    if kind == "evtx":
        return analyse_evtx(evtx_records(path), threshold)
    if kind in ("syslog", "access"):
        with open(path, encoding="utf-8", errors="replace") as fh:
            return analyse_syslog(fh, threshold) if kind == "syslog" else analyse_access(fh)
    return None


def task_report(results):
    report = Report("Log analysis")
    analysed = [(n, f) for n, f, e in results if f]
    failed = [n for n, f, e in results if e]
    skipped = [n for n, f, e in results if not f and not e]
    report.priority = max((f.priority for _, f in analysed), default=Priority.INFO)
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} log(s) could not be read"
    elif not analysed:
        report.summary = f"SUCCESS: no supported logs among {len(results)} file(s)"
    else:
        high = sum(1 for _, f in analysed for s, _, _ in f.items if s == "HIGH")
        report.summary = f"SUCCESS: {len(analysed)} log(s) analysed, {high} high-severity finding(s)"
    section = report.add_section()
    for n, f in analysed:
        section.add_bullet(f"{n} ({f.kind}): highest {LABEL[f.priority]}")
        for sev, title, _ in f.items:
            if sev in ("HIGH", "MEDIUM"):
                section.add_bullet(f"{sev}: {title}", level=2)
    if skipped:
        section.add_bullet(f"Skipped (not a supported log): {', '.join(skipped[:20])}")
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def analyze(self, pipe_result=None, input_files=None, output_path=None, workflow_id=None, task_config=None):
    """Analyse every supported log among the input files."""
    log_root.bind(workflow_id=workflow_id)
    task_config = task_config or {}
    try:
        threshold = int(task_config.get("brute_force_threshold") or BRUTE_FORCE_THRESHOLD)
    except ValueError:
        threshold = BRUTE_FORCE_THRESHOLD
    input_files = get_input_files(pipe_result, input_files or [])
    output_files, results = [], []
    for input_file in input_files:
        filename = input_file.get("display_name") or "Input File"
        try:
            findings = analyse_file(input_file["path"], threshold)
            error = None
        except Exception as e:
            logger.exception(f"Log analysis failed for {filename}")
            findings, error = None, str(e)
        results.append((filename, findings, error))
        if findings is None and error is None:
            continue  # not a log: skipped, listed in the task report
        output_file = create_output_file(output_path, display_name=f"{filename}-log-analysis",
                                         extension="txt", data_type="openrelik:file:text")
        with open(output_file.path, "w", encoding="utf-8") as fh:
            fh.write(format_report(filename, findings, "FAILED" if error else "SUCCESS", error or ""))
        output_files.append(output_file.to_dict())
    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="log analysis",
        meta={},
        task_report=task_report(results),
    )
