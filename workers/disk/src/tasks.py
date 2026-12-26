import re
import shlex
import subprocess
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

# API docs - https://openrelik.github.io/openrelik-worker-common/openrelik_worker_common/index.html
from openrelik_worker_common.file_utils import create_output_file
from openrelik_common.logging import Logger
from openrelik_worker_common.reporting import Priority, Report
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

# Task name used to register and route the task to the correct queue.
TASK_NAME = "tetratrace-worker-disk.tasks.analyze"

# Sleuth Kit commands this worker is allowed to run. Only these binaries can be
# executed, so the workflow configuration cannot be used to run arbitrary programs.
# "auto" is TetraTrace's own mode: mmls, then fsstat on every partition found.
ALLOWED_COMMANDS = {
    "auto": "Partition table, then filesystem details for every partition",
    "fsstat": "Filesystem details (type, layout, metadata ranges)",
    "fls": "List files and directories, including deleted entries",
    "mmls": "Partition table layout",
    "istat": "Metadata for one inode (set the inode number in Arguments)",
    "ils": "List inode (metadata) entries",
    "img_stat": "Image file format details",
}
DEFAULT_COMMAND = "auto"
COMMAND_TIMEOUT_SECONDS = 1800

# Options each command accepts. Anything else in Arguments is rejected, so the
# arguments cannot name extra image files (every case's evidence sits on the same
# shared volume). "flags" take no value; "values" take the next token.
# "address" says whether a trailing inode/metadata address is allowed after the image.
_IMAGE_OPTS = {"i", "b", "o"}
COMMAND_OPTIONS = {
    "fsstat": {"flags": "tvV", "values": _IMAGE_OPTS | {"f"}, "address": None},
    "fls": {"flags": "adDFlhpruvV", "values": _IMAGE_OPTS | {"f", "m", "z", "s"}, "address": "optional"},
    "mmls": {"flags": "BrvVaAmM", "values": _IMAGE_OPTS | {"t"}, "address": None},
    "istat": {"flags": "rvV", "values": _IMAGE_OPTS | {"f", "z", "s", "B"}, "address": "required"},
    "ils": {"flags": "emaAlLpZvV", "values": _IMAGE_OPTS | {"f", "z", "s"}, "address": "range"},
    "img_stat": {"flags": "tvV", "values": _IMAGE_OPTS, "address": None},
}
# Value checks per option letter.
_NUMBER = re.compile(r"^\d+(@\d+)?$")  # -o 2048, -o 63@512
_NAME = re.compile(r"^[A-Za-z0-9_]+$")  # -f ntfs, -i ewf, -t dos
_ZONE = re.compile(r"^[A-Za-z0-9_+:/-]+$")  # -z UTC, -z Europe/Berlin
VALUE_PATTERNS = {"o": _NUMBER, "b": _NUMBER, "s": _NUMBER, "B": _NUMBER,
                  "f": _NAME, "i": _NAME, "t": _NAME, "z": _ZONE,
                  "m": re.compile(r"^\S+$")}  # fls -m is only an output path prefix
# Inode / NTFS metadata addresses: 12, 12-128, 12-128-1. ils also takes a range.
ADDRESS = re.compile(r"^\d+(-\d+){0,2}$")

# Task metadata for registration in the core system.
TASK_METADATA = {
    "display_name": "TetraTrace Disk Analysis",
    "description": (
        "Analyse disk images with Sleuth Kit. Auto mode reads the partition table "
        "and runs fsstat on every partition."
    ),
    # Configuration that will be rendered as a web form in the UI, and any data entered
    # by the user will be available to the task function when executing (task_config).
    "task_config": [
        {
            "name": "command",
            "label": "Sleuth Kit Command",
            "description": (
                "Defaults to auto: mmls, then fsstat on each partition (or on the "
                "image itself if it has no partition table)."
            ),
            "type": "select",
            "items": list(ALLOWED_COMMANDS),
            "required": False,
        },
        {
            "name": "arguments",
            "label": "Arguments",
            "description": (
                "Optional Sleuth Kit options placed before the image path, e.g. "
                "'-r -p' for fls or '-o 2048' for a partition offset. For istat, end "
                "with the inode address (e.g. '-o 2048 12' or NTFS '12-128-1'). "
                "Not used in auto mode."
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


def validate_arguments(sk_cmd, args):
    """Check Sleuth Kit arguments against the command's known options.

    Returns (options, address): the option tokens, and the trailing inode address
    (or None). Raises ValueError naming the first token that is not allowed.
    """
    spec = COMMAND_OPTIONS[sk_cmd]
    address = None
    # A trailing number is the inode address, unless it is the value of the option
    # before it ("-o 2048").
    follows_value_option = (
        len(args) >= 2 and args[-2].startswith("-") and args[-2][1:] in spec["values"]
    )
    if spec["address"] and args and ADDRESS.match(args[-1]) and not follows_value_option:
        address = args[-1]
        args = args[:-1]
    if spec["address"] == "required" and address is None:
        raise ValueError(
            f"{sk_cmd} needs an inode address at the end of Arguments, e.g. '12' or '12-128-1'."
        )

    i = 0
    while i < len(args):
        token = args[i]
        if not token.startswith("-") or token == "-":
            raise ValueError(
                f"'{token}' is not an option {sk_cmd} accepts here. Extra file paths "
                "are not allowed; the image is passed automatically."
            )
        letters = token[1:]
        if len(letters) == 1 and letters in spec["values"]:
            if i + 1 >= len(args):
                raise ValueError(f"Option {token} needs a value.")
            value = args[i + 1]
            if not VALUE_PATTERNS[letters].match(value):
                raise ValueError(f"'{value}' is not a valid value for {token}.")
            i += 2
            continue
        bad = [c for c in letters if c not in spec["flags"]]
        if bad:
            raise ValueError(f"Option -{bad[0]} is not supported for {sk_cmd}.")
        i += 1
    return args, address


def build_command(sk_cmd, arguments, image_path):
    """Build the Sleuth Kit command line from the validated arguments.

    istat, fls and ils take the inode address *after* the image path
    (``istat [opts] image inode``), so a trailing address is moved there.
    """
    options, address = validate_arguments(sk_cmd, shlex.split(arguments or ""))
    cmd = [sk_cmd, *options, image_path]
    if address is not None:
        cmd.append(address)
    return cmd


def run(cmd):
    """Run a Sleuth Kit command. Returns (stdout, stderr, return_code); never raises."""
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
        return process.stdout, process.stderr, process.returncode
    except subprocess.TimeoutExpired:
        return "", f"Timed out after {COMMAND_TIMEOUT_SECONDS} seconds.", 124
    except OSError as e:  # Missing binary, unreadable image.
        return "", str(e), 127


# mmls rows: "002:  000:000   0000002048   0001026047   0001024000   NTFS / exFAT (0x07)"
_MMLS_ROW = re.compile(r"^\s*\d+:\s+(\S+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(.*)$")


def parse_partitions(mmls_output):
    """Return [(start_sector, description)] for allocated partitions in mmls output."""
    partitions = []
    for line in mmls_output.splitlines():
        match = _MMLS_ROW.match(line)
        if not match:
            continue
        slot, start, _end, length, description = match.groups()
        if slot == "Meta" or slot.startswith("-") or int(length) == 0:
            continue  # Partition table entries and unallocated gaps.
        if "extended" in description.lower():
            continue  # Container for logical partitions, has no filesystem itself.
        partitions.append((int(start), description.strip()))
    return partitions


def format_report(filename, cmd_display, output, error, return_code):
    """Format Sleuth Kit output into a readable report."""
    status = "SUCCESS" if return_code == 0 else "FAILED"
    report = [
        "=" * 65,
        "               TETRATRACE DISK ANALYSIS REPORT",
        "=" * 65,
        "",
        "1. ANALYSIS DETAILS",
        "-" * 65,
        f"Input File       : {filename}",
        "Analysis Engine  : The Sleuth Kit",
        f"Command          : {cmd_display}",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status           : {status}",
        f"Exit Code        : {return_code}",
        "",
        "2. ANALYSIS RESULTS",
        "-" * 65,
        output.strip() or "No output was generated.",
    ]
    if error.strip():
        report += ["", "3. WARNINGS / ERRORS", "-" * 65, error.strip()]
    report += ["", "=" * 65, "              END OF DISK ANALYSIS REPORT", "=" * 65]
    return "\n".join(report) + "\n"


def run_auto(image_path, filename):
    """mmls, then fsstat per partition. Returns (report_text, return_code, summary)."""
    mmls_out, mmls_err, mmls_code = run(["mmls", image_path])
    partitions = parse_partitions(mmls_out) if mmls_code == 0 else []

    sections = []
    failures = 0
    note = ""
    if partitions:
        sections.append(("Partition table (mmls)", "mmls", mmls_out, mmls_err, 0))
        for start, description in partitions:
            out, err, code = run(["fsstat", "-o", str(start), image_path])
            failures += code != 0
            sections.append((
                f"Partition at sector {start}: {description}",
                f"fsstat -o {start}", out, err, code,
            ))
        summary = f"{len(partitions)} partition(s), {len(partitions) - failures} with a readable filesystem"
    else:
        # No partition table: treat the image as a single filesystem.
        out, err, code = run(["fsstat", image_path])
        failures += code != 0
        note = "No partition table found; analysed the image as one filesystem."
        sections.append(("Filesystem (fsstat)", "fsstat", out, err, code))
        summary = "no partition table; filesystem " + ("readable" if code == 0 else "not readable")

    # Success if at least one filesystem could be read.
    return_code = 0 if failures < max(1, len(partitions)) else 1
    status = "SUCCESS" if return_code == 0 else "FAILED"
    lines = [
        "=" * 65,
        "               TETRATRACE DISK ANALYSIS REPORT",
        "=" * 65,
        "",
        "1. ANALYSIS DETAILS",
        "-" * 65,
        f"Input File       : {filename}",
        "Analysis Engine  : The Sleuth Kit",
        "Mode             : auto (mmls, then fsstat per partition)",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status           : {status}",
        f"Result           : {summary}",
    ]
    if note:
        lines.append(f"Note             : {note}")
    for number, (title, cmd, out, err, code) in enumerate(sections, start=2):
        lines += ["", f"{number}. {title}", "-" * 65, f"$ {cmd} {filename}",
                  f"Status: {'SUCCESS' if code == 0 else 'FAILED'} (exit code {code})", ""]
        lines.append(out.strip() or "No output was generated.")
        if err.strip():
            lines += ["", "Errors:", err.strip()]
    lines += ["", "=" * 65, "              END OF DISK ANALYSIS REPORT", "=" * 65]
    return "\n".join(lines) + "\n", return_code, summary


def task_report(sk_cmd, results):
    """Build the task summary the UI shows. results: [(filename, ok, detail)]."""
    failed = [name for name, ok, _ in results if not ok]
    report = Report(f"Disk analysis ({sk_cmd})")
    report.priority = Priority.INFO
    if not results:
        report.summary = "FAILED: no input files"
    elif failed:
        report.summary = f"FAILED: {len(failed)} of {len(results)} image(s) could not be analysed"
    else:
        report.summary = f"SUCCESS: {sk_cmd} on {len(results)} image(s)"
    section = report.add_section()
    for name, ok, detail in results:
        section.add_bullet(f"{'SUCCESS' if ok else 'FAILED'} {name}: {detail}")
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
    """Run Sleuth Kit on input files."""
    log_root.bind(workflow_id=workflow_id)
    logger.info(f"Starting {TASK_NAME} for workflow {workflow_id}")

    task_config = task_config or {}
    input_files = get_input_files(pipe_result, input_files or [])
    output_files = []

    sk_cmd = (task_config.get("command") or DEFAULT_COMMAND).strip()
    arguments = task_config.get("arguments") or ""
    # A bad configuration still produces a FAILED report for every input, so the
    # investigator sees why instead of a task with no output.
    config_error = None
    if sk_cmd not in ALLOWED_COMMANDS:
        config_error = (
            f"Unsupported Sleuth Kit command '{sk_cmd}'. "
            f"Allowed: {', '.join(ALLOWED_COMMANDS)}"
        )

    results = []
    for input_file in input_files:
        filename = input_file.get("display_name") or "Disk Image"
        image_path = input_file.get("path")
        output_file = create_output_file(
            output_path,
            display_name=f"{filename}-{sk_cmd if not config_error else 'disk'}",
            extension="txt",
            data_type="openrelik:file:text",
        )

        if config_error:
            text = format_report(filename, sk_cmd, "", config_error, 2)
            results.append((filename, False, config_error))
        elif sk_cmd == "auto":
            text, code, summary = run_auto(image_path, filename)
            results.append((filename, code == 0, summary))
        else:
            try:
                cmd = build_command(sk_cmd, arguments, image_path)
                cmd_display = shlex.join(cmd).replace(image_path, filename)
                output, error, return_code = run(cmd)
            except ValueError as e:  # Arguments rejected.
                cmd_display, output, error, return_code = f"{sk_cmd} {arguments}", "", str(e), 2
            text = format_report(filename, cmd_display, output, error, return_code)
            detail = "exit code 0" if return_code == 0 else (error.strip().splitlines() or ["failed"])[-1]
            results.append((filename, return_code == 0, detail))

        if not results[-1][1]:
            logger.error(f"{sk_cmd} failed for {filename}: {results[-1][2]}")
        with open(output_file.path, "w", encoding="utf-8") as fh:
            fh.write(text)
        output_files.append(output_file.to_dict())

    failures = sum(1 for _, ok, _ in results if not ok)
    logger.info(
        f"Finished {TASK_NAME} for workflow {workflow_id} "
        f"({len(results) - failures} succeeded, {failures} failed)"
    )

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command=f"{sk_cmd} {arguments}".strip(),
        meta={},
        task_report=task_report(sk_cmd, results),
    )
