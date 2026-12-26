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
            ],
        }
        for name in names
    ]


BUILT_IN = registered(tt.DISK, tt.NETWORK, tt.MEMORY, tt.MALWARE)


def test_built_in_templates_seed_and_extras_are_skipped():
    results = {t.name: (spec, reason) for t, spec, reason in tt.seed(set(), BUILT_IN)}
    assert results["TetraTrace: Network triage"][1] == "created"
    assert results["TetraTrace: Disk deep dive (extras)"][0] is None
    assert "openrelik-worker-extraction" in results["TetraTrace: Disk deep dive (extras)"][1]


def test_existing_templates_are_kept():
    results = list(tt.seed({"TetraTrace: Memory triage"}, BUILT_IN))
    memory = [r for r in results if r[0].name == "TetraTrace: Memory triage"][0]
    assert memory[1] is None and memory[2] == "already exists"


def test_spec_sets_config_values_and_placeholders():
    template = [t for t in tt.TEMPLATES if t.name == "TetraTrace: Network triage"][0]
    spec = tt.build_spec(template, BUILT_IN)
    tasks = spec["workflow"]["tasks"]
    assert len(tasks) == 3 and all(t["uuid"] == "PLACEHOLDER" for t in tasks)
    dns = [o for o in tasks[1]["task_config"] if o["name"] == "filter"][0]
    assert dns["value"] == "dns"
    assert tasks[1]["display_name"].endswith("DNS")
    json.dumps(spec)  # must serialise


def test_extras_template_chains_children_by_worker_prefix():
    extras = BUILT_IN + registered(
        "openrelik-worker-extraction.tasks.extract",
        "openrelik-worker-hayabusa.tasks.csv_timeline",
        "openrelik-worker-hayabusa.tasks.html_report",
        "openrelik-worker-capa.tasks.capa",
        "openrelik-worker-plaso.tasks.log2timeline",
    )
    template = [t for t in tt.TEMPLATES if "deep dive" in t.name][0]
    spec = tt.build_spec(template, extras)
    extract = spec["workflow"]["tasks"][1]
    assert extract["task_name"] == "openrelik-worker-extraction.tasks.extract"
    assert [c["task_name"] for c in extract["tasks"]] == [
        "openrelik-worker-hayabusa.tasks.csv_timeline",
        tt.MALWARE,
        "openrelik-worker-capa.tasks.capa",
    ]
