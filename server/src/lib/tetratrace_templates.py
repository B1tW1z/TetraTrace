# TetraTrace — b1tw1z:3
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


IOC = "tetratrace-worker-ioc.tasks.extract"
CLAMAV = "tetratrace-worker-clamav.tasks.scan"
LOGS = "tetratrace-worker-logs.tasks.analyze"
EMAIL = "tetratrace-worker-email.tasks.analyze"
DOCUMENTS = "tetratrace-worker-documents.tasks.analyze"
SURICATA = "tetratrace-worker-suricata.tasks.analyze"
METADATA = "tetratrace-worker-metadata.tasks.extract"
IMAGE_EXPORT = "openrelik-worker-extraction.tasks.image_export"
HAYABUSA = "openrelik-worker-hayabusa.tasks.html_report"
CAPA = "openrelik-worker-capa.tasks.capa"
PLASO = "openrelik-worker-plaso.tasks.log2timeline"
APPCOMPATCACHE = "openrelik-worker-eztools.tasks.appcompatcacheparser"
LECMD = "openrelik-worker-eztools.tasks.lecmd"
RBCMD = "openrelik-worker-eztools.tasks.rbcmd"
STRINGS = "openrelik-worker-strings.tasks.strings"
FLOSS = "openrelik-worker-floss.tasks.floss"
BULK_EXTRACTOR = "openrelik-worker-bulkextractor.tasks.bulkextractor"

# File types worth pulling out of a disk image for the analysers below.
INTERESTING_EXTENSIONS = (
    "evtx,log,exe,dll,ps1,bat,cmd,vbs,js,hta,lnk,doc,docm,docx,xls,xlsm,xlsx,ppt,pptm,pdf,rtf,eml,msg"
)


def _file_analysers(label_prefix=""):
    """The TetraTrace analysers that each pick the files they understand."""
    return [
        Step(MALWARE, {}, f"{label_prefix}YARA and PE checks"),
        Step(CLAMAV, {}, f"{label_prefix}ClamAV"),
        Step(DOCUMENTS, {}, f"{label_prefix}Office and PDF"),
        Step(EMAIL, {}, f"{label_prefix}Email"),
        Step(LOGS, {}, f"{label_prefix}Logs"),
        Step(IOC, {}, f"{label_prefix}IOCs"),
        Step(METADATA, {}, f"{label_prefix}Metadata (ExifTool)"),
    ]


TEMPLATES = [
    Template(
        name="TetraTrace: Disk image triage",
        description=(
            "Partitions, filesystems, deleted files, unallocated space and health for every "
            "partition, plus YARA, ClamAV and IOC scans across the whole image."
        ),
        steps=[
            Step(DISK, {"command": "auto"}, "Partitions and filesystems"),
            Step(MALWARE, {}, "YARA scan of the image"),
            Step(CLAMAV, {}, "ClamAV scan of the image"),
            Step(IOC, {}, "IOCs in the image"),
            Step(METADATA, {}, "Image metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Memory triage",
        description=(
            "Windows triage (system info, process tree, command lines, injected code, "
            "network connections) with a verdict, plus YARA and IOC scans of raw memory."
        ),
        steps=[
            Step(MEMORY, {"plugin": ""}, "Windows triage"),
            Step(MALWARE, {}, "YARA scan of memory"),
            Step(IOC, {}, "IOCs in memory"),
            Step(METADATA, {}, "Image metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Network triage",
        description=(
            "TShark threat assessment with DNS and cleartext passes, Suricata IDS alerts with "
            "the ET Open rules, and the IOCs in the capture."
        ),
        steps=[
            Step(NETWORK, {}, "Full assessment"),
            Step(NETWORK, {"filter": "dns"}, "DNS"),
            Step(NETWORK, {"filter": "http || ftp || telnet"}, "Cleartext protocols"),
            Step(SURICATA, {}, "IDS alerts"),
            Step(IOC, {}, "IOCs"),
            Step(METADATA, {}, "Capture metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Phishing email",
        description=(
            "Sender authentication, spoofing, links and attachments of .eml/.msg files; the "
            "attachments are then scanned by YARA, ClamAV and the document analyser."
        ),
        steps=[
            Step(
                EMAIL,
                {},
                "Headers, links, attachments",
                then=[
                    Step(MALWARE, {}, "Attachments: YARA and PE"),
                    Step(CLAMAV, {}, "Attachments: ClamAV"),
                    Step(DOCUMENTS, {}, "Attachments: Office and PDF"),
                    Step(METADATA, {}, "Attachments: metadata (ExifTool)"),
                ],
            ),
            Step(IOC, {}, "IOCs in the message"),
            Step(METADATA, {}, "Message metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Suspicious document",
        description="Macros, DDE, PDF actions, plus YARA, ClamAV and IOCs for Office files and PDFs.",
        steps=[
            Step(DOCUMENTS, {}, "Office and PDF"),
            Step(MALWARE, {}, "YARA and PE"),
            Step(CLAMAV, {}, "ClamAV"),
            Step(IOC, {}, "IOCs"),
            Step(METADATA, {}, "Authors, dates, software (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Log review",
        description=(
            "Linux auth/syslog, Windows EVTX and web access logs: brute force, logins after "
            "failures, new accounts, privilege use, services, log clearing, web attacks; plus IOCs."
        ),
        steps=[
            Step(LOGS, {}, "Log rules"),
            Step(IOC, {}, "IOCs"),
            Step(METADATA, {}, "File metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Disk deep dive (extras)",
        description=(
            "End to end: extract logs, executables, documents and email from the image, run every "
            "TetraTrace analyser plus Hayabusa and capa on them, and build a Plaso super-timeline "
            "of the whole image. Needs the upstream workers (default ./start.sh)."
        ),
        steps=[
            Step(DISK, {"command": "auto"}, "Partitions and filesystems"),
            Step(
                IMAGE_EXPORT,
                {"file_extensions": INTERESTING_EXTENSIONS},
                "Extract artifacts",
                then=[Step(HAYABUSA, {}, "Event log detections"), Step(CAPA, {}, "Capabilities (capa)")]
                + _file_analysers("Extracted: "),
            ),
            Step(PLASO, {}, "Super-timeline"),
        ],
    ),
    Template(
        name="TetraTrace: Windows artefacts with EZ Tools (extras)",
        description=(
            "Pulls the SYSTEM hive, shortcut (.lnk) files and Recycle Bin metadata out of a "
            "Windows disk image and parses them with Eric Zimmerman's tools: AppCompatCacheParser "
            "(Shimcache), LECmd and RBCmd, each to CSV. Needs the upstream workers (default "
            "./start.sh)."
        ),
        steps=[
            Step(
                IMAGE_EXPORT,
                {"filenames": "SYSTEM"},
                "SYSTEM hive",
                then=[Step(APPCOMPATCACHE, {"output_format": "csv"}, "Shimcache (AppCompatCache)")],
            ),
            Step(
                IMAGE_EXPORT,
                {"file_extensions": "lnk"},
                "Shortcut files",
                then=[Step(LECMD, {"output_format": "csv"}, "Shortcuts (LECmd)")],
            ),
            Step(
                IMAGE_EXPORT,
                {"artifacts": ["WindowsRecycleBinMetadata"]},
                "Recycle Bin metadata",
                then=[Step(RBCMD, {"output_format": "csv"}, "Deleted files (RBCmd)")],
            ),
            Step(METADATA, {}, "Image metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: Strings and FLOSS (extras)",
        description=(
            "For executables and other binaries: plain strings, FLOSS (including stack and "
            "decoded strings), capa capabilities, YARA and PE checks, and the IOCs in the file. "
            "Needs the upstream workers (default ./start.sh)."
        ),
        steps=[
            Step(STRINGS, {}, "ASCII and UTF-16 strings"),
            Step(FLOSS, {}, "Obfuscated strings (FLOSS)"),
            Step(CAPA, {}, "Capabilities (capa)"),
            Step(MALWARE, {}, "YARA and PE"),
            Step(IOC, {}, "IOCs"),
            Step(METADATA, {}, "File metadata (ExifTool)"),
        ],
    ),
    Template(
        name="TetraTrace: bulk_extractor (extras)",
        description=(
            "Carves e-mail addresses, URLs, domains, credit card numbers, network packets and "
            "more out of a disk or memory image with bulk_extractor, ignoring the file system, "
            "then runs the IOC extractor over the feature files. Needs the upstream workers "
            "(default ./start.sh)."
        ),
        steps=[
            Step(
                BULK_EXTRACTOR,
                {},
                "Feature carving",
                then=[Step(IOC, {}, "IOCs in the features")],
            ),
            Step(METADATA, {}, "Image metadata (ExifTool)"),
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


def _json_default(value):
    """Worker metadata can hold sets or tuples (e.g. allowed file types)."""
    if isinstance(value, (set, frozenset, tuple)):
        return sorted(value, key=str) if isinstance(value, (set, frozenset)) else list(value)
    return str(value)


def seed(existing_names: set[str], registered: list[dict]):
    """Yield (template, spec_json or None, reason) for every shipped template.

    spec_json is None when the template exists already or a worker is missing.
    """
    for template in TEMPLATES:
        if template.name in existing_names:
            yield template, None, "already exists"
            continue
        try:
            yield template, json.dumps(build_spec(template, registered), default=_json_default), "created"
        except MissingWorker as missing:
            yield template, None, f"skipped: worker {missing} is not running"
