# TetraTrace — b1tw1z:3
"""Tests for the IOC extractor."""

import base64
import json

from src import tasks

SAMPLE = (
    "Beacon to hxxp://invoice-pay[.]top/gate.php from 10.0.0.5 to 185.220.101.4:443.\n"
    "Contact billing@invoice-pay.top. Dropped C:\\Users\\alice\\AppData\\Roaming\\svc.exe and set\n"
    "HKCU\\Software\\Microsoft\\Windows\\CurrentVersion\\Run\\svc. SHA256 "
    "e4a1c0d9b3f27a5e8c6d1f0a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a1b0c and md5 "
    "d41d8cd98f00b204e9800998ecf8427e. Pay 1BoatSLRHtKNngkdXEeobR76b53LETtpyT. Not domains: "
    "report.txt version 1.2.3 setup.exe\n"
)


def found(counts, kind):
    return {v for (k, v) in counts if k == kind}


def test_extracts_and_refangs():
    counts = __import__("collections").Counter()
    tasks.scan_text(SAMPLE, counts, include_private=False)
    assert "http://invoice-pay.top/gate.php" in found(counts, "url")
    assert "invoice-pay.top" in found(counts, "domain")
    assert found(counts, "ipv4") == {"185.220.101.4"}  # private 10.0.0.5 skipped
    assert "billing@invoice-pay.top" in found(counts, "email")
    assert len(found(counts, "sha256")) == 1 and len(found(counts, "md5")) == 1
    assert "1BoatSLRHtKNngkdXEeobR76b53LETtpyT" in found(counts, "bitcoin")
    assert any(p.endswith("svc.exe") for p in found(counts, "windows_path"))
    assert any(r.startswith("HKCU\\Software") for r in found(counts, "registry_key"))
    # File names and version strings are not domains.
    assert not {"report.txt", "setup.exe", "1.2.3"} & found(counts, "domain")


def test_private_ips_on_request():
    counts = __import__("collections").Counter()
    tasks.scan_text(SAMPLE, counts, include_private=True)
    assert "10.0.0.5" in found(counts, "ipv4")


def test_defang():
    assert tasks.defang("url", "http://a.b/c") == "hxxp://a[.]b/c"
    assert tasks.defang("ipv4", "1.2.3.4") == "1[.]2[.]3[.]4"
    assert tasks.defang("md5", "abc") == "abc"


def test_utf16_strings_in_binary(tmp_path):
    blob = tmp_path / "mem.bin"
    blob.write_bytes(b"\x00\x01junk" + "http://evil.example.com/x".encode("utf-16-le") + b"\xff" * 10)
    counts, scanned, sha = tasks.scan_file(str(blob))
    assert "http://evil.example.com/x" in found(counts, "url")
    assert scanned == blob.stat().st_size and len(sha) == 64


def test_task_writes_report_and_csv(tmp_path):
    src = tmp_path / "report.txt"
    src.write_text(SAMPLE)
    out = tmp_path / "out"
    out.mkdir()
    result = json.loads(base64.b64decode(tasks.extract.run(
        input_files=[{"path": str(src), "display_name": "report.txt", "uuid": "u"}],
        output_path=str(out),
    )))
    report_path, csv_path = [f["path"] for f in result["output_files"]]
    text = open(report_path).read()
    assert "Status           : SUCCESS" in text
    assert "hxxp://invoice-pay[.]top/gate[.]php" in text
    assert "type,value,defanged,count" in open(csv_path).read()
    assert result["task_report"]["summary"].startswith("SUCCESS:")
    assert result["task_report"]["priority"] == 10  # LOW: network indicators present


def test_hashlookup_marks_known_files():
    class Response:
        def __init__(self, body):
            self.body = body

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return self.body

    def opener(url, timeout):
        if url.endswith("aa" * 32):
            return Response(b'{"FileName": "notepad.exe"}')
        raise OSError("404")

    assert tasks.hashlookup(["aa" * 32, "bb" * 32], opener=opener) == {
        "aa" * 32: "notepad.exe",
        "bb" * 32: None,
    }


def test_dns_names_on_the_wire():
    data = b"\x12\x34" + b"\x0binvoice-pay\x03top\x00" + b"\x01\x00"
    assert list(tasks.dns_wire_names(data)) == ["invoice-pay.top"]


def test_code_identifiers_are_not_domains():
    assert not tasks.plausible_domain("net.webclient")
    assert tasks.plausible_domain("x0.invalid")


def test_times_and_person_names_are_not_iocs():
    counts = __import__("collections").Counter()
    tasks.scan_text("Dec 26 01:58:33 host sshd: alice.nguyen logged in; see fe80::1 and 2001:db8::5", counts, True)
    assert "01:58:33" not in found(counts, "ipv6")
    assert "alice.nguyen" not in found(counts, "domain")
    assert "2001:db8::5" in found(counts, "ipv6")
