"""PDF, DOCX and PPTX reports from narrative blocks, charts and a dataset summary."""

import io
from dataclasses import dataclass
from typing import Any
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")

from docx import Document
from docx.shared import Inches
from matplotlib.figure import Figure
from pptx import Presentation
from pptx.util import Inches as SlideInches
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Flowable, Image, Paragraph, SimpleDocTemplate, Spacer, Table

COBALT = "#0047AB"
MAX_COLUMNS = 60


@dataclass
class Section:
    heading: str
    narrative: str
    points: list[dict[str, Any]]  # chart data with "x" and "y"; may be empty


@dataclass
class Report:
    title: str
    rows: int
    columns: list[tuple[str, str, int]]  # name, type, missing
    sections: list[Section]


def _chart_png(points: list[dict[str, Any]]) -> io.BytesIO:
    figure = Figure(figsize=(6.4, 3.4), dpi=150)
    axes = figure.subplots()
    labels = [str(p["x"])[:18] for p in points[:30]]
    axes.bar(range(len(labels)), [p["y"] or 0 for p in points[:30]], color=COBALT)
    axes.set_xticks(range(len(labels)), labels, rotation=45, ha="right", fontsize=7)
    axes.spines[["top", "right"]].set_visible(False)
    figure.tight_layout()
    buffer = io.BytesIO()
    figure.savefig(buffer, format="png")
    buffer.seek(0)
    return buffer


def _table(report: Report) -> list[list[str]]:
    rows = [[n[:40], t, str(m)] for n, t, m in report.columns[:MAX_COLUMNS]]
    return [["Column", "Type", "Missing"], *rows]


def to_pdf(report: Report) -> bytes:
    buffer = io.BytesIO()
    styles = getSampleStyleSheet()
    story: list[Flowable] = [
        Paragraph(escape(report.title), styles["Title"]),
        Paragraph(f"{report.rows:,} rows, {len(report.columns)} columns", styles["Normal"]),
        Spacer(1, 12),
    ]
    for section in report.sections:
        story.append(Paragraph(escape(section.heading), styles["Heading2"]))
        text = escape(section.narrative).replace("\n", "<br/>")
        story.append(Paragraph(text, styles["Normal"]))
        if section.points:
            story.append(Image(_chart_png(section.points), width=460, height=244))
    story.append(Paragraph("Columns", styles["Heading2"]))
    story.append(Table(_table(report), repeatRows=1, style=[
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(COBALT)),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.lightgrey),
    ]))
    SimpleDocTemplate(buffer, pagesize=A4, title=report.title).build(story)
    return buffer.getvalue()


def to_docx(report: Report) -> bytes:
    document = Document()
    document.add_heading(report.title, 0)
    document.add_paragraph(f"{report.rows:,} rows, {len(report.columns)} columns")
    for section in report.sections:
        document.add_heading(section.heading, 1)
        document.add_paragraph(section.narrative)
        if section.points:
            document.add_picture(_chart_png(section.points), width=Inches(6))
    document.add_heading("Columns", 1)
    rows = _table(report)
    table = document.add_table(rows=len(rows), cols=3, style="Light Grid Accent 1")
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            table.cell(r, c).text = value
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


def to_pptx(report: Report) -> bytes:
    deck = Presentation()
    first = deck.slides.add_slide(deck.slide_layouts[0])
    first.shapes.title.text = report.title
    first.placeholders[1].text = f"{report.rows:,} rows, {len(report.columns)} columns"
    for section in report.sections:
        slide = deck.slides.add_slide(deck.slide_layouts[5])
        slide.shapes.title.text = section.heading
        box = slide.shapes.add_textbox(
            SlideInches(0.6), SlideInches(1.6), SlideInches(8.8), SlideInches(1.2))
        box.text_frame.word_wrap = True
        box.text_frame.text = section.narrative
        if section.points:
            slide.shapes.add_picture(
                _chart_png(section.points), SlideInches(1.2), SlideInches(3.0),
                height=SlideInches(4.0))
    buffer = io.BytesIO()
    deck.save(buffer)
    return buffer.getvalue()
