"""Tests for the ready-made TetraTrace workflow templates."""

import json

from lib import tetratrace_templates as tt


def registered(*names):
    return [
        {
            "task_name": name,
            "queue_name": name.split(".")[0],
            "display_name": name.split(".")[0],
            "task_config": [
                {"name": "command", "type": "select", "items": ["auto", "fls"]},
                {"name": "filter", "type": "text"},
                {"name": "plugin", "type": "text"},
                {"name": "file_extensions", "type": "text"},
            ],
        }
        for name in names
    ]


BUILT_IN = registered(tt.DISK, tt.NETWORK, tt.MEMORY, tt.MALWARE, tt.IOC, tt.CLAMAV, tt.LOGS,
                      tt.EMAIL, tt.DOCUMENTS, tt.SURICATA, tt.METADATA)


def test_built_in_templates_seed_and_extras_are_skipped():
    results = {t.name: (spec, reason) for t, spec, reason in tt.seed(set(), BUILT_IN)}
    assert results["TetraTrace: Network triage"][1] == "created"
    assert results["TetraTrace: Disk deep dive (extras)"][0] is None
    assert tt.IMAGE_EXPORT in results["TetraTrace: Disk deep dive (extras)"][1]
    assert sum(1 for spec, reason in results.values() if reason == "created") == 6


def test_existing_templates_are_kept():
    results = list(tt.seed({"TetraTrace: Memory triage"}, BUILT_IN))
    memory = [r for r in results if r[0].name == "TetraTrace: Memory triage"][0]
    assert memory[1] is None and memory[2] == "already exists"


def test_spec_sets_config_values_and_placeholders():
    template = [t for t in tt.TEMPLATES if t.name == "TetraTrace: Network triage"][0]
    spec = tt.build_spec(template, BUILT_IN)
    tasks = spec["workflow"]["tasks"]
    assert len(tasks) == 6 and all(t["uuid"] == "PLACEHOLDER" for t in tasks)
    dns = [o for o in tasks[1]["task_config"] if o["name"] == "filter"][0]
    assert dns["value"] == "dns"
    assert tasks[1]["display_name"].endswith("DNS")
    json.dumps(spec)  # must serialise


def test_extras_template_chains_extraction_into_all_analysers():
    extras = BUILT_IN + registered(
        "openrelik-worker-extraction.tasks.extract_archive",
        tt.IMAGE_EXPORT,
        "openrelik-worker-hayabusa.tasks.csv_timeline",
        tt.HAYABUSA,
        tt.CAPA,
        tt.PLASO,
    )
    template = [t for t in tt.TEMPLATES if "deep dive" in t.name][0]
    spec = tt.build_spec(template, extras)
    extract = spec["workflow"]["tasks"][1]
    assert extract["task_name"] == tt.IMAGE_EXPORT  # exact name, not the first by prefix
    exts = [o for o in extract["task_config"] if o["name"] == "file_extensions"]
    assert not exts or "evtx" in exts[0]["value"]
    children = [c["task_name"] for c in extract["tasks"]]
    assert children[:2] == [tt.HAYABUSA, tt.CAPA]
    assert {tt.MALWARE, tt.CLAMAV, tt.DOCUMENTS, tt.EMAIL, tt.LOGS, tt.IOC, tt.METADATA} <= set(children)


def test_phishing_template_chains_attachment_scanners():
    template = [t for t in tt.TEMPLATES if t.name == "TetraTrace: Phishing email"][0]
    spec = tt.build_spec(template, BUILT_IN)
    email_step = spec["workflow"]["tasks"][0]
    assert email_step["task_name"] == tt.EMAIL
    assert [c["task_name"] for c in email_step["tasks"]] == [tt.MALWARE, tt.CLAMAV, tt.DOCUMENTS, tt.METADATA]


def test_metadata_with_sets_serialises():
    tasks = list(BUILT_IN)
    tasks[0] = dict(tasks[0])
    tasks[0]["input_types"] = {"disk", "image"}  # some upstream workers use sets
    results = {t.name: spec for t, spec, _ in tt.seed(set(), tasks)}
    spec = json.loads(results["TetraTrace: Disk image triage"])
    assert sorted(spec["workflow"]["tasks"][0]["input_types"]) == ["disk", "image"]


def test_every_template_includes_metadata():
    def walk(steps):
        for s in steps:
            yield s.task
            yield from walk(s.then)

    for template in tt.TEMPLATES:
        assert tt.METADATA in list(walk(template.steps)), template.name
