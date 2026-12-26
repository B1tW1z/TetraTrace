# TetraTrace — b1tw1z:3
"""Tests for the network worker."""

from unittest import mock

from src import tasks

# Columns: frame, ip.src, ip.dst, tcp.dstport, udp.dstport, tcp.srcport, udp.srcport,
#          dns.flags.rcode, protocol, tcp.flags.syn, tcp.flags.ack, dns.qry.name


def _fields(rows):
    return "\n".join("|".join(r) for r in rows)


def _assess(rows, display_filter=""):
    lines = _fields(rows).splitlines()
    with mock.patch.object(tasks, "run_tshark", return_value="STATS") as stats, \
            mock.patch.object(tasks, "tshark_lines", return_value=iter(lines)) as fields:
        result = tasks.analyse_pcap("/x.pcap", display_filter)
    return result, stats.call_args[0][0], fields.call_args[0][0]


def _analyse(rows):
    return _assess(rows)[0]["report"]


def syn(i, src, dst, port):
    return [str(i), src, dst, str(port), "", "40000", "", "", "TCP", "True", "False", ""]


def test_detects_port_scan_and_cleartext():
    rows = [syn(i, "10.0.0.1", "10.0.0.2", 1000 + i) for i in range(12)]
    rows.append(["13", "10.0.0.1", "10.0.0.2", "21", "", "5555", "", "", "FTP", "False", "True", ""])
    rows.append(["14", "10.0.0.1", "10.0.0.2", "80", "", "5555", "", "", "HTTP", "False", "True", ""])
    report = _analyse(rows)
    assert "Possible Port Scanning" in report
    assert "10.0.0.1 contacted 12 distinct" in report
    assert "FTP Traffic Detected" in report
    assert "Unencrypted HTTP Traffic Detected" in report
    assert "Overall Risk Level: HIGH" in report
    assert "Packets analysed: 14" in report


def test_replies_are_not_a_port_scan():
    # A DNS server answering 12 different client ephemeral ports, and TCP SYN-ACKs
    # from a server, must not be reported as scans.
    rows = [[str(i), "10.0.0.53", "10.0.0.15", "", str(53000 + i), "", "53", "0", "DNS", "", "", "a.example"]
            for i in range(12)]
    rows += [[str(20 + i), "10.0.0.2", "10.0.0.1", str(40000 + i), "", "443", "", "", "TCP", "True", "True", ""]
             for i in range(12)]
    assert "Possible Port Scanning" not in _analyse(rows)


def test_nxdomain_attributed_to_client():
    rows = [[str(i), "10.0.0.53", "10.0.0.15", "", "53000", "", "53", "3", "DNS", "", "", f"x{i}.invalid"]
            for i in range(10)]
    report = _analyse(rows)
    assert "10.0.0.15 received 10 NXDOMAIN responses" in report
    assert "x0.invalid" in report


def test_clean_capture_is_low_risk():
    rows = [["1", "10.0.0.1", "10.0.0.2", "443", "", "5555", "", "", "TLS", "False", "True", ""]]
    assert "Overall Risk Level: LOW" in _analyse(rows)


def test_display_filter_reaches_statistics_and_fields():
    _, stats_cmd, fields_cmd = _assess([], display_filter="dns")
    assert "io,phs,dns" in stats_cmd and "conv,ip,dns" in stats_cmd
    assert "-Y" not in stats_cmd
    assert fields_cmd[fields_cmd.index("-Y") + 1] == "dns"


def test_report_states_success_and_risk_feeds_priority():
    rows = [syn(i, "10.0.0.1", "10.0.0.2", 1000 + i) for i in range(12)]
    assessment, _, _ = _assess(rows)
    assert "Status: SUCCESS" in assessment["report"]
    assert assessment["risk"] == "HIGH"
    summary = tasks.task_report([("a.pcap", assessment, None)])
    assert summary["priority"] >= 40
    assert summary["summary"].startswith("SUCCESS")


def test_unreadable_capture_writes_failed_report(tmp_path):
    import base64
    import json

    pcap = tmp_path / "bad.pcap"
    pcap.write_bytes(b"not a pcap")
    out = tmp_path / "out"
    out.mkdir()
    with mock.patch.object(tasks, "run_tshark", side_effect=RuntimeError("tshark: The file isn't a capture file")):
        result = json.loads(base64.b64decode(tasks.command.run(
            input_files=[{"path": str(pcap), "display_name": "bad.pcap", "uuid": "u"}],
            output_path=str(out),
        )))
    text = open(result["output_files"][0]["path"]).read()
    assert "Status: FAILED" in text and "isn't a capture file" in text
    assert result["task_report"]["summary"].startswith("FAILED")


def test_tshark_lines_streams_and_reports_errors():
    import sys

    ok = [sys.executable, "-c", "print('a'); print('b')"]
    assert list(tasks.tshark_lines(ok)) == ["a", "b"]
    bad = [sys.executable, "-c", "import sys; sys.stderr.write('boom'); sys.exit(2)"]
    try:
        list(tasks.tshark_lines(bad))
    except RuntimeError as e:
        assert "boom" in str(e)
    else:
        raise AssertionError("expected RuntimeError")
