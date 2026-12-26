# TetraTrace — b1tw1z:3
import os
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


# --- Detailed filesystem report (auto mode) ----------------------------------------------
MAX_DELETED_LISTED = 300
MAX_DELETED_DETAILED = 25
MAX_FRAGMENT_CHECKS = 300
UNALLOC_SCAN_BYTES = 256 * 1024 * 1024
INTERESTING = re.compile(
    rb"(?:password|passwd|secret|token|api[_-]?key|BEGIN [A-Z ]*PRIVATE KEY|ssh-(?:rsa|ed25519)|"
    rb"https?://[\x21-\x7e]{4,200}|[\w.+-]{1,64}@[\w-]{1,63}(?:\.[\w-]{1,63})+|"
    rb"\b(?:\d{1,3}\.){3}\d{1,3}\b|\bcurl\b|\bwget\b|powershell|/bin/(?:ba)?sh)",
    re.I,
)
PRINTABLE = re.compile(rb"[\x20-\x7e\t]{8,}")


def _off(offset):
    return ["-o", str(offset)] if offset is not None else []


def parse_fsstat(text):
    """Key facts from fsstat output (works for ext, NTFS, FAT; missing keys are skipped)."""
    facts = {}
    for key in ("File System Type", "Volume Name", "Volume ID", "Volume Serial Number", "Last Written at",
                "Last Checked at", "Last Mounted at", "Last Mounted on", "Source OS", "Journal Inode",
                "Block Size", "Cluster Size", "Sector Size", "Free Blocks", "Free Inodes", "Inode Range",
                "Block Range", "Total Cluster Range", "Version", "OEM Name"):
        m = re.search(rf"^{re.escape(key)}:\s*(.*)$", text, re.M)
        if m and m.group(1).strip():
            facts[key] = m.group(1).strip()
    m = re.search(r"^(Unmounted properly|Unmounted Improperly)", text, re.M | re.I)
    if m:
        facts["Unmount state"] = m.group(1)
    m = re.search(r"Compat Features:\s*(.*)", text)
    if m:
        facts["Journal"] = "yes" if "Journal" in m.group(1) else "no"
    return facts


def _range_size(value):
    m = re.match(r"(\d+)\s*-\s*(\d+)", value or "")
    return int(m.group(2)) - int(m.group(1)) + 1 if m else None


def health_notes(facts):
    notes = []
    state = facts.get("Unmount state", "")
    if state.lower() == "unmounted improperly":
        notes.append("NOT cleanly unmounted (crash, power loss or live acquisition): journal replay may be pending")
    elif state:
        notes.append("Cleanly unmounted")
    if facts.get("Journal") == "yes":
        notes.append(f"Journaling enabled (journal inode {facts.get('Journal Inode', '?')})")
    elif facts.get("Journal") == "no":
        notes.append("No journal (older or minimal filesystem)")
    if facts.get("Last Checked at"):
        notes.append(f"Last checked by fsck: {facts['Last Checked at']}")
    if facts.get("Last Mounted at") in ("empty", None) and "Last Mounted on" not in facts:
        notes.append("Never recorded a mount point (freshly created or not mounted on a Linux system)")
    return notes


def deleted_entries(image_path, offset):
    out, err, code = run(["fls", "-r", "-d", "-p", *_off(offset), image_path])
    entries = []
    for line in out.splitlines():
        m = re.match(r"^(\S+)\s+\*\s+(\d+)(?:\([^)]*\))?(?:-\d+-\d+)?:\s*(.*)$", line)
        if m:
            entries.append((m.group(1), m.group(2), m.group(3)))
    return entries, code == 0


def allocated_counts(image_path, offset):
    out, _, code = run(["fls", "-r", "-u", "-p", *_off(offset), image_path])
    files = dirs = 0
    regular = []
    for line in out.splitlines():
        m = re.match(r"^(\S)/(\S)\s+(\d+)(?:-\d+-\d+)?:\s*(.*)$", line)
        if not m:
            continue
        if m.group(1) == "d":
            dirs += 1
        else:
            files += 1
            if m.group(1) == "r":
                regular.append((m.group(3), m.group(4)))
    return files, dirs, regular


def istat_blocks(text):
    """Block / cluster addresses from istat output (ext 'Direct Blocks', NTFS '$DATA' runs, FAT 'Sectors')."""
    blocks = []
    capture = False
    for line in text.splitlines():
        if re.match(r"^(Direct Blocks|Sectors):|^Type: \$DATA", line):
            capture = True
            continue
        if capture:
            if not line.strip() or re.match(r"^[A-Za-z]", line):
                capture = False
                continue
            # FAT istat pads the last cluster with 0s; address 0 is never file data.
            blocks += [int(x) for x in re.findall(r"\d+", line) if int(x) != 0]
    return blocks


def fragment_count(blocks):
    if not blocks:
        return 0
    return 1 + sum(1 for a, b in zip(blocks, blocks[1:]) if b != a + 1)


def fragmentation(image_path, offset, regular):
    fragmented, checked = [], 0
    for inode, path in regular[:MAX_FRAGMENT_CHECKS]:
        out, _, code = run(["istat", *_off(offset), image_path, inode])
        if code != 0:
            continue
        checked += 1
        pieces = fragment_count(istat_blocks(out))
        if pieces > 1:
            fragmented.append((pieces, inode, path))
    fragmented.sort(reverse=True)
    return fragmented, checked


def deleted_details(image_path, offset, entries):
    details = []
    for kind, inode, path in entries[:MAX_DELETED_DETAILED]:
        out, _, code = run(["istat", *_off(offset), image_path, inode])
        if code != 0:
            details.append(f"{path}  (inode {inode}: metadata not readable)")
            continue
        size = re.search(r"^size:\s*(\d+)", out, re.M | re.I)
        times = dict(re.findall(r"^(Accessed|File Modified|Inode Modified|File Created|Deleted|Written|Created):\s*(.+)$", out, re.M))
        state = re.search(r"^(Allocated|Not Allocated)", out, re.M)
        when = times.get("Deleted") or times.get("Inode Modified", "?")
        blocks = istat_blocks(out)
        details.append(
            f"{path}  inode {inode}  size {size.group(1) if size else '?'}  "
            f"{state.group(1) if state else ''}  changed/deleted {when}  "
            f"modified {times.get('File Modified', times.get('Written', '?'))}  "
            f"{'block pointers kept: content likely recoverable' if blocks else 'block pointers cleared'}"
        )
    return details


def unallocated(image_path, offset, block_size):
    """(unallocated block count, interesting strings found in unallocated space)."""
    out, _, code = run(["blkls", "-l", *_off(offset), image_path])
    count = sum(1 for line in out.splitlines() if re.match(r"^\d+\|", line))
    strings = []
    if code != 0:
        return None, strings
    try:
        process = subprocess.Popen(["blkls", *_off(offset), image_path], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        data = process.stdout.read(UNALLOC_SCAN_BYTES)
        process.kill()
        process.wait()
    except OSError:
        return count, strings
    seen = set()
    for match in PRINTABLE.finditer(data):
        text = match.group(0)
        if INTERESTING.search(text):
            value = text.decode("ascii", "replace").strip()[:200]
            if value not in seen:
                seen.add(value)
                strings.append(value)
        if len(strings) >= 60:
            break
    return count, strings


def filesystem_details(image_path, offset=None):
    """Full report for one filesystem. Returns (lines, short summary, ok)."""
    out, err, code = run(["fsstat", *_off(offset), image_path])
    if code != 0:
        return [f"Status: FAILED (exit code {code})", "", (err or out).strip() or "fsstat failed"], "filesystem not readable", False
    facts = parse_fsstat(out)
    block_size = int(re.sub(r"\D", "", facts.get("Block Size", facts.get("Cluster Size", "0"))) or 0)
    total_blocks = _range_size(facts.get("Block Range") or facts.get("Total Cluster Range"))
    total_inodes = _range_size(facts.get("Inode Range"))
    lines = ["Status: SUCCESS", "", "Filesystem", "~" * 24]
    lines += [f"  {k:<22} {v}" for k, v in facts.items() if k not in ("Unmount state", "Journal")]

    notes = health_notes(facts) or ["no health fields for this filesystem"]
    lines += ["", "Health", "~" * 24] + [f"  - {n}" for n in notes]

    files, dirs, regular = allocated_counts(image_path, offset)
    deleted, _ = deleted_entries(image_path, offset)
    unalloc_blocks, remnants = unallocated(image_path, offset, block_size)
    lines += ["", "Space and allocation", "~" * 24]
    if total_blocks:
        free = int(re.sub(r"\D", "", facts.get("Free Blocks", "")) or 0) if facts.get("Free Blocks") else None
        used = total_blocks - free if free is not None else None
        lines.append(f"  Blocks total           {total_blocks} x {block_size} bytes = {total_blocks * block_size / 1048576:.1f} MiB")
        if used is not None:
            lines.append(f"  Allocated              {used} blocks ({used / total_blocks:.1%})")
            lines.append(f"  Unallocated (free)     {free} blocks ({free / total_blocks:.1%}), {free * block_size / 1048576:.1f} MiB")
    if unalloc_blocks is not None:
        lines.append(f"  Unallocated per blkls  {unalloc_blocks} blocks")
    if total_inodes and facts.get("Free Inodes"):
        free_inodes = int(re.sub(r"\D", "", facts["Free Inodes"]))
        lines.append(f"  Inodes in use          {total_inodes - free_inodes} of {total_inodes}")
    lines.append(f"  Allocated files        {files} ({len(regular)} regular), directories {dirs}")

    lines += ["", f"Deleted entries ({len(deleted)})", "~" * 24]
    lines += [f"  {k} * {inode}: {path}" for k, inode, path in deleted[:MAX_DELETED_LISTED]] or ["  None found."]
    if len(deleted) > MAX_DELETED_LISTED:
        lines.append(f"  ... {len(deleted) - MAX_DELETED_LISTED} more")
    if deleted:
        lines += ["", f"Deleted file metadata (first {min(len(deleted), MAX_DELETED_DETAILED)})", "~" * 24]
        lines += [f"  {d}" for d in deleted_details(image_path, offset, deleted)]

    fragmented, checked = fragmentation(image_path, offset, regular)
    lines += ["", f"Fragmentation ({len(fragmented)} of {checked} checked files in more than one piece)", "~" * 24]
    lines += [f"  {pieces:>3} fragments  inode {inode}  {path}" for pieces, inode, path in fragmented[:50]] or ["  No fragmented files among those checked."]

    lines += ["", f"Remnants in unallocated space ({len(remnants)} interesting strings)", "~" * 24]
    lines += [f"  {s}" for s in remnants] or ["  Nothing that looks like credentials, keys, links or commands."]

    summary = (f"{facts.get('File System Type', '?')}, {files} files, {len(deleted)} deleted, "
               f"{len(fragmented)} fragmented, {len(remnants)} unallocated remnants, "
               f"{facts.get('Unmount state', 'unmount state n/a').lower()}")
    return lines, summary, True


def run_auto(image_path, filename):
    """Partition table, then a full filesystem report per partition.

    Returns (report_text, return_code, summary).
    """
    mmls_out, mmls_err, mmls_code = run(["mmls", image_path])
    partitions = parse_partitions(mmls_out) if mmls_code == 0 else []
    img_out, _, _ = run(["img_stat", image_path])
    image_type = re.search(r"Image Type:\s*(.*)", img_out)
    image_size = re.search(r"Size of data in bytes:\s*(\d+)", img_out)
    table = re.search(r"^(.*Partition (?:Table|Map))", mmls_out, re.M)

    sections, readable, summaries = [], 0, []
    targets = [(start, description) for start, description in partitions] or [(None, "whole image (no partition table)")]
    for start, description in targets:
        detail, summary, ok = filesystem_details(image_path, start)
        readable += ok
        title = f"Partition at sector {start}: {description}" if start is not None else "Filesystem in the whole image"
        sections.append((title, detail))
        summaries.append(summary)

    return_code = 0 if readable else 1
    status = "SUCCESS" if return_code == 0 else "FAILED"
    summary = (f"{len(partitions)} partition(s), {readable} readable" if partitions else
               ("no partition table; filesystem readable" if readable else "no partition table; filesystem not readable"))
    lines = [
        "=" * 65,
        "               TETRATRACE DISK ANALYSIS REPORT",
        "=" * 65,
        "",
        "1. ANALYSIS DETAILS",
        "-" * 65,
        f"Input File       : {filename}",
        "Analysis Engine  : The Sleuth Kit",
        "Mode             : auto (partitions, filesystems, deleted files, unallocated space,",
        "                   fragmentation and health)",
        f"Analysis Time    : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"Status           : {status}",
        f"Image Format     : {image_type.group(1).strip() if image_type else 'unknown'}",
        f"Image Size       : {(int(image_size.group(1)) if image_size else os.path.getsize(image_path)) / 1048576:.1f} MiB",
        f"Partition Table  : {table.group(1).strip() if table else 'none found'}",
        f"Result           : {summary}",
    ]
    if partitions:
        lines += ["", "2. PARTITION TABLE (mmls)", "-" * 65, mmls_out.strip()]
    for number, (title, detail) in enumerate(sections, start=3 if partitions else 2):
        lines += ["", f"{number}. {title}", "-" * 65] + detail
    lines += ["", "=" * 65, "              END OF DISK ANALYSIS REPORT", "=" * 65]
    return "\n".join(lines) + "\n", return_code, "; ".join(summaries) or summary


def task_report(sk_cmd, results):
    """Build the task summary the UI shows. results: [(filename, ok, detail)]."""
    failed = [name for name, ok, _ in results if not ok]
    report = Report(f"Disk analysis ({sk_cmd})")
    report.priority = Priority.INFO
    if not results:
        report.summary = "SUCCESS: nothing to analyse (no input files; an earlier step produced none)"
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
