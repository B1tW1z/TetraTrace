# Copyright 2026 TetraTrace contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""Ready-made end-to-end workflow templates shipped with TetraTrace.

Each template is built from the tasks the running workers actually register, so
the task metadata and config forms match what the UI expects. Templates whose
workers are not running (e.g. the optional upstream workers started with
`./start.sh --extras`) are skipped and can be seeded later by running the seed
command again. Seeding is idempotent: an existing template with the same name is
left alone.
"""

import json
from dataclasses import dataclass, field

DISK = "tetratrace-worker-disk.tasks.analyze"
NETWORK = "tetratrace-worker-network.tasks.analyze"
MEMORY = "tetratrace-worker-memory.tasks.analyze"
MALWARE = "tetratrace-worker-malware.tasks.analyze"


@dataclass
class Step:
    """One task in a template. `task` is a full task name or a queue prefix
    (e.g. "openrelik-worker-hayabusa"); with a prefix the first registered task
    of that worker is used. Children run on this step's output files."""

    task: str
    config: dict = field(default_factory=dict)
    label: str | None = None
    then: list["Step"] = field(default_factory=list)


@dataclass
class Template:
    name: str
    description: str
    steps: list[Step]


TEMPLATES = [
    Template(
        name="TetraTrace: Disk image triage",
        description=(
            "Partition table and filesystem details for every partition, plus a YARA "
            "and PE scan across the whole image. Upload a raw or E01 disk image."
        ),
        steps=[
            Step(DISK, {"command": "auto"}, "Partitions and filesystems"),
            Step(MALWARE, {}, "YARA scan of the image"),
        ],
    ),
    Template(
        name="TetraTrace: Memory triage",
        description=(
            "Windows triage (system info, process tree, command lines, injected code, "
            "network connections) with a verdict, plus a YARA scan of raw memory for "
            "tool strings such as credential dumpers."
        ),
        steps=[
            Step(MEMORY, {"plugin": ""}, "Windows triage"),
            Step(MALWARE, {}, "YARA scan of memory"),
        ],
    ),
    Template(
        name="TetraTrace: Network triage",
        description=(
            "Full threat assessment of a capture, plus focused passes on DNS and on "
            "cleartext protocols (HTTP, FTP, Telnet)."
        ),
        steps=[
            Step(NETWORK, {}, "Full assessment"),
            Step(NETWORK, {"filter": "dns"}, "DNS"),
            Step(NETWORK, {"filter": "http || ftp || telnet"}, "Cleartext protocols"),
        ],
    ),
    Template(
        name="TetraTrace: Disk deep dive (extras)",
        description=(
            "End to end: extract artifacts from the image, then run Hayabusa on the "
            "event logs and the malware worker and capa on what was extracted, next to "
            "a Plaso super-timeline of the whole image. Needs ./start.sh --extras."
        ),
        steps=[
            Step(DISK, {"command": "auto"}, "Partitions and filesystems"),
            Step(
                "openrelik-worker-extraction",
                {},
                "Extract artifacts",
                then=[
                    Step("openrelik-worker-hayabusa", {}, "Event log detections"),
                    Step(MALWARE, {}, "YARA and PE checks"),
                    Step("openrelik-worker-capa", {}, "Capabilities (capa)"),
                ],
            ),
            Step("openrelik-worker-plaso", {}, "Super-timeline"),
        ],
    ),
]


class MissingWorker(Exception):
    pass


def _find_task(registered: list[dict], wanted: str) -> dict:
    exact = [t for t in registered if t.get("task_name") == wanted]
    if exact:
        return exact[0]
    by_prefix = sorted(
        (t for t in registered if t.get("task_name", "").startswith(wanted + ".")),
        key=lambda t: t["task_name"],
    )
    if by_prefix:
        return by_prefix[0]
    raise MissingWorker(wanted)


def _node(registered: list[dict], step: Step) -> dict:
    info = _find_task(registered, step.task)
    task_config = []
    for option in info.get("task_config", []) or []:
        option = dict(option)
        if option.get("name") in step.config:
            option["value"] = step.config[option["name"]]
        task_config.append(option)
    node = {
        **{k: v for k, v in info.items() if k != "task_config"},
        "type": "task",
        "uuid": "PLACEHOLDER",
        "task_config": task_config,
        "tasks": [_node(registered, child) for child in step.then],
    }
    if step.label:
        node["display_name"] = f"{info.get('display_name', info['task_name'])}: {step.label}"
    return node


def build_spec(template: Template, registered: list[dict]) -> dict:
    """The workflow spec for a template. Raises MissingWorker if a worker is not running."""
    return {
        "workflow": {
            "type": "chain",
            "isRoot": True,
            "uuid": "PLACEHOLDER",
            "tasks": [_node(registered, step) for step in template.steps],
        }
    }


def seed(existing_names: set[str], registered: list[dict]):
    """Yield (template, spec_json or None, reason) for every shipped template.

    spec_json is None when the template exists already or a worker is missing.
    """
    for template in TEMPLATES:
        if template.name in existing_names:
            yield template, None, "already exists"
            continue
        try:
            yield template, json.dumps(build_spec(template, registered)), "created"
        except MissingWorker as missing:
            yield template, None, f"skipped: worker {missing} is not running"
