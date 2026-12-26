# TetraTrace — b1tw1z:3
"""Tests for the metadata (ExifTool) worker. ExifTool is mocked; fixtures mimic its JSON."""

import base64
import json
import subprocess
from datetime import datetime, timezone

from src import tasks
from src.tasks import Priority

DOCX = {
    "SourceFile": "/data/a.docx",
    "File:FileType": "DOCX", "File:FileTypeExtension": "docx", "File:MIMEType": "application/vnd.openxml",
    "XML:Creator": "Alice Nguyen", "XML:LastModifiedBy": "attacker", "XML:Company": "Contoso",
    "XML:Application": "Microsoft Office Word", "XML:CreateDate": "2026:12:20 09:00:00Z",
    "XML:ModifyDate": "2026:12:19 08:00:00Z", "XML:Template": "http://198.51.100.9/t.dotm",
    "XML:Pages": 3,
}
FAKE_PDF = {"SourceFile": "/data/invoice.pdf", "File:FileType": "Win32 EXE", "File:FileTypeExtension": "exe",
            "EXE:CompanyName": "Totally Legit Ltd", "EXE:TimeStamp": "2026:11:20 10:00:00+00:00"}
PHOTO = {"SourceFile": "/data/IMG_0001.jpg", "File:FileType": "JPEG", "File:FileTypeExtension": "jpg",
         "IFD0:Make": "Canon", "IFD0:Model": "EOS 80D", "ExifIFD:DateTimeOriginal": "2026:08:01 14:22:10",
         "Composite:GPSLatitude": 12.971599, "Composite:GPSLongitude": 77.594566,
         "ExifIFD:CreateDate": "2099:01:01 00:00:00"}
NOW = datetime(2026, 12, 26, tzinfo=timezone.utc)


def test_type_mismatch_executable_is_high():
    found = tasks.anomalies("invoice.pdf", tasks.flatten(FAKE_PDF), NOW)
    assert ("HIGH", "Named .pdf but the content is EXE (executable)") in found
    assert tasks.file_priority(found) == Priority.HIGH


def test_same_family_extensions_are_not_mismatches():
    rec = {"File:FileTypeExtension": "jpg"}
    assert tasks.anomalies("photo.jpeg", tasks.flatten(rec), NOW) == []
    assert tasks.anomalies("report.docm", tasks.flatten({"File:FileTypeExtension": "docx"}), NOW) == []


def test_document_anomalies_and_people():
    found = tasks.anomalies("a.docx", tasks.flatten(DOCX), NOW)
    texts = [t for _, t in found]
    assert any(t.startswith("Modified (2026-12-19 08:00) before created") for t in texts)
    assert any(t.startswith("Template points outside the file") for t in texts)
    people = tasks.pick(tasks.flatten(DOCX), tasks.PEOPLE)
    assert ("Creator", "XML", "Alice Nguyen") in people and ("LastModifiedBy", "XML", "attacker") in people


def test_photo_gps_device_and_future_date():
    items = tasks.flatten(PHOTO)
    found = tasks.anomalies("IMG_0001.jpg", items, NOW)
    assert ("LOW", "Contains GPS location") in found
    assert any(s == "MEDIUM" and "future" in t for s, t in found)
    text = "\n".join(tasks.format_file("IMG_0001.jpg", PHOTO, found))
    assert "Canon" in text and "EOS 80D" in text and "openstreetmap[.]org/?mlat=12.971599" in text


def test_task_writes_report_json_and_summary(tmp_path, monkeypatch):
    paths = []
    for name in ("a.docx", "invoice.pdf", "IMG_0001.jpg"):
        p = tmp_path / name
        p.write_bytes(b"x")
        paths.append(str(p))
    records = [dict(DOCX, SourceFile=paths[0]), dict(FAKE_PDF, SourceFile=paths[1]), dict(PHOTO, SourceFile=paths[2])]

    def fake_run(cmd, **kw):
        if "-ver" in cmd:
            return subprocess.CompletedProcess(cmd, 0, "13.10\n", "")
        return subprocess.CompletedProcess(cmd, 0, json.dumps(records), "")

    monkeypatch.setattr(tasks.subprocess, "run", fake_run)
    out = tmp_path / "out"
    out.mkdir()
    result = json.loads(base64.b64decode(tasks.extract.run(
        input_files=[{"path": p, "display_name": p.rsplit("/", 1)[-1], "uuid": str(i)} for i, p in enumerate(paths)],
        output_path=str(out))))
    names = [f["display_name"] for f in result["output_files"]]
    assert names == ["metadata-report.txt", "metadata.json"]
    text = open(result["output_files"][0]["path"]).read()
    assert "Status           : SUCCESS" in text and "Alice Nguyen" in text
    assert result["task_report"]["priority"] >= 40
    assert result["task_report"]["summary"].startswith("SUCCESS: 3 file(s), 2 with author/software info, 1 with GPS")


def test_exiftool_failure_gives_failed_report(tmp_path, monkeypatch):
    p = tmp_path / "x.bin"
    p.write_bytes(b"x")
    monkeypatch.setattr(tasks.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "boom"))
    out = tmp_path / "out"
    out.mkdir()
    result = json.loads(base64.b64decode(tasks.extract.run(
        input_files=[{"path": str(p), "display_name": "x.bin", "uuid": "1"}], output_path=str(out))))
    assert "Status           : FAILED" in open(result["output_files"][0]["path"]).read()
    assert result["task_report"]["summary"].startswith("FAILED")


def test_office_pdf_written_by_a_script_library():
    rec = {"PDF:Creator": "Microsoft Word for Microsoft 365", "PDF:Producer": "PyPDF2 1.26.0", "File:FileTypeExtension": "pdf"}
    found = tasks.anomalies("invoice.pdf", tasks.flatten(rec), NOW)
    assert any(s == "MEDIUM" and "written by PyPDF2" in t for s, t in found)


def test_text_and_zip_container_false_positives_are_gone():
    assert tasks.anomalies("mail.eml", tasks.flatten({"File:FileTypeExtension": "txt"}), NOW) == []
    assert tasks.anomalies("run.ps1", tasks.flatten({"File:FileTypeExtension": "txt"}), NOW) == []
    assert tasks.anomalies("report.docx", tasks.flatten({"File:FileTypeExtension": "zip"}), NOW) == []
    assert tasks.anomalies("auth.log", tasks.flatten({"ExifTool:Error": "Unknown file type"}), NOW) == []
    # Still caught: text content pretending to be an executable or a PDF.
    assert tasks.anomalies("eicar.com", tasks.flatten({"File:FileTypeExtension": "txt"}), NOW)[0][0] == "MEDIUM"
