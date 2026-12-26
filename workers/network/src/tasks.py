# TetraTrace — b1tw1z:3
import subprocess
import threading
from collections import defaultdict
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

from openrelik_worker_common.file_utils import create_output_file
from openrelik_common.logging import Logger
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import (
    create_task_result,
    get_input_files,
)

from .app import celery


TASK_NAME = "tetratrace-worker-network.tasks.analyze"
COMMAND_TIMEOUT_SECONDS = 1800
# Statistics text kept in the report; very large captures can produce megabytes.
MAX_STATISTICS_CHARS = 200_000
RISK_PRIORITY = {"HIGH": Priority.HIGH, "MEDIUM": Priority.MEDIUM, "LOW": Priority.LOW}

TASK_METADATA = {
    "display_name": "TetraTrace Network Analysis",
    "description": "Analyse PCAP files with TShark and flag suspicious network activity.",
    "task_config": [
        {
            "name": "filter",
            "label": "TShark Display Filter",
            "description": "Optional filter, e.g. dns or tcp.port==80",
            "type": "text",
            "required": False,
        },
    ],
}

log_root = Logger()
logger = log_root.get_logger(__name__, get_task_logger(__name__))


@signals.task_prerun.connect
def on_task_prerun(sender, task_id, task, args, kwargs, **_):
    log_root.bind(
        task_id=task_id,
        task_name=task.name,
        worker_name=TASK_METADATA.get("display_name"),
    )


def run_tshark(cmd):
    """Run TShark to completion and return stdout; raise RuntimeError on failure."""
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"TShark timed out after {COMMAND_TIMEOUT_SECONDS} seconds") from e
    except OSError as e:  # tshark missing
        raise RuntimeError(f"Could not run TShark: {e}") from e

    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "TShark execution failed")

    return result.stdout


def tshark_lines(cmd):
    """Yield TShark stdout line by line, so huge captures are not held in memory.

    The process is killed after COMMAND_TIMEOUT_SECONDS. Raises RuntimeError at the
    end if TShark failed or timed out.
    """
    try:
        process = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, errors="replace",
        )
    except OSError as e:
        raise RuntimeError(f"Could not run TShark: {e}") from e

    timed_out = threading.Event()

    def kill():
        timed_out.set()
        process.kill()

    watchdog = threading.Timer(COMMAND_TIMEOUT_SECONDS, kill)
    watchdog.start()
    try:
        for line in process.stdout:
            yield line.rstrip("\n")
        stderr = process.stderr.read()
        process.wait()
    finally:
        watchdog.cancel()
        if process.poll() is None:
            process.kill()
            process.wait()
    if timed_out.is_set():
        raise RuntimeError(f"TShark timed out after {COMMAND_TIMEOUT_SECONDS} seconds")
    if process.returncode != 0:
        raise RuntimeError(stderr.strip() or "TShark execution failed")


def is_true(value):
    """tshark prints booleans as True/False (4.2+) or 1/0 (older versions)."""
    return value in ("True", "1")


def analyse_pcap(file_path, display_filter=""):
    """Generate traffic statistics and heuristic security findings."""

    base_cmd = ["tshark", "-r", file_path]
    # -Y does not apply to -z statistics, so the filter is also passed to each
    # statistic ("io,phs,<filter>"); otherwise the statistics ignore it.
    stat_suffix = f",{display_filter}" if display_filter else ""

    findings = []
    port_activity = defaultdict(set)
    nxdomain_counts = defaultdict(int)
    nxdomain_names = defaultdict(set)

    packet_count = 0
    ftp_count = 0
    telnet_count = 0
    http_count = 0

    # First pass: protocol hierarchy and IP conversation statistics.
    stats_cmd = base_cmd + [
        "-q",
        "-z", f"io,phs{stat_suffix}",
        "-z", f"conv,ip{stat_suffix}",
    ]

    statistics = run_tshark(stats_cmd)
    if len(statistics) > MAX_STATISTICS_CHARS:
        statistics = (
            statistics[:MAX_STATISTICS_CHARS]
            + f"\n... statistics truncated at {MAX_STATISTICS_CHARS} characters ..."
        )

    # Second pass: extract fields required for security checks.
    fields_cmd = base_cmd + (["-Y", display_filter] if display_filter else []) + [
        "-T", "fields",
        "-E", "separator=|",
        "-E", "occurrence=f",
        "-e", "frame.number",
        "-e", "ip.src",
        "-e", "ip.dst",
        "-e", "tcp.dstport",
        "-e", "udp.dstport",
        "-e", "tcp.srcport",
        "-e", "udp.srcport",
        "-e", "dns.flags.rcode",
        "-e", "_ws.col.protocol",
        "-e", "tcp.flags.syn",
        "-e", "tcp.flags.ack",
        "-e", "dns.qry.name",
    ]

    for line in tshark_lines(fields_cmd):
        values = line.split("|")

        if len(values) < 12:
            continue

        packet_count += 1

        (frame, src, dst, tcp_dst, udp_dst, tcp_src, udp_src, dns_rcode, protocol,
         syn, ack, query) = values[:12]

        destination_port = tcp_dst or udp_dst
        source_port = tcp_src or udp_src

        # Detect distinct destination ports probed by each source. Only connection
        # attempts count: a TCP SYN without ACK, or a UDP packet sent from a higher
        # port to a lower one. Replies (e.g. a DNS server answering many client
        # ephemeral ports) are ignored, which avoids false positives.
        if src and dst:
            if tcp_dst and is_true(syn) and not is_true(ack):
                port_activity[(src, dst)].add(tcp_dst)
            elif udp_dst and udp_src.isdigit() and udp_dst.isdigit() and int(udp_src) > int(udp_dst):
                port_activity[(src, dst)].add(udp_dst)

        # Count DNS NXDOMAIN responses (response code 3) per client that asked.
        if dst and dns_rcode == "3":
            nxdomain_counts[dst] += 1
            if query and len(nxdomain_names[dst]) < 5:
                nxdomain_names[dst].add(query)

        # Identify protocols commonly associated with cleartext traffic.
        if source_port == "21" or destination_port == "21":
            ftp_count += 1

        if source_port == "23" or destination_port == "23":
            telnet_count += 1

        if protocol.upper() == "HTTP":
            http_count += 1

    # Detection 1: possible port scanning.
    for (src, dst), ports in port_activity.items():
        if len(ports) >= 10:
            findings.append({
                "severity": "HIGH",
                "title": "Possible Port Scanning",
                "evidence": (
                    f"{src} contacted {len(ports)} distinct destination "
                    f"ports on {dst}."
                ),
                "recommendation": (
                    "Investigate the source IP and review the contacted ports."
                ),
            })

    # Detection 2: repeated DNS failures.
    for src, count in nxdomain_counts.items():
        if count >= 10:
            findings.append({
                "severity": "MEDIUM",
                "title": "Repeated DNS NXDOMAIN Responses",
                "evidence": (
                    f"{src} received {count} NXDOMAIN responses for "
                    f"non-existent domains, e.g. "
                    f"{', '.join(sorted(nxdomain_names[src]))}."
                ),
                "recommendation": (
                    "Review the requested domains for suspicious or "
                    "non-existent domain patterns."
                ),
            })

    # Detection 3: FTP cleartext protocol usage.
    if ftp_count:
        findings.append({
            "severity": "MEDIUM",
            "title": "FTP Traffic Detected",
            "evidence": (
                f"{ftp_count} packets used FTP port 21."
            ),
            "recommendation": (
                "Check whether sensitive information is transmitted "
                "over FTP. Prefer encrypted file transfer."
            ),
        })

    # Detection 4: Telnet cleartext protocol usage.
    if telnet_count:
        findings.append({
            "severity": "MEDIUM",
            "title": "Telnet Traffic Detected",
            "evidence": (
                f"{telnet_count} packets used Telnet port 23."
            ),
            "recommendation": (
                "Replace Telnet with SSH to protect remote sessions."
            ),
        })

    # Detection 5: unencrypted HTTP traffic.
    if http_count:
        findings.append({
            "severity": "LOW",
            "title": "Unencrypted HTTP Traffic Detected",
            "evidence": (
                f"{http_count} packets were identified as HTTP."
            ),
            "recommendation": (
                "Use HTTPS wherever possible to protect transmitted data."
            ),
        })

    # Determine overall risk.
    severities = [item["severity"] for item in findings]

    if "HIGH" in severities:
        overall_risk = "HIGH"
    elif "MEDIUM" in severities:
        overall_risk = "MEDIUM"
    else:
        overall_risk = "LOW"

    # Construct the UI report.
    report = []

    report.append("=" * 65)
    report.append("             TETRATRACE NETWORK THREAT ASSESSMENT")
    report.append("=" * 65)

    report.append("")
    report.append("1. PCAP ANALYSIS SUMMARY")
    report.append("-" * 65)
    report.append("Status: SUCCESS")
    report.append(f"Analysis time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    report.append(f"Packets analysed: {packet_count}")
    report.append(f"Display filter: {display_filter or 'None'}")
    report.append("")

    report.append("2. TSHARK NETWORK STATISTICS")
    report.append("-" * 65)
    report.append(statistics or "No network statistics available.")
    report.append("")

    report.append("3. SECURITY FINDINGS")
    report.append("-" * 65)

    if findings:
        for index, finding in enumerate(findings, start=1):
            report.append(f"\nFinding {index}: {finding['title']}")
            report.append(f"Severity: {finding['severity']}")
            report.append(f"Evidence: {finding['evidence']}")
            report.append(
                f"Recommendation: {finding['recommendation']}"
            )
    else:
        report.append("No suspicious indicators were detected by the")
        report.append("currently configured heuristic detection rules.")

    report.append("")
    report.append("4. OVERALL RISK ASSESSMENT")
    report.append("-" * 65)
    report.append(f"Overall Risk Level: {overall_risk}")
    report.append(f"Total Findings: {len(findings)}")
    report.append("")

    report.append(
        "NOTE: Findings are heuristic indicators and require "
        "further investigation. They do not independently prove "
        "malicious activity. A LOW risk result does not guarantee "
        "that the network traffic is safe."
    )

    report.append("")
    report.append("=" * 65)
    report.append("                 END OF TETRATRACE REPORT")
    report.append("=" * 65)

    return {
        "report": "\n".join(report) + "\n",
        "risk": overall_risk,
        "findings": findings,
        "packets": packet_count,
    }


def format_failure(filename, display_filter, error):
    """Report for a capture TShark could not read; states FAILED and the error."""
    return "\n".join([
        "=" * 65,
        "             TETRATRACE NETWORK THREAT ASSESSMENT",
        "=" * 65,
        "",
        "1. PCAP ANALYSIS SUMMARY",
        "-" * 65,
        f"Input file: {filename}",
        "Status: FAILED",
        f"Analysis time: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Display filter: {display_filter or 'None'}",
        "",
        "2. ERROR",
        "-" * 65,
        str(error).strip() or "Unknown error",
        "",
        "=" * 65,
        "                 END OF TETRATRACE REPORT",
        "=" * 65,
    ]) + "\n"


def task_report(results):
    """Task summary for the UI. results: [(filename, assessment or None, error)]."""
    report = Report("Network threat assessment")
    failed = [name for name, assessment, _ in results if assessment is None]
    risks = [a["risk"] for _, a, _ in results if a]
    worst = next((r for r in ("HIGH", "MEDIUM", "LOW") if r in risks), None)
    report.priority = RISK_PRIORITY.get(worst, Priority.INFO)
    findings = sum(len(a["findings"]) for _, a, _ in results if a)
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} capture(s) could not be read"
    else:
        report.summary = f"SUCCESS: {findings} finding(s), overall risk {worst}"
    section = report.add_section()
    for name, assessment, error in results:
        if assessment is None:
            section.add_bullet(f"FAILED {name}: {error}")
            continue
        section.add_bullet(
            f"{name}: {assessment['packets']} packets, risk {assessment['risk']}"
        )
        for finding in assessment["findings"]:
            section.add_bullet(f"{finding['severity']}: {finding['title']}", level=2)
    return report.to_dict()


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def command(
    self,
    pipe_result: str = None,
    input_files: list = None,
    output_path: str = None,
    workflow_id: str = None,
    task_config: dict = None,
) -> str:
    """Analyse PCAP files and generate a security assessment report."""

    log_root.bind(workflow_id=workflow_id)
    logger.info(f"Starting {TASK_NAME} for workflow {workflow_id}")

    input_files = get_input_files(pipe_result, input_files or [])
    output_files = []

    display_filter = ((task_config or {}).get("filter") or "").strip()

    results = []
    for input_file in input_files:
        filename = input_file.get("display_name") or "Capture"
        output_file = create_output_file(
            output_path,
            display_name=f"{filename}-threat-report",
            extension="txt",
            data_type="openrelik:file:text",
        )

        try:
            assessment = analyse_pcap(input_file.get("path"), display_filter)
            text = assessment["report"]
            results.append((filename, assessment, None))
        except Exception as error:
            logger.exception(f"Network analysis failed for {filename}")
            text = format_failure(filename, display_filter, error)
            results.append((filename, None, str(error).strip().splitlines()[-1] if str(error).strip() else "error"))

        with open(output_file.path, "w", encoding="utf-8") as fh:
            fh.write(text)

        output_files.append(output_file.to_dict())

    logger.info(f"Finished {TASK_NAME} for workflow {workflow_id}")

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command=f"tshark -Y {display_filter}" if display_filter else "tshark",
        meta={},
        task_report=task_report(results),
    )
