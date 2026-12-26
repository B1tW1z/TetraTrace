"""Tests for the workflow PDF report."""

from datetime import datetime, timezone
from types import SimpleNamespace as NS

from lib import pdf_report


def make_workflow(tmp_path):
    report = tmp_path / "invoice.eml-email-analysis.txt"
    report.write_text("TETRATRACE EMAIL ANALYSIS REPORT\nAssessment       : LIKELY PHISHING\n" * 5)
    evidence = NS(display_name="invoice-phish.eml", filesize=19680, magic_mime="message/rfc822", data_type="file",
                  hash_md5="d41d8cd98f00b204e9800998ecf8427e", hash_sha1="da39a3ee5e6b4b0d3255bfef95601890afd80709",
                  hash_sha256="e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855")
    out = NS(display_name=report.name, filesize=report.stat().st_size, hash_sha256="ab" * 32, path=str(report))
    task = NS(id=1, display_name="TetraTrace Email Analysis", status_short="SUCCESS", runtime=1.2,
              error_exception=None, output_files=[out],
              task_report=NS(priority=80, summary="SUCCESS: 1 message(s), 1 suspicious",
                             markdown="# Email analysis\n\n- invoice-phish.eml: LIKELY PHISHING (URGENT – invoice)\n"))
    pending = NS(id=2, display_name="TetraTrace ClamAV Scan", status_short="PROGRESS", runtime=None,
                 error_exception=None, output_files=[], task_report=None)
    when = datetime(2026, 12, 26, 9, 30, tzinfo=timezone.utc)
    return NS(display_name="Phishing email: email", tasks=[task, pending], files=[evidence], template=None,
              created_at=when, updated_at=when, user=NS(username="admin"))


def test_builds_pdf(tmp_path):
    pdf = pdf_report.build_workflow_pdf(make_workflow(tmp_path), NS(display_name="Case 2026-114"),
                                        NS(username="admin"), "Asia/Kolkata")
    assert pdf.startswith(b"%PDF") and len(pdf) > 3000


def test_times_follow_the_zone():
    when = datetime(2026, 12, 26, 9, 30, tzinfo=timezone.utc)
    assert pdf_report.fmt_time(when, pdf_report.zone("Asia/Kolkata")).startswith("2026-12-26 15:00:00 IST")
    assert pdf_report.fmt_time(when, pdf_report.zone("Not/AZone")).endswith("UTC")


def test_levels_and_latin1():
    assert pdf_report.level(80)[0] == "CRITICAL" and pdf_report.level(40)[0] == "HIGH"
    assert pdf_report.level(None)[0] == "INFO"
    assert pdf_report.clean("café – \U0001F600") == "café ? ?"
