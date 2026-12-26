# TetraTrace — b1tw1z:3
"""Tests for the memory worker."""

from unittest import mock

import pytest

from src import tasks

PLUGINS = ["windows.info.Info", "windows.pslist.PsList", "windows.pstree.PsTree", "linux.pslist.PsList"]


@pytest.fixture(autouse=True)
def fake_plugins():
    with mock.patch.object(tasks, "available_plugins", return_value=PLUGINS):
        yield


def test_exact_name_unchanged():
    assert tasks.resolve_plugin("windows.info.Info") == "windows.info.Info"


def test_case_insensitive_name():
    # The original bug: 'windows.info.info' produced an empty report.
    assert tasks.resolve_plugin("windows.info.info") == "windows.info.Info"


def test_module_only_name():
    assert tasks.resolve_plugin("windows.pslist") == "windows.pslist.PsList"


def test_unknown_plugin_suggests():
    with pytest.raises(ValueError, match="windows.pslist.PsList"):
        tasks.resolve_plugin("pslist")


def test_report_includes_errors():
    report = tasks.format_report("mem.raw", "windows.info.Info", "", "Unsatisfied requirement", 1)
    assert "FAILED" in report and "Unsatisfied requirement" in report


# --- Triage -------------------------------------------------------------------
# Sample lines copied from real Volatility 3 output on the Windows XP test image.

INFO_OUT = (
    "Volatility 3 Framework 2.28.2\n\nVariable\tValue\n\n"
    "Kernel Base\t0x804d7000\nIs64Bit\tFalse\nNTBuildLab\t2600.xpsp.080413-2111\n"
    "CSDVersion\t3\nKeNumberProcessors\t1\nSystemTime\t2012-07-22 02:45:08+00:00\n"
    "NtMajorVersion\t5\nNtMinorVersion\t1\n"
)
PSTREE_OUT = (
    "PID\tPPID\tImageFileName\tOffset(V)\tThreads\n\n"
    "4\t0\tSystem\t0x823c89c8\t53\n"
    "* 368\t4\tsmss.exe\t0x822f1020\t3\n"
    "1484\t1464\texplorer.exe\t0x821dea70\t17\n"
    "* 1640\t1484\treader_sl.exe\t0x81e7bda0\t5\n"
)
MALFIND_OUT = (
    "PID\tProcess\tStart VPN\tEnd VPN\tTag\tProtection\tCommitCharge\tPrivateMemory\tFile output\tNotes\tHexdump\tDisasm\n\n"
    "608\twinlogon.exe\t0x13410000\t0x13413fff\tVadS\tPAGE_EXECUTE_READWRITE\t4\t1\tDisabled\tN/A\t\n"
    "00 00 00 00 ................\n"
    "1484\texplorer.exe\t0x1460000\t0x1480fff\tVadS\tPAGE_EXECUTE_READWRITE\t33\t1\tDisabled\tMZ header\t\n"
    "4d 5a 90 00 MZ..............\n"
    "1640\treader_sl.exe\t0x3d0000\t0x3f0fff\tVadS\tPAGE_EXECUTE_READWRITE\t33\t1\tDisabled\tMZ header\t\n"
)


def test_blank_or_keyword_means_triage():
    assert tasks.parse_plugin_list("") == ([], True)
    assert tasks.parse_plugin_list(None) == ([], True)
    assert tasks.parse_plugin_list(" Triage ") == ([], True)


def test_plugin_list_resolves_each_name():
    plugins, triage = tasks.parse_plugin_list("windows.info.info, windows.pslist")
    assert not triage
    assert plugins == ["windows.info.Info", "windows.pslist.PsList"]


def test_parse_info_and_processes():
    info = tasks.parse_info(INFO_OUT)
    assert info["NtMajorVersion"] == "5" and info["SystemTime"].startswith("2012-07-22")
    assert tasks.parse_processes(PSTREE_OUT) == [
        (4, "System"), (368, "smss.exe"), (1484, "explorer.exe"), (1640, "reader_sl.exe"),
    ]


def test_parse_malfind_separates_mz_hits():
    hits = tasks.parse_malfind(MALFIND_OUT)
    assert hits[(1484, "explorer.exe")] == {"regions": 1, "mz": 1}
    assert hits[(1640, "reader_sl.exe")]["mz"] == 1
    assert hits[(608, "winlogon.exe")] == {"regions": 1, "mz": 0}


def test_triage_summary():
    results = {
        "windows.info.Info": (INFO_OUT, "", 0),
        "windows.pstree.PsTree": (PSTREE_OUT, "", 0),
        "windows.malfind.Malfind": (MALFIND_OUT, "", 0),
    }
    summary = tasks.format_triage_summary("mem.vmem", tasks.parse_info(INFO_OUT), results)
    assert "Windows XP Service Pack 3 (32-bit)" in summary
    assert "4 processes found" in summary
    assert "LIKELY CODE INJECTION" in summary
    assert "PID 1640" in summary and "reader_sl.exe" in summary
    assert "VERDICT: SUSPICIOUS" in summary
    # winlogon has RWX memory without an MZ header: listed, but not as injection.
    injection_block = summary.split("Other RWX regions")[0]
    assert "winlogon.exe" not in injection_block


def test_netscan_only_on_vista_and_later(tmp_path, monkeypatch):
    ran = []

    def fake_run(image, plugin, args=()):
        ran.append(plugin)
        return (INFO_OUT if plugin == "windows.info.Info" else "", "", 0)

    monkeypatch.setattr(tasks, "run_volatility", fake_run)
    monkeypatch.setattr(tasks, "write_report", lambda *a: {"path": "x"})
    tasks.run_triage("/img", "mem", str(tmp_path))
    assert "windows.netscan.NetScan" not in ran  # XP (NtMajorVersion 5)
    assert ran[0] == "windows.info.Info" and "windows.malfind.Malfind" in ran

    ran.clear()
    vista = INFO_OUT.replace("NtMajorVersion\t5", "NtMajorVersion\t10")
    monkeypatch.setattr(tasks, "run_volatility",
                        lambda i, p, a=(): (ran.append(p) or (vista if p == "windows.info.Info" else "", "", 0)))
    tasks.run_triage("/img", "mem", str(tmp_path))
    assert "windows.netscan.NetScan" in ran


def test_triage_stops_if_not_windows(tmp_path, monkeypatch):
    ran = []
    monkeypatch.setattr(tasks, "run_volatility",
                        lambda i, p, a=(): (ran.append(p) or ("", "Unsatisfied requirement", 1)))
    monkeypatch.setattr(tasks, "write_report", lambda *a: {"path": "x"})
    outputs, summary, assessment = tasks.run_triage("/img", "mem", str(tmp_path))
    # Summary plus the windows.info report, so the failure is visible.
    assert ran == ["windows.info.Info"] and len(outputs) == 2 and "stopped" in summary
    assert assessment["status"] == "FAILED"


def test_plugin_args_refuse_paths():
    assert tasks.validate_plugin_args("--pid 1234 --dump") == ["--pid", "1234", "--dump"]
    for bad in ["--yara-file /etc/passwd", "--output-dir=../x", "/usr/share/openrelik/data/x"]:
        with pytest.raises(ValueError):
            tasks.validate_plugin_args(bad)


def test_malfind_failure_gives_incomplete_verdict():
    results = {
        "windows.info.Info": (INFO_OUT, "", 0),
        "windows.malfind.Malfind": ("", "Symbol table not found", 1),
    }
    summary = tasks.format_triage_summary("mem.vmem", tasks.parse_info(INFO_OUT), results)
    assert "Status           : PARTIAL" in summary
    assert "VERDICT: INCOMPLETE" in summary


def test_task_report_priority_follows_injection():
    results = {
        "windows.info.Info": (INFO_OUT, "", 0),
        "windows.malfind.Malfind": (MALFIND_OUT, "", 0),
    }
    report = tasks.task_report([("mem.vmem", tasks.triage_assessment(results))])
    assert report["priority"] >= 40
    assert report["summary"].startswith("SUCCESS: likely code injection")


def test_task_report_explains_low_priority_for_rwx_only_regions():
    # A clean image (no MZ in RWX memory) still has RWX regions; the report is LOW
    # and must say why instead of showing a bare LOW next to "no injected code".
    clean = "\n".join(line for line in MALFIND_OUT.splitlines() if "MZ" not in line) + "\n"
    results = {
        "windows.info.Info": (INFO_OUT, "", 0),
        "windows.malfind.Malfind": (clean, "", 0),
    }
    report = tasks.task_report([("mem.vmem", tasks.triage_assessment(results))])
    assert report["priority"] == tasks.Priority.LOW
    assert report["summary"].endswith("no injected code found")
    assert "1 process(es) with other RWX memory" in report["content"]
    assert "PID 608 winlogon.exe" in report["content"]


def test_bad_plugin_writes_failed_report(tmp_path, monkeypatch):
    import base64
    import json

    monkeypatch.setattr(tasks, "available_plugins", lambda: ["windows.info.Info"])
    monkeypatch.setattr(tasks, "run_volatility", lambda *a: pytest.fail("must not run"))
    image = tmp_path / "mem.raw"
    image.write_bytes(b"\0")
    out = tmp_path / "out"
    out.mkdir()
    result = json.loads(base64.b64decode(tasks.command.run(
        input_files=[{"path": str(image), "display_name": "mem.raw", "uuid": "u"}],
        output_path=str(out),
        task_config={"plugin": "windows.nope.Nope"},
    )))
    text = open(result["output_files"][0]["path"]).read()
    assert "FAILED" in text and "Unknown Volatility 3 plugin" in text
    assert result["task_report"]["summary"].startswith("FAILED")
