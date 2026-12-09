"""Tests for the network worker."""

from unittest import mock

from src import tasks

# Columns: frame, ip.src, ip.dst, tcp.dstport, udp.dstport, tcp.srcport, udp.srcport,
#          dns.flags.rcode, protocol, tcp.flags.syn, tcp.flags.ack, dns.qry.name


def _fields(rows):
    return "\n".join("|".join(r) for r in rows)


def _analyse(rows):
    with mock.patch.object(tasks, "run_tshark", side_effect=["STATS", _fields(rows)]):
        return tasks.analyse_pcap("/x.pcap")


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
