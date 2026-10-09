import shlex
import subprocess
from datetime import datetime

from celery import signals
from celery.utils.log import get_task_logger

# API docs - https://openrelik.github.io/openrelik-worker-common/openrelik_worker_common/index.html
from openrelik_worker_common.file_utils import create_output_file
from openrelik_common.logging import Logger
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

# Task name used to register and route the task to the correct queue.
TASK_NAME = "tetratrace-worker-disk.tasks.analyze"

# Sleuth Kit commands this worker is allowed to run. Only these binaries can be
# executed, so the workflow configuration cannot be used to run arbitrary programs.
ALLOWED_COMMANDS = {
    "fsstat": "Filesystem details (type, layout, metadata ranges)",
    "fls": "List files and directories, including deleted entries",
    "mmls": "Partition table layout",
    "istat": "Metadata for one inode (set the inode number in Arguments)",
    "ils": "List inode (metadata) entries",
    "img_stat": "Image file format details",
}
DEFAULT_COMMAND = "fsstat"
COMMAND_TIMEOUT_SECONDS = 1800

# Task metadata for registration in the core system.
TASK_METADATA = {
    "display_name": "TetraTrace Disk Analysis",
    "description": "Analyse disk images with Sleuth Kit (fsstat, fls, mmls, istat, ils, img_stat).",
    # Configuration that will be rendered as a web form in the UI, and any data entered
    # by the user will be available to the task function when executing (task_config).
    "task_config": [
        {
            "name": "command",
            "label": "Sleuth Kit Command",
            "description": "Sleuth Kit command to run. Defaults to fsstat.",
            "type": "select",
            "items": list(ALLOWED_COMMANDS),
            "required": False,
        },
        {
            "name": "arguments",
            "label": "Arguments",
            "description": (
                "Optional extra arguments placed before the image path, e.g. "
                "'-r -p' for fls, '-o 2048' for a partition offset, or an inode "
                "number for istat (e.g. '2' or '-o 2048 12')."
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


def build_command(sk_cmd, arguments, image_path):
    """Build the Sleuth Kit command line.

    istat takes the inode *after* the image path (``istat [opts] image inode``), so
    a trailing bare number in the arguments is moved after the image for istat.
    """
    args = shlex.split(arguments or "")
    if sk_cmd == "istat":
        if not args or not args[-1].isdigit():
            raise ValueError("istat requires an inode number in Arguments, e.g. '2'.")
        inode = args.pop()
        return [sk_cmd, *args, image_path, inode]
    return [sk_cmd, *args, image_path]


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
    if sk_cmd not in ALLOWED_COMMANDS:
        raise ValueError(
            f"Unsupported Sleuth Kit command '{sk_cmd}'. "
            f"Allowed: {', '.join(ALLOWED_COMMANDS)}"
        )
    arguments = task_config.get("arguments") or ""

    failures = 0
    for input_file in input_files:
        filename = input_file.get("display_name") or "Disk Image"
        output_file = create_output_file(
            output_path,
            display_name=f"{filename}-{sk_cmd}",
            extension="txt",
            data_type="openrelik:file:text",
        )

        try:
            cmd = build_command(sk_cmd, arguments, input_file.get("path"))
            cmd_display = shlex.join(cmd).replace(input_file.get("path"), filename)
            logger.info(f"Running: {shlex.join(cmd)}")
            process = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                errors="replace",
                check=False,
                timeout=COMMAND_TIMEOUT_SECONDS,
            )
            output, error, return_code = process.stdout, process.stderr, process.returncode
        except Exception as e:  # Bad arguments, timeout, missing binary.
            logger.exception(f"Disk analysis failed for {filename}")
            cmd_display, output, error, return_code = sk_cmd, "", str(e), 1

        if return_code != 0:
            failures += 1
            logger.error(f"{sk_cmd} failed for {filename}: {error.strip()}")

        with open(output_file.path, "w", encoding="utf-8") as fh:
            fh.write(format_report(filename, cmd_display, output, error, return_code))
        output_files.append(output_file.to_dict())

    logger.info(
        f"Finished {TASK_NAME} for workflow {workflow_id} "
        f"({len(input_files) - failures} succeeded, {failures} failed)"
    )

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command=f"{sk_cmd} {arguments}".strip(),
        meta={},
    )
