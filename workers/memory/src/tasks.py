# TetraTrace — b1tw1z:3
import functools
import re
import shlex
import subprocess
from concurrent.futures import ThreadPoolExecutor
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


TASK_NAME = "tetratrace-worker-memory.tasks.analyze"
COMMAND_TIMEOUT_SECONDS = 3600

# Full triage, used when the plugin field is blank or says "triage". windows.info
# runs first (it identifies the OS and downloads the symbol tables), then the rest
# run in parallel. NetScan only supports Vista and later, so it is skipped on XP.
TRIAGE_KEYWORD = "triage"
TRIAGE_INFO_PLUGIN = "windows.info.Info"
TRIAGE_PLUGINS = [
    "windows.pstree.PsTree",
    "windows.cmdline.CmdLine",
    "windows.malfind.Malfind",
]
TRIAGE_VISTA_PLUS_PLUGINS = ["windows.netscan.NetScan"]
TRIAGE_PARALLELISM = 3

TASK_METADATA = {
    "display_name": "TetraTrace Memory Analysis",
    "description": "Analyse memory images with Volatility 3 plugins.",
    "task_config": [
        {
            "name": "plugin",
            "label": "Volatility Plugin",
            "description": (
                "Leave blank for a full Windows triage (system info, process tree, "
                "command lines, injected code, and network connections on Vista+) "
                "with a summary report. Or enter one or more plugins separated by "
                "commas, e.g. windows.pslist.PsList, windows.malfind.Malfind. "
                "Names are not case-sensitive."
            ),
            "type": "text",
            "required": False,
        },
        {
            "name": "arguments",
            "label": "Plugin Arguments",
            "description": (
                "Optional, e.g. '--pid 1234'. Only used when a single plugin is "
                "selected."
            ),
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


@functools.lru_cache(maxsize=1)
def available_plugins():
    """Return the installed Volatility 3 plugin names (e.g. 'windows.info.Info')."""
    try:
        from volatility3 import framework, plugins

        framework.import_files(plugins, True)
        return sorted(framework.list_plugins())
    except Exception:  # Volatility not importable; let vol itself report errors.
        logger.exception("Could not load the Volatility 3 plugin list")
        return []


def resolve_plugin(name):
    """Map a user-supplied plugin name to the exact name Volatility expects.

    Volatility 3 plugin names are case-sensitive ('windows.info.Info'), so
    'windows.info.info' used to fail. Match case-insensitively, and also accept
    the module path alone ('windows.pslist' -> 'windows.pslist.PsList').
    """
    plugins = available_plugins()
    if not plugins or name in plugins:
        return name

    lowered = name.lower()
    exact = [p for p in plugins if p.lower() == lowered]
    if exact:
        return exact[0]

    by_module = [p for p in plugins if p.lower().rsplit(".", 1)[0] == lowered]
    if len(by_module) == 1:
        return by_module[0]

    suggestions = [p for p in plugins if lowered in p.lower()][:10]
    hint = f" Did you mean: {', '.join(suggestions)}?" if suggestions else ""
    raise ValueError(f"Unknown Volatility 3 plugin '{name}'.{hint}")


def format_report(filename, plugin, output, error, return_code):
    """Format Volatility output into a readable report."""

    status = "SUCCESS" if return_code == 0 else "FAILED"

    report = [
        "=" * 65,
        "              TETRATRACE MEMORY ANALYSIS REPORT",
        "=" * 65,
        "",
        "1. ANALYSIS DETAILS",
        "-" * 65,
        f"Input File       : {filename}",
        "Analysis Engine  : Volatility 3",
        f"Plugin           : {plugin}",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Scan Status      : {status}",
        "",
        "2. ANALYSIS RESULTS",
        "-" * 65,
    ]

    if output.strip():
        report.append(output.strip())
    else:
        report.append("No plugin output was generated.")

    report.extend([
        "",
        "3. EXECUTION DETAILS",
        "-" * 65,
        f"Process Exit Code: {return_code}",
    ])

    if error.strip():
        report.extend([
            "",
            "4. WARNINGS / ERRORS",
            "-" * 65,
            error.strip(),
        ])

    report.extend([
        "",
        "=" * 65,
        "             END OF MEMORY ANALYSIS REPORT",
        "=" * 65,
    ])

    return "\n".join(report) + "\n"


def parse_plugin_list(value):
    """Return (plugins, is_triage) for the plugin field.

    Blank or "triage" means full triage. Otherwise a comma-separated list of
    plugin names, each resolved case-insensitively.
    """
    names = [n.strip() for n in (value or "").split(",") if n.strip()]
    if not names or (len(names) == 1 and names[0].lower() == TRIAGE_KEYWORD):
        return [], True
    plugins = []
    for name in names:
        plugin = resolve_plugin(name)
        if plugin not in plugins:
            plugins.append(plugin)
    return plugins, False


# Plugin arguments may only be options and plain values (PIDs, offsets, names).
# Paths are refused: every case's evidence is on the same shared volume, and
# options like --yara-file would otherwise read arbitrary files.
_ARG_TOKEN = re.compile(r"^(--?[A-Za-z][A-Za-z0-9-]*(=[A-Za-z0-9_.,:*-]*)?|[A-Za-z0-9_.,:*-]+)$")


def validate_plugin_args(arguments):
    """Split and check plugin arguments; raise ValueError for anything path-like."""
    args = shlex.split(arguments or "")
    for token in args:
        if ".." in token or not _ARG_TOKEN.match(token):
            raise ValueError(
                f"Plugin argument '{token}' is not allowed: use options and plain "
                "values such as --pid 1234; file paths are refused."
            )
    return args


def run_volatility(image_path, plugin, plugin_args=()):
    """Run one Volatility plugin. Returns (stdout, stderr, return_code)."""
    # -q hides the progress bar, which otherwise floods stderr.
    cmd = ["vol", "-q", "-f", image_path, plugin, *plugin_args]
    logger.info(f"Running: {shlex.join(cmd)}")
    try:
        process = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            errors="replace",
            check=False,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except Exception as error:  # Timeout or missing binary.
        logger.exception(f"Volatility {plugin} failed")
        return "", str(error), 1
    if process.returncode != 0:
        logger.error(
            f"Volatility {plugin} exited with {process.returncode}: "
            f"{process.stderr.strip()[-2000:]}"
        )
    return process.stdout, process.stderr, process.returncode


def parse_info(output):
    """Parse windows.info output ('Variable<TAB>Value' rows) into a dict."""
    info = {}
    for line in output.splitlines():
        key, sep, value = line.partition("\t")
        if sep:
            info[key.strip()] = value.strip()
    return info


def parse_processes(output):
    """Return [(pid, name)] from pslist/pstree output."""
    processes = []
    for line in output.splitlines():
        match = re.match(r"^\**\s*(\d+)\t(\d+)\t([^\t]+)\t0x", line)
        if match:
            processes.append((int(match.group(1)), match.group(3)))
    return processes


def parse_malfind(output):
    """Return {(pid, name): {"regions": n, "mz": n}} from malfind output.

    "mz" counts regions starting with an MZ header: a whole executable sitting
    in private read-write-execute memory, the classic sign of code injection.
    """
    hits = {}
    for line in output.splitlines():
        columns = line.split("\t")
        if len(columns) > 9 and columns[0].isdigit() and columns[2].startswith("0x"):
            entry = hits.setdefault((int(columns[0]), columns[1]), {"regions": 0, "mz": 0})
            entry["regions"] += 1
            if "MZ header" in columns[9]:
                entry["mz"] += 1
    return hits


def triage_assessment(results):
    """Summarise triage results: failed plugins and malfind findings."""
    failed = [plugin for plugin, (_, _, code) in results.items() if code != 0]
    malfind = results.get("windows.malfind.Malfind")
    malfind_ok = bool(malfind and malfind[2] == 0)
    hits = parse_malfind(malfind[0]) if malfind_ok else {}
    injected = {k: v for k, v in hits.items() if v["mz"]}
    rwx_only = {k: v for k, v in hits.items() if not v["mz"]}
    if not results or TRIAGE_INFO_PLUGIN in failed:
        status = "FAILED"
    elif failed:
        status = "PARTIAL"
    else:
        status = "SUCCESS"
    return {
        "status": status,
        "failed": failed,
        "malfind_ok": malfind_ok,
        "injected": injected,
        "rwx_only": rwx_only,
    }


def verdict(assessment):
    if assessment["injected"]:
        return "SUSPICIOUS - investigate the processes above."
    if not assessment["malfind_ok"]:
        return "INCOMPLETE - malfind did not run, so code injection was not checked."
    if assessment["failed"]:
        return "No injected code detected by malfind, but some plugins failed (see above)."
    return "No injected code detected by malfind."


def format_triage_summary(filename, info, results):
    """Build the one-page triage summary from the individual plugin results."""
    assessment = triage_assessment(results)

    def status(plugin):
        return "SUCCESS" if results[plugin][2] == 0 else "FAILED"

    if info:
        major = info.get("NtMajorVersion", "?")
        minor = info.get("NtMinorVersion", "?")
        sp = info.get("CSDVersion", "")
        os_line = f"Windows NT {major}.{minor}"
        if (major, minor) == ("5", "1"):
            os_line = "Windows XP"
        if sp and sp != "0":
            os_line += f" Service Pack {sp}"
        os_line += f" ({'64-bit' if info.get('Is64Bit') == 'True' else '32-bit'})"
    else:
        os_line = "not identified (windows.info.Info failed)"

    lines = [
        "=" * 65,
        "              TETRATRACE MEMORY TRIAGE SUMMARY",
        "=" * 65,
        "",
        "1. SYSTEM",
        "-" * 65,
        f"Input File       : {filename}",
        f"Status           : {assessment['status']}",
        f"Operating System : {os_line}",
        f"Build            : {info.get('NTBuildLab', 'unknown')}",
        f"Capture Time     : {info.get('SystemTime', 'unknown')}",
        f"Processors       : {info.get('KeNumberProcessors', 'unknown')}",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "2. PLUGINS RUN",
        "-" * 65,
    ]
    for plugin in results:
        lines.append(f"{status(plugin):<8} {plugin}")

    if not info:
        error = results.get(TRIAGE_INFO_PLUGIN, ("", "", 1))[1].strip()
        lines += [
            "",
            "Triage stopped: Volatility could not identify a Windows image, so the",
            "other plugins were not run. Linux and macOS images need a matching",
            "symbol table (ISF); run a specific plugin instead of triage.",
        ]
        if error:
            lines += ["", "Error (last lines):", *error.splitlines()[-5:]]

    pstree = results.get("windows.pstree.PsTree")
    if pstree and pstree[2] == 0:
        processes = parse_processes(pstree[0])
        lines += ["", "3. PROCESSES", "-" * 65, f"{len(processes)} processes found (see the PsTree report)."]

    if assessment["malfind_ok"]:
        injected, rwx_only = assessment["injected"], assessment["rwx_only"]
        lines += ["", "4. SUSPICIOUS MEMORY (MALFIND)", "-" * 65]
        if injected:
            lines.append("LIKELY CODE INJECTION - executable (MZ) code in private RWX memory:")
            for (pid, name), hit in sorted(injected.items()):
                lines.append(f"  PID {pid:<6} {name:<18} {hit['mz']} region(s)")
        else:
            lines.append("No executable (MZ) code found in private RWX memory.")
        if rwx_only:
            lines.append("")
            lines.append("Other RWX regions (often legitimate; review in the Malfind report):")
            for (pid, name), hit in sorted(rwx_only.items()):
                lines.append(f"  PID {pid:<6} {name:<18} {hit['regions']} region(s)")

    lines += [
        "",
        f"VERDICT: {verdict(assessment)}",
        "",
        "NOTE: Automated triage highlights indicators for an investigator to",
        "review. It does not prove or rule out a compromise on its own.",
        "",
        "=" * 65,
        "             END OF MEMORY TRIAGE SUMMARY",
        "=" * 65,
    ]
    return "\n".join(lines) + "\n"


def write_report(output_path, display_name, content):
    output_file = create_output_file(
        output_path,
        display_name=display_name,
        extension="txt",
        data_type="openrelik:file:text",
    )
    with open(output_file.path, "w", encoding="utf-8") as fh:
        fh.write(content)
    return output_file.to_dict()


def run_triage(image_path, filename, output_path):
    """Run the triage plugin set and write the summary plus one report per plugin.

    Returns (output_files, command_summary, assessment).
    """
    results = {}
    results[TRIAGE_INFO_PLUGIN] = run_volatility(image_path, TRIAGE_INFO_PLUGIN)
    info = parse_info(results[TRIAGE_INFO_PLUGIN][0]) if results[TRIAGE_INFO_PLUGIN][2] == 0 else {}

    if info:
        plugins = list(TRIAGE_PLUGINS)
        if info.get("NtMajorVersion", "0").isdigit() and int(info["NtMajorVersion"]) >= 6:
            plugins += TRIAGE_VISTA_PLUS_PLUGINS
        with ThreadPoolExecutor(max_workers=TRIAGE_PARALLELISM) as pool:
            for plugin, result in zip(plugins, pool.map(lambda p: run_volatility(image_path, p), plugins)):
                results[plugin] = result
        command_summary = "triage: " + ", ".join(results)
    else:
        # Not a Windows image Volatility can read: stop instead of running every
        # plugin into the same error, but still write the summary.
        results[TRIAGE_INFO_PLUGIN] = (
            results[TRIAGE_INFO_PLUGIN][0],
            results[TRIAGE_INFO_PLUGIN][1],
            results[TRIAGE_INFO_PLUGIN][2] or 1,  # info ran but parsed nothing
        )
        command_summary = "triage stopped: windows.info.Info could not identify a Windows image"

    outputs = [write_report(
        output_path, f"{filename}-triage-summary", format_triage_summary(filename, info, results)
    )]
    for plugin, (out, err, code) in results.items():
        outputs.append(write_report(
            output_path, f"{filename}-{plugin}", format_report(filename, plugin, out, err, code)
        ))
    return outputs, command_summary, triage_assessment(results)


def task_report(results):
    """Task summary for the UI. results: [(filename, assessment)]."""
    report = Report("Memory analysis")
    injected = [name for name, a in results if a["injected"]]
    failed = [name for name, a in results if a["status"] == "FAILED"]
    partial = [name for name, a in results if a["status"] == "PARTIAL"]
    if injected:
        report.priority = Priority.HIGH
    elif any(a["rwx_only"] for _, a in results):
        report.priority = Priority.LOW
    else:
        report.priority = Priority.INFO

    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} image(s) could not be analysed"
    elif injected:
        report.summary = f"SUCCESS: likely code injection in {len(injected)} image(s)"
    elif partial:
        report.summary = f"SUCCESS: {len(partial)} image(s) only partly analysed (some plugins failed)"
    else:
        report.summary = f"SUCCESS: {len(results)} image(s) analysed, no injected code found"

    section = report.add_section()
    for name, a in results:
        line = f"{a['status']} {name}"
        if a["failed"]:
            line += f" (failed: {', '.join(a['failed'])})"
        section.add_bullet(line)
        for (pid, process), hit in sorted(a["injected"].items()):
            section.add_bullet(f"PID {pid} {process}: {hit['mz']} injected MZ region(s)", level=2)
        if a["rwx_only"]:
            # These set the priority to LOW, so say what they are.
            section.add_bullet(
                f"{len(a['rwx_only'])} process(es) with other RWX memory (no MZ header; "
                "often legitimate, e.g. JIT or security software): review the Malfind report",
                level=2,
            )
            for (pid, process), hit in sorted(a["rwx_only"].items()):
                section.add_bullet(f"PID {pid} {process}: {hit['regions']} region(s)", level=3)
    return report.to_dict()


def single_plugin_assessment(plugin_results):
    """Assessment for plugins run by name. plugin_results: {plugin: (out, err, code)}."""
    assessment = triage_assessment(plugin_results)
    # Without windows.info in the run, status depends only on the plugins asked for.
    failed = assessment["failed"]
    assessment["status"] = (
        "FAILED" if len(failed) == len(plugin_results) else "PARTIAL" if failed else "SUCCESS"
    )
    return assessment


def config_error_assessment(error):
    return {"status": "FAILED", "failed": [str(error)], "malfind_ok": False,
            "injected": {}, "rwx_only": {}}


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def command(
    self,
    pipe_result: str = None,
    input_files: list = None,
    output_path: str = None,
    workflow_id: str = None,
    task_config: dict = None,
) -> str:
    """Run Volatility 3 and generate formatted reports."""

    log_root.bind(workflow_id=workflow_id)
    logger.info(f"Starting {TASK_NAME} for workflow {workflow_id}")

    task_config = task_config or {}
    input_files = get_input_files(pipe_result, input_files or [])
    output_files = []

    # A bad plugin name or argument still produces a FAILED report per input.
    config_error = None
    plugins, is_triage, plugin_args = [], False, []
    try:
        plugins, is_triage = parse_plugin_list(task_config.get("plugin"))
        plugin_args = validate_plugin_args(task_config.get("arguments"))
    except ValueError as e:
        config_error = e
    if len(plugins) > 1 and plugin_args:
        logger.warning("Plugin arguments are ignored when several plugins are selected")
        plugin_args = []

    commands = []
    results = []
    for input_file in input_files:
        filename = input_file.get("display_name") or "Memory Image"
        image_path = input_file.get("path")

        if config_error:
            output_files.append(write_report(
                output_path, f"{filename}-memory-report",
                format_report(filename, task_config.get("plugin") or "triage", "", str(config_error), 2),
            ))
            results.append((filename, config_error_assessment(config_error)))
            continue

        if is_triage:
            outputs, command_summary, assessment = run_triage(image_path, filename, output_path)
            output_files += outputs
            results.append((filename, assessment))
            if command_summary not in commands:
                commands.append(command_summary)
            continue

        plugin_results = {}
        for plugin in plugins:
            out, err, code = run_volatility(image_path, plugin, plugin_args)
            plugin_results[plugin] = (out, err, code)
            output_files.append(write_report(
                output_path,
                f"{filename}-{plugin}" if len(plugins) > 1 else f"{filename}-memory-report",
                format_report(filename, plugin, out, err, code),
            ))
        results.append((filename, single_plugin_assessment(plugin_results)))
        command_summary = shlex.join(["vol", ", ".join(plugins), *plugin_args])
        if command_summary not in commands:
            commands.append(command_summary)

    logger.info(f"Finished {TASK_NAME} for workflow {workflow_id}")

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="; ".join(commands) or "vol",
        meta={},
        task_report=task_report(results),
    )
