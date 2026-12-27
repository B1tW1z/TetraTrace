# TetraTrace — b1tw1z:3
# Copyright 2026 TetraTrace contributors
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     https://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
"""PDF report for one workflow run: what was analysed, what was found, with hashes.

Sections: overall verdict, case and workflow details, evidence with hashes, every
task with status, runtime, priority and summary, each task's findings, the files
it produced (with hashes), and an appendix with the full text reports.
"""

import io
import os
import re
from datetime import datetime, timezone
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    KeepTogether,
    PageBreak,
    Paragraph,
    Preformatted,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

INK = colors.HexColor("#111315")
MUTED = colors.HexColor("#55575b")
LINE = colors.HexColor("#dadad7")
PANEL = colors.HexColor("#f5f5f3")
YELLOW = colors.HexColor("#ffd400")
LEVELS = [  # (minimum priority, label, colour)
    (80, "CRITICAL", colors.HexColor("#8b0a1f")),
    (40, "HIGH", colors.HexColor("#c8102e")),
    (20, "MEDIUM", colors.HexColor("#b86e00")),
    (10, "LOW", colors.HexColor("#3d5a80")),
    (0, "INFO", colors.HexColor("#1f7a4a")),
]
MAX_APPENDIX_LINES = 400
MAX_APPENDIX_FILES = 40
TEXT_EXTENSIONS = (".txt", ".csv", ".log", ".md", ".json")


def level(priority):
    for minimum, label, colour in LEVELS:
        if (priority or 0) >= minimum:
            return label, colour
    return "INFO", LEVELS[-1][2]


def zone(tz_name):
    try:
        return ZoneInfo(tz_name or "UTC")
    except (ZoneInfoNotFoundError, ValueError):
        return timezone.utc


def fmt_time(value, tz):
    if not value:
        return "-"
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value)
        except ValueError:
            return value
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    local = value.astimezone(tz)
    return local.strftime("%Y-%m-%d %H:%M:%S ") + (local.tzname() or "")


def clean(text):
    """Text safe for the built-in PDF fonts (Latin-1) and for Paragraph markup."""
    text = str(text if text is not None else "")
    text = text.replace("\t", "    ")
    text = text.encode("latin-1", "replace").decode("latin-1")
    return text


def para(text, style):
    return Paragraph(escape(clean(text)), style)


def human_size(size):
    if size is None:
        return "-"
    for unit in ("B", "KiB", "MiB", "GiB"):
        if size < 1024 or unit == "GiB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024


def markdown_lines(markdown):
    """Task report markdown as simple (indent, text) lines."""
    for line in (markdown or "").splitlines():
        stripped = line.rstrip()
        if not stripped.strip():
            continue
        indent = (len(stripped) - len(stripped.lstrip())) // 2
        text = re.sub(r"^\s*([-*]|\d+\.)\s+", "", stripped)
        text = re.sub(r"^#+\s*", "", text)
        text = text.replace("**", "").replace("`", "")
        yield indent, text


def styles():
    base = getSampleStyleSheet()
    s = {
        "title": ParagraphStyle("title", parent=base["Title"], fontName="Helvetica-Bold", fontSize=20,
                                leading=24, textColor=INK, alignment=TA_LEFT, spaceAfter=2),
        "subtitle": ParagraphStyle("subtitle", parent=base["Normal"], fontSize=10, textColor=MUTED, leading=13),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName="Helvetica-Bold", fontSize=13,
                             textColor=INK, spaceBefore=10, spaceAfter=4),
        "h3": ParagraphStyle("h3", parent=base["Heading3"], fontName="Helvetica-Bold", fontSize=10.5,
                             textColor=INK, spaceBefore=8, spaceAfter=2),
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=9, leading=12, textColor=INK),
        "small": ParagraphStyle("small", parent=base["Normal"], fontSize=7.5, leading=9.5, textColor=INK),
        "muted": ParagraphStyle("muted", parent=base["Normal"], fontSize=8, leading=10, textColor=MUTED),
        "mono": ParagraphStyle("mono", parent=base["Code"], fontName="Courier", fontSize=6.8, leading=8.2,
                               textColor=INK),
        "cellmono": ParagraphStyle("cellmono", parent=base["Normal"], fontName="Courier", fontSize=6.5,
                                   leading=8, textColor=INK),
    }
    return s


def table(rows, widths, header=True):
    t = Table(rows, colWidths=widths, repeatRows=1 if header else 0)
    commands = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.25, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]
    if header:
        commands += [("BACKGROUND", (0, 0), (-1, 0), PANEL), ("LINEBELOW", (0, 0), (-1, 0), 0.8, INK)]
    t.setStyle(TableStyle(commands))
    return t


def read_text(path, max_lines):
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            lines = []
            for n, line in enumerate(fh):
                if n >= max_lines:
                    lines.append(f"... truncated after {max_lines} lines; download the file for the rest ...")
                    break
                lines.append(line.rstrip("\n")[:180])
        return "\n".join(lines)
    except OSError:
        return None


def build_workflow_pdf(workflow, folder, user, tz_name="UTC", case_name=None):
    """Return the PDF bytes for a workflow (a datastores.sql.models.workflow.Workflow)."""
    tz = zone(tz_name)
    s = styles()
    out = io.BytesIO()
    generated = datetime.now(timezone.utc)
    width = A4[0] - 30 * mm

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFillColor(YELLOW)
        canvas.rect(15 * mm, A4[1] - 12 * mm, 6 * mm, 6 * mm, stroke=0, fill=1)
        canvas.setFillColor(INK)
        canvas.setFont("Helvetica-Bold", 9)
        canvas.drawString(23 * mm, A4[1] - 10.8 * mm, "TetraTrace")
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        canvas.drawRightString(A4[0] - 15 * mm, A4[1] - 10.8 * mm, clean(workflow.display_name)[:90])
        canvas.drawString(15 * mm, 9 * mm, f"Generated {fmt_time(generated, tz)} by {clean(user.username)}")
        canvas.drawRightString(A4[0] - 15 * mm, 9 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(out, pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=18 * mm, bottomMargin=16 * mm,
                            title=f"TetraTrace report: {workflow.display_name}", author="TetraTrace")
    story = []

    # TetraTrace QA pass B: attempts a retry replaced are left out, a step with no input it
    # can read is "not applicable" (not failed), and a cancelled task is not "running".
    from lib.case_tools import task_outcome
    from lib.task_control import current_tasks

    try:
        current = current_tasks(workflow)
    except Exception:
        current = list(workflow.tasks or [])
    tasks = sorted(current, key=lambda t: t.id or 0)
    priorities = [t.task_report.priority for t in tasks if t.task_report and t.task_report.priority is not None]
    overall, overall_colour = level(max(priorities, default=0))
    outcomes = {id(t): task_outcome(t) for t in tasks}
    failed = [t for t in tasks if outcomes[id(t)] == "failed"]
    running = [t for t in tasks if outcomes[id(t)] == "running"]

    story += [
        Paragraph("Analysis report", s["title"]),
        para(f"{workflow.display_name}  |  case: {case_name or (folder.display_name if folder else '-')}", s["subtitle"]),
        Spacer(1, 6),
    ]
    verdict = Table([[Paragraph(f"<b>{overall}</b>", ParagraphStyle("v", fontName="Helvetica-Bold", fontSize=12,
                                                                     textColor=colors.white)),
                      para(f"Highest priority found across {len(tasks)} task(s). "
                           f"{len(failed)} task(s) failed, {len(running)} not finished. "
                           "Findings are leads for an investigator to confirm, not verdicts on their own.",
                           s["body"])]],
                    colWidths=[28 * mm, width - 28 * mm])
    verdict.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, 0), overall_colour),
        ("BACKGROUND", (1, 0), (1, 0), PANEL),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    story += [verdict, Spacer(1, 8)]

    details = [
        ("Case", case_name or (folder.display_name if folder else "-")),
        ("Workflow folder", folder.display_name if folder else "-"),
        ("Workflow", workflow.display_name),
        ("Template", workflow.template.display_name if getattr(workflow, "template", None) else "-"),
        ("Created", fmt_time(workflow.created_at, tz)),
        ("Last updated", fmt_time(workflow.updated_at, tz)),
        ("Owner", workflow.user.username if getattr(workflow, "user", None) else "-"),
        ("Report time zone", getattr(tz, "key", "UTC")),
        ("Generated", f"{fmt_time(generated, tz)} by {user.username}"),
    ]
    story += [Paragraph("Case and workflow", s["h2"]),
              table([[para(k, s["muted"]), para(v, s["body"])] for k, v in details], [38 * mm, width - 38 * mm],
                    header=False)]

    story.append(Paragraph("Evidence analysed", s["h2"]))
    rows = [[para(h, s["small"]) for h in ("File", "Size / type", "Hashes")]]
    for f in workflow.files or []:
        hashes = "\n".join(x for x in (f"MD5    {f.hash_md5 or 'pending'}", f"SHA1   {f.hash_sha1 or 'pending'}",
                                       f"SHA256 {f.hash_sha256 or 'pending'}"))
        rows.append([para(f.display_name, s["small"]),
                     para(f"{human_size(f.filesize)}\n{f.magic_mime or f.data_type or ''}", s["small"]),
                     Preformatted(clean(hashes), s["cellmono"])])
    if len(rows) == 1:
        rows.append([para("No input files recorded.", s["muted"]), "", ""])
    story.append(table(rows, [45 * mm, 30 * mm, width - 75 * mm]))

    story.append(Paragraph("Tasks", s["h2"]))
    rows = [[para(h, s["small"]) for h in ("Task", "Status", "Runtime", "Priority", "Summary")]]
    for t in tasks:
        label, colour = level(t.task_report.priority if t.task_report else 0)
        rows.append([
            para(t.display_name or "-", s["small"]),
            para({"not_applicable": "NOT APPLICABLE", "cancelled": "CANCELLED"}.get(outcomes[id(t)], t.status_short or "PENDING"), s["small"]),
            para(f"{t.runtime:.1f} s" if t.runtime else "-", s["small"]),
            Paragraph(f'<font color="{colour.hexval()}"><b>{label}</b></font>', s["small"]) if t.task_report
            else para("-", s["small"]),
            para(t.task_report.summary if t.task_report else (t.error_exception or "-"), s["small"]),
        ])
    story.append(table(rows, [44 * mm, 18 * mm, 15 * mm, 16 * mm, width - 93 * mm]))

    story.append(PageBreak())
    story.append(Paragraph("Findings per task", s["h2"]))
    appendix = []
    for n, t in enumerate(tasks, 1):
        label, colour = level(t.task_report.priority if t.task_report else 0)
        block = [Paragraph(f'{n}. {escape(clean(t.display_name or "-"))} '
                           f'<font color="{colour.hexval()}">[{label}]</font>', s["h3"])]
        if t.task_report and t.task_report.markdown:
            for indent, text in markdown_lines(t.task_report.markdown):
                block.append(Paragraph(("&nbsp;" * 4 * indent) + "&bull; " + escape(clean(text)), s["body"]))
        elif t.error_exception:
            block.append(para(f"Error: {t.error_exception}", s["body"]))
        else:
            block.append(para("No summary from this worker; see its output files.", s["muted"]))
        outputs = list(t.output_files or [])
        if outputs:
            rows = [[para(h, s["small"]) for h in ("Output file", "Size", "SHA256")]]
            for f in outputs:
                rows.append([para(f.display_name, s["small"]), para(human_size(f.filesize), s["small"]),
                             Preformatted(clean(f.hash_sha256 or "pending"), s["cellmono"])])
                if (f.display_name or "").lower().endswith(TEXT_EXTENSIONS) and len(appendix) < MAX_APPENDIX_FILES:
                    appendix.append((t, f))
            block += [Spacer(1, 3), table(rows, [70 * mm, 18 * mm, width - 88 * mm])]
        story += [KeepTogether(block[:3])] + block[3:] + [Spacer(1, 6)]

    if appendix:
        story += [PageBreak(), Paragraph("Appendix: full reports", s["h2"]),
                  para(f"Text output of each task (first {MAX_APPENDIX_LINES} lines each).", s["muted"])]
        for t, f in appendix:
            path = getattr(f, "path", None)
            text = read_text(path, MAX_APPENDIX_LINES) if path and os.path.exists(path) else None
            if text is None:
                continue
            story += [Paragraph(f"{escape(clean(f.display_name))} "
                                f'<font color="{MUTED.hexval()}">({escape(clean(t.display_name or ""))})</font>', s["h3"]),
                      Preformatted(clean(text), s["mono"])]

    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return out.getvalue()
