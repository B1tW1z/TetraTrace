# TetraTrace — b1tw1z:3
"""Tests for the email analysis worker."""

import base64
import json
from email.message import EmailMessage

from src import tasks
from src.tasks import Priority


def phish():
    msg = EmailMessage()
    msg["From"] = '"billing@microsoft.com" <billing@micros0ft-support.top>'
    msg["Reply-To"] = "payments@freemail.example"
    msg["Return-Path"] = "<bounce@mailer.example>"
    msg["To"] = "alice@corp.example"
    msg["Subject"] = "URGENT: invoice overdue"
    msg["Date"] = "Fri, 26 Dec 2026 09:14:00 +0000"
    msg["Message-ID"] = "<1@micros0ft-support.top>"
    msg["Received"] = "from mail.micros0ft-support.top (mail.micros0ft-support.top [203.0.113.50]) by mx.corp.example"
    msg["Authentication-Results"] = "mx.corp.example; spf=fail smtp.mailfrom=micros0ft-support.top; dkim=none; dmarc=fail"
    msg.set_content("Pay immediately at http://203.0.113.50/pay")
    msg.add_alternative('<p>Open <a href="http://invoice-pay.top/gate.php">https://portal.microsoft.com</a></p>', subtype="html")
    msg.add_attachment(b"MZ fake", maintype="application", subtype="octet-stream", filename="invoice.pdf.exe")
    return msg


def benign():
    msg = EmailMessage()
    msg["From"] = "Team Lead <lead@corp.example>"
    msg["To"] = "alice@corp.example"
    msg["Subject"] = "Lunch on Friday"
    msg["Date"] = "Fri, 26 Dec 2026 09:14:00 +0000"
    msg["Authentication-Results"] = "mx.corp.example; spf=pass; dkim=pass; dmarc=pass"
    msg.set_content("Shall we try the new place? Menu: https://corp.example/menu")
    return msg


def test_phishing_signals():
    summary, findings, links, attachments, hops = tasks.analyse(phish())
    titles = {t for _, t, _ in findings}
    assert {"SPF fail", "DMARC fail", "Reply-To goes to a different domain",
            "Display name claims another domain", "Link text shows a different site than it opens",
            "Link to a bare IP address", "Attachment with a double extension"} <= titles
    assert summary["SPF / DKIM / DMARC"] == "fail / none / fail"
    assert attachments[0]["name"] == "invoice.pdf.exe"
    assert hops[0][1] == "203.0.113.50"
    assert tasks.message_priority(findings) == Priority.CRITICAL


def test_benign_mail_has_no_red_flags():
    _, findings, links, attachments, _ = tasks.analyse(benign())
    assert findings == [] and attachments == []
    assert links == [("https://corp.example/menu", "")]
    assert tasks.message_priority(findings) == Priority.INFO


def test_task_extracts_attachments_and_skips_non_email(tmp_path):
    eml = tmp_path / "invoice.eml"
    eml.write_bytes(bytes(phish()))
    other = tmp_path / "notes.txt"
    other.write_text("just some notes\n")
    out = tmp_path / "out"
    out.mkdir()
    result = json.loads(base64.b64decode(tasks.analyze.run(
        input_files=[{"path": str(eml), "display_name": "invoice.eml", "uuid": "a"},
                     {"path": str(other), "display_name": "notes.txt", "uuid": "b"}],
        output_path=str(out),
    )))
    # Only the attachment is passed on; the report is a task file.
    assert [f["display_name"] for f in result["output_files"]] == ["invoice.pdf.exe"]
    assert [f["display_name"] for f in result["task_files"]] == ["invoice.eml-email-analysis.txt"]
    assert open(result["output_files"][0]["path"], "rb").read() == b"MZ fake"
    text = open(result["task_files"][0]["path"]).read()
    assert "Assessment       : LIKELY PHISHING" in text and "hxxp://invoice-pay.top" in text
    assert result["task_report"]["priority"] >= 40
    assert "notes.txt" in result["task_report"]["content"]


def test_no_input_files_is_not_a_failure():
    # A chained step whose earlier step produced nothing has nothing to analyse; that is not a failure.
    report = tasks.task_report([])
    get = (lambda k: report[k]) if isinstance(report, dict) else (lambda k: getattr(report, k))
    assert get("summary").startswith("SUCCESS: nothing to analyse")
    assert get("priority") == tasks.Priority.INFO
