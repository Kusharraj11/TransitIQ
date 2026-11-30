"""Regenerate the interview PDF and diagrams from project documentation."""

import math
import textwrap
from html import escape
from pathlib import Path
from xml.etree import ElementTree as ET

import markdown
import reportlab
from PIL import Image as Raster, ImageDraw, ImageFont
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, PageBreak, Paragraph, Preformatted, SimpleDocTemplate, Spacer

DOCS = Path(__file__).resolve().parents[1] / "docs"
FONTS = Path(reportlab.__file__).parent / "fonts"
NAVY = "#132939"
INK = "#152534"
MUTED = "#435b6b"
ACCENT = "#fac17c"
PAGE_WIDTH, PAGE_HEIGHT = A4
MARGIN = 52


def diagram(name, size, nodes, links, captions):
    """Draw readable raster diagrams for both Markdown viewers and PDF."""
    canvas = Raster.new("RGB", size, "#f5f4ef")
    draw = ImageDraw.Draw(canvas)
    title_font = ImageFont.truetype(str(FONTS / "VeraBd.ttf"), 26)
    body_font = ImageFont.truetype(str(FONTS / "Vera.ttf"), 21)
    caption_font = ImageFont.truetype(str(FONTS / "VeraBd.ttf"), 21)
    draw.rounded_rectangle((1, 1, size[0] - 2, size[1] - 2), 26, outline="#d1d9d7", width=3)

    for path, double in links:
        draw.line(path, fill="#5b7788", width=5, joint="curve")
        directions = [(path[-2], path[-1])]
        if double:
            directions.append((path[1], path[0]))
        for origin, end in directions:
            x, y = end
            angle = math.atan2(y - origin[1], x - origin[0])
            head = [(x, y)] + [
                (x - 18 * math.cos(angle + turn), y - 18 * math.sin(angle + turn))
                for turn in (-0.52, 0.52)
            ]
            draw.polygon(head, fill="#5b7788")

    for x, y, w, h, title, description, dark in nodes:
        draw.rounded_rectangle(
            (x, y, x + w, y + h), 19, fill=NAVY if dark else "#fffefa",
            outline=NAVY if dark else "#c7d2d6", width=2,
        )
        draw.text((x + w / 2, y + 34), title, fill=ACCENT if dark else INK,
                  font=title_font, anchor="mm")
        for i, line in enumerate(description.splitlines()):
            draw.text((x + w / 2, y + 66 + i * 28), line, fill="#e6edf0" if dark else MUTED,
                      font=body_font, anchor="mt")
    for x, y, caption in captions:
        draw.text((x, y), caption, fill=MUTED, font=caption_font, anchor="mm")
    canvas.save(DOCS / "diagrams" / name, optimize=True)


def create_diagrams():
    (DOCS / "diagrams").mkdir(exist_ok=True)
    diagram(
        "architecture.png", (1240, 484),
        [
            (44, 88, 300, 132, "Browser dashboard", "HTML / CSS / JavaScript\nRoute, stop, date and time", False),
            (468, 88, 300, 132, "FastAPI service", "Uvicorn / Pydantic\nDashboard and JSON routes", True),
            (892, 88, 300, 132, "Timetable engine", "Calendar, lookup and stats\nDay timelines and profiles", True),
            (468, 314, 300, 125, "GTFS loader", "ZIP or directory\nValidated tables", False),
            (44, 314, 300, 125, "Static GTFS", "Local published timetable\nBundled or custom feed", False),
            (892, 314, 300, 125, "In-memory index", "Route / stop / service\nSorted departure times", False),
        ],
        [
            ([(344, 154), (468, 154)], True),
            ([(768, 154), (892, 154)], True),
            ([(344, 375), (468, 375)], False),
            ([(768, 375), (892, 375)], False),
            ([(618, 220), (618, 314)], False),
            ([(1042, 220), (1042, 314)], True),
        ],
        [(618, 42, "Request path"), (406, 128, "HTTP"), (708, 270, "Startup load")],
    )
    diagram(
        "data-flow.png", (1240, 447),
        [
            (44, 43, 300, 129, "1. Rider input", "Route, stop, civil date\nand local clock time", False),
            (468, 43, 300, 129, "2. API validation", "Check date, time, limit\nand route-stop pairing", True),
            (892, 43, 300, 129, "3. Dated timeline", "Active services, date\noverrides and spillovers", True),
            (892, 276, 300, 129, "4. Calculations", "Next bus via binary search\nIntervals, rates and breaks", True),
            (468, 276, 300, 129, "5. JSON response", "Typed times, waits, status\nand availability", False),
            (44, 276, 300, 129, "6. Dashboard", "Departure list, hourly\ncounts and gap estimates", False),
        ],
        [
            ([(344, 107), (468, 107)], False), ([(768, 107), (892, 107)], False),
            ([(1042, 172), (1042, 276)], False), ([(892, 340), (768, 340)], False),
            ([(468, 340), (344, 340)], False),
        ],
        [],
    )


class GuideDocument(SimpleDocTemplate):
    def afterFlowable(self, flowable):
        if chapter := getattr(flowable, "chapter", None):
            slug = f"chapter-{chapter.split('.')[0]}"
            self.canv.bookmarkPage(slug)
            self.canv.addOutlineEntry(chapter, slug, level=0)


def page_decorations(canvas, document):
    page = document.page
    canvas.setStrokeColor(colors.HexColor("#d6dddc"))
    canvas.line(MARGIN, 44, PAGE_WIDTH - MARGIN, 44)
    canvas.setFont("TransitText", 8)
    canvas.setFillColor(colors.HexColor(MUTED))
    canvas.drawString(MARGIN, 29, "TRANSITIQ  /  INTERVIEW GUIDE")
    canvas.drawRightString(PAGE_WIDTH - MARGIN, 29, str(page))
    if page == 1:
        canvas.setFillColor(colors.HexColor(ACCENT))
        canvas.roundRect(MARGIN, PAGE_HEIGHT - 118, 42, 42, 9, stroke=0, fill=1)
        canvas.setFillColor(colors.HexColor(NAVY))
        for x, height in enumerate((9, 15, 23)):
            canvas.roundRect(MARGIN + 11 + 7 * x, PAGE_HEIGHT - 108, 4, height, 1, stroke=0, fill=1)


def inline_markup(node):
    text = escape(node.text or "", quote=False)
    for child in node:
        content = inline_markup(child)
        if child.tag == "strong":
            text += f"<b>{content}</b>"
        elif child.tag == "em":
            text += f"<i>{content}</i>"
        elif child.tag == "code":
            text += f'<font name="Courier">{content}</font>'
        elif child.tag == "a" and child.get("href", "").startswith(("https://", "http://")):
            href = escape(child.get("href"), quote=True)
            text += f'<link href="{href}" color="#254c63">{content}</link>'
        else:
            text += content
        text += escape(child.tail or "", quote=False)
    return text


def create_pdf():
    for name, filename in (
        ("TransitText", "Vera.ttf"), ("TransitBold", "VeraBd.ttf"),
        ("TransitItalic", "VeraIt.ttf"), ("TransitBoldItalic", "VeraBI.ttf"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(FONTS / filename)))
    pdfmetrics.registerFontFamily(
        "TransitText", normal="TransitText", bold="TransitBold",
        italic="TransitItalic", boldItalic="TransitBoldItalic",
    )
    styles = getSampleStyleSheet()
    body = ParagraphStyle(
        "Reading", parent=styles["BodyText"], fontName="TransitText", fontSize=9.9,
        leading=14.6, textColor=colors.HexColor(INK), spaceAfter=8, alignment=TA_LEFT,
        allowWidows=0, allowOrphans=0,
    )
    heading = ParagraphStyle(
        "Chapter", parent=body, fontName="TransitBold", fontSize=17, leading=22,
        textColor=colors.HexColor(NAVY), spaceBefore=17, spaceAfter=8, keepWithNext=True,
    )
    section = ParagraphStyle(
        "Section", parent=heading, fontSize=11.2, leading=15, spaceBefore=7, spaceAfter=4,
    )
    item = ParagraphStyle("Item", parent=body, leftIndent=15, bulletIndent=1, spaceAfter=5)
    code = ParagraphStyle(
        "Code", parent=body, fontName="Courier", fontSize=8.7, leading=12,
        leftIndent=8, rightIndent=8, spaceBefore=2, spaceAfter=10,
        backColor=colors.HexColor("#ecf1f2"), borderPadding=6,
    )
    cover_title = ParagraphStyle(
        "CoverTitle", parent=heading, fontSize=42, leading=47, spaceAfter=20,
    )
    cover_intro = ParagraphStyle(
        "CoverIntro", parent=body, fontSize=14, leading=21, spaceAfter=30,
    )
    guide = (DOCS / "INTERVIEW_GUIDE.md").read_text(encoding="utf-8")
    root = ET.fromstring("<article>" + markdown.markdown(guide, extensions=["fenced_code"]) + "</article>")
    story = [Spacer(1, 115)]
    story.extend([
        Paragraph("TransitIQ<br/>Interview Guide", cover_title),
        Paragraph("Intelligent Bus ETA &amp; Waiting Time Estimator", cover_intro),
        Paragraph(inline_markup(root[1]), body),
        Spacer(1, 26),
        Paragraph("Official Delhi GTFS feed v32", heading),
        Paragraph("2,574 routes &nbsp;&nbsp; | &nbsp;&nbsp; 6,862 stops &nbsp;&nbsp; | &nbsp;&nbsp; 80,357 trips", body),
        Spacer(1, 12),
        Paragraph("Architecture, code, GTFS, waiting-time math, API design, testing, interview questions and live demo practice.", body),
        PageBreak(),
    ])
    nodes = list(root)[2:]
    for index, node in enumerate(nodes):
        if node.tag == "h2":
            chapter = "".join(node.itertext())
            if chapter.startswith("9."):
                story.append(PageBreak())
            paragraph = Paragraph(inline_markup(node), heading)
            paragraph.chapter = chapter
            story.append(paragraph)
        elif node.tag == "h3":
            story.append(Paragraph(inline_markup(node), section))
        elif node.tag in {"ol", "ul"}:
            for number, li in enumerate(node, 1):
                symbol = f"{number}." if node.tag == "ol" else "\u2022"
                story.append(Paragraph(inline_markup(li), item, bulletText=symbol))
            story.append(Spacer(1, 5))
        elif node.tag == "pre":
            lines = "".join(node.itertext()).strip("\n").splitlines()
            wrapped = [
                piece
                for line in lines
                for piece in (textwrap.wrap(line, width=88, subsequent_indent="    ", drop_whitespace=False) or [""])
            ]
            story.append(Preformatted("\n".join(wrapped), code))
        elif node.tag == "p" and (source := node.find("img")) is not None:
            path = DOCS / source.get("src")
            with Raster.open(path) as raster:
                width, height = raster.size
            target_width = PAGE_WIDTH - 2 * MARGIN - 12
            story.extend([Image(str(path), target_width, target_width * height / width), Spacer(1, 9)])
        elif node.tag == "p":
            paragraph = Paragraph(inline_markup(node), body)
            if index + 1 < len(nodes) and nodes[index + 1].tag == "pre":
                paragraph.keepWithNext = True
            story.append(paragraph)
        else:
            raise ValueError(f"Unsupported interview guide element: {node.tag}")
    output = DOCS / "TransitIQ_Interview_Guide.pdf"
    doc = GuideDocument(
        str(output), pagesize=A4, leftMargin=MARGIN, rightMargin=MARGIN,
        topMargin=54, bottomMargin=55, title="TransitIQ Interview Guide", author="Kushar Raj Kashyap",
    )
    doc.build(story, onFirstPage=page_decorations, onLaterPages=page_decorations)
    print(f"Wrote {output.name}")


if __name__ == "__main__":
    create_diagrams()
    create_pdf()
