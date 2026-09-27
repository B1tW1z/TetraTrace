import subprocess

from celery import signals
from celery.utils.log import get_task_logger

# API docs - https://openrelik.github.io/openrelik-worker-common/openrelik_worker_common/index.html
from openrelik_worker_common.file_utils import create_output_file
from openrelik_common.logging import Logger
from openrelik_worker_common.task_utils import create_task_result, get_input_files

from .app import celery

# Task name used to register and route the task to the correct queue.
TASK_NAME = "openrelik-worker-network.tasks.analyze"

# Task metadata for registration in the core system.
TASK_METADATA = {
    "display_name": "TetraTrace Network Analysis",
    "description": "Network analysis worker.",
    # Configuration that will be rendered as a web for in the UI, and any data entered
    # by the user will be available to the task function when executing (task_config).
    "task_config": [
        {
            "name": "filter",
            "label": "TShark Display Filter",
            "description": "Optional display filter (e.g., http or tcp.port==80)",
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


@celery.task(bind=True, name=TASK_NAME, metadata=TASK_METADATA)
def command(
    self,
    pipe_result: str = None,
    input_files: list = None,
    output_path: str = None,
    workflow_id: str = None,
    task_config: dict = None,
) -> str:
    """Run TShark on input files."""
    log_root.bind(workflow_id=workflow_id)
    logger.info(f"Starting {TASK_NAME} for workflow {workflow_id}")

    input_files = get_input_files(pipe_result, input_files or [])
    output_files = []
    
    display_filter = ""
    if task_config and task_config.get("filter"):
        display_filter = task_config.get("filter")

    for input_file in input_files:
        output_file = create_output_file(
            output_path,
            display_name=f"{input_file.get('display_name')}-analysis.txt",
            extension="txt",
            data_type="openrelik:file:text",
        )
        
        cmd = ["tshark", "-r", input_file.get("path")]
        if display_filter:
            cmd.extend(["-Y", display_filter])

        with open(output_file.path, "w") as fh:
            process = subprocess.Popen(
                cmd, stdout=fh, stderr=subprocess.PIPE, text=True, bufsize=1
            )
            process.wait()
            
        if process.stderr:
            logger.error(process.stderr.read())

        output_files.append(output_file.to_dict())

    logger.info(f"Finished {TASK_NAME} for workflow {workflow_id}")

    return create_task_result(
        output_files=output_files,
        workflow_id=workflow_id,
        command="tshark",
        meta={},
    )
