# TetraTrace — b1tw1z:3
"""Tests for the disk worker."""

import base64
import json

import pytest

from src import tasks
from src.tasks import (
    ALLOWED_COMMANDS,
    build_command,
    command,
    format_report,
    parse_partitions,
)

FSSTAT_NTFS = """FILE SYSTEM INFORMATION
File System Type: NTFS
Volume Serial Number: 1A2B3C4D
Cluster Size: 4096
Total Cluster Range: 0 - 1023
"""

MMLS_OUTPUT = """DOS Partition Table
Offset Sector: 0
Units are in 512-byte sectors

      Slot      Start        End          Length       Description
000:  Meta      0000000000   0000000000   0000000001   Primary Table (#0)
001:  -------   0000000000   0000002047   0000002048   Unallocated
002:  000:000   0000002048   0001026047   0001024000   NTFS / exFAT (0x07)
003:  000:001   0001026048   0002097151   0001071104   Linux (0x83)
004:  000:002   0002097152   0004194303   0002097152   DOS Extended (0x05)
"""


def decode(result):
    return json.loads(base64.b64decode(result))


def test_build_command_default():
    assert build_command("fsstat", "", "/img") == ["fsstat", "/img"]


def test_build_command_with_args():
    assert build_command("fls", "-r -o 2048", "/img") == ["fls", "-r", "-o", "2048", "/img"]


def test_build_command_combined_flags():
    assert build_command("fls", "-rp", "/img") == ["fls", "-rp", "/img"]


def test_build_command_istat_puts_inode_last():
    assert build_command("istat", "-o 2048 12", "/img") == ["istat", "-o", "2048", "/img", "12"]


def test_build_command_istat_accepts_ntfs_address():
    assert build_command("istat", "12-128-1", "/img") == ["istat", "/img", "12-128-1"]


def test_build_command_istat_requires_inode():
    with pytest.raises(ValueError):
        build_command("istat", "", "/img")


@pytest.mark.parametrize(
    "cmd,arguments",
    [
        ("fls", "/usr/share/openrelik/data/other-case/disk.img"),  # extra image path
        ("fls", "-r ../../postgresql"),
        ("fsstat", "-o /etc/passwd"),  # value must be a number
        ("mmls", "-x"),  # unknown option
        ("fsstat", "-o"),  # missing value
        ("img_stat", "12"),  # no address for img_stat
    ],
)
def test_build_command_rejects_unsafe_arguments(cmd, arguments):
    with pytest.raises(ValueError):
        build_command(cmd, arguments, "/img")


def test_parse_partitions_skips_meta_unallocated_and_extended():
    assert parse_partitions(MMLS_OUTPUT) == [
        (2048, "NTFS / exFAT (0x07)"),
        (1026048, "Linux (0x83)"),
    ]


def test_report_marks_failure():
    report = format_report("disk.img", "fsstat disk.img", "", "Cannot determine file system type", 1)
    assert "FAILED" in report and "Cannot determine" in report


def test_metadata_lists_allowed_commands():
    assert set(ALLOWED_COMMANDS) >= {"auto", "fsstat", "fls", "mmls", "istat"}


def _input(tmp_path):
    image = tmp_path / "disk.img"
    image.write_bytes(b"\0" * 512)
    out = tmp_path / "out"
    out.mkdir()
    return [{"path": str(image), "display_name": "disk.img", "uuid": "u1"}], str(out)


def test_unknown_command_writes_failed_report(tmp_path):
    files, out = _input(tmp_path)
    result = decode(command.run(input_files=files, output_path=out, task_config={"command": "rm"}))
    assert result["task_report"]["summary"].startswith("FAILED")
    text = open(result["output_files"][0]["path"]).read()
    assert "FAILED" in text and "Unsupported Sleuth Kit command 'rm'" in text


def test_rejected_arguments_write_failed_report(tmp_path, monkeypatch):
    files, out = _input(tmp_path)
    monkeypatch.setattr(tasks, "run", lambda cmd: pytest.fail("must not run"))
    result = decode(command.run(
        input_files=files, output_path=out,
        task_config={"command": "fls", "arguments": "/etc/shadow"},
    ))
    assert result["task_report"]["summary"].startswith("FAILED")
    assert "not an option" in open(result["output_files"][0]["path"]).read()


def test_auto_mode_runs_fsstat_per_partition(tmp_path, monkeypatch):
    files, out = _input(tmp_path)
    calls = []

    def fake_run(cmd):
        calls.append(cmd)
        if cmd[0] == "mmls":
            return MMLS_OUTPUT, "", 0
        if cmd[0] == "fsstat":
            if cmd[2] == "2048":
                return FSSTAT_NTFS, "", 0
            return "", "Cannot determine file system type", 1
        if cmd[0] == "fls" and "-d" in cmd:
            return "r/r * 64-128-1:\tUsers/alice/secret.docx\n", "", 0
        return "", "", 0

    monkeypatch.setattr(tasks, "run", fake_run)
    result = decode(command.run(input_files=files, output_path=out, task_config={}))
    fsstat_calls = [c[:3] for c in calls if c[0] == "fsstat"]
    assert fsstat_calls == [["fsstat", "-o", "2048"], ["fsstat", "-o", "1026048"]]
    assert result["task_report"]["summary"] == "SUCCESS: auto on 1 image(s)"
    text = open(result["output_files"][0]["path"]).read()
    assert "2 partition(s), 1 readable" in text
    assert "File System Type       NTFS" in text
    assert "Deleted entries (1)" in text and "Users/alice/secret.docx" in text
    assert "Partition at sector 1026048: Linux (0x83)" in text and "Status: FAILED" in text


def test_auto_mode_without_partition_table_reads_image_directly(tmp_path, monkeypatch):
    files, out = _input(tmp_path)
    responses = {"mmls": ("", "Cannot determine partition type", 1), "fsstat": ("File System Type: Ext4\nUnmounted Improperly\n", "", 0)}
    monkeypatch.setattr(tasks, "run", lambda cmd: responses.get(cmd[0], ("", "", 0)))
    result = decode(command.run(input_files=files, output_path=out, task_config={"command": "auto"}))
    text = open(result["output_files"][0]["path"]).read()
    assert "Filesystem in the whole image" in text and "Ext4" in text
    assert "NOT cleanly unmounted" in text
    assert result["task_report"]["summary"].startswith("SUCCESS")


def test_fragment_count_and_istat_blocks():
    istat = "Direct Blocks:\n100 101 102 200 201\n300\n\nIndirect Blocks:\n5\n"
    blocks = tasks.istat_blocks(istat)
    assert blocks == [100, 101, 102, 200, 201, 300]
    assert tasks.fragment_count(blocks) == 3
    assert tasks.fragment_count([]) == 0


def test_health_notes():
    facts = tasks.parse_fsstat("Unmounted Improperly\nCompat Features: Journal, Dir Index\nJournal Inode: 8\nLast Checked at: x\n")
    notes = tasks.health_notes(facts)
    assert notes[0].startswith("NOT cleanly unmounted")
    assert "Journaling enabled (journal inode 8)" in notes


def test_fat_zero_padding_is_not_a_fragment():
    istat = "Sectors:\n2100 2101 2102 2103 0 0 0 0\n"
    assert tasks.fragment_count(tasks.istat_blocks(istat)) == 1
