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
    outputs, summary = tasks.run_triage("/img", "mem", str(tmp_path))
    assert ran == ["windows.info.Info"] and len(outputs) == 1 and "stopped" in summary
