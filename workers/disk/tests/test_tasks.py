"""Tests for the disk worker."""

import pytest

from src.tasks import ALLOWED_COMMANDS, build_command, command, format_report


def test_build_command_default():
    assert build_command("fsstat", "", "/img") == ["fsstat", "/img"]


def test_build_command_with_args():
    assert build_command("fls", "-r -o 2048", "/img") == ["fls", "-r", "-o", "2048", "/img"]


def test_build_command_istat_puts_inode_last():
    assert build_command("istat", "-o 2048 12", "/img") == ["istat", "-o", "2048", "/img", "12"]


def test_build_command_istat_requires_inode():
    with pytest.raises(ValueError):
        build_command("istat", "", "/img")


def test_rejects_unknown_command(tmp_path):
    with pytest.raises(ValueError):
        command.run(input_files=[], output_path=str(tmp_path), task_config={"command": "rm"})


def test_report_marks_failure():
    report = format_report("disk.img", "fsstat disk.img", "", "Cannot determine file system type", 1)
    assert "FAILED" in report and "Cannot determine" in report


def test_metadata_lists_allowed_commands():
    assert set(ALLOWED_COMMANDS) >= {"fsstat", "fls", "mmls", "istat"}
