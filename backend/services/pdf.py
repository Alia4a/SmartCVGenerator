"""
PDF export service.
Generates a clean, ATS-friendly PDF resume using ReportLab.
"""
import html as _html
import io
from typing import Any, Dict, List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import (
    HRFlowable,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

def _safe(text) -> str:
    """Escape HTML/XML special characters for ReportLab Paragraph markup.
    Without this, characters like & < > in CV content silently swallow text."""
    return _html.escape(str(text or ""), quote=False)


# ── Colour palette ────────────────────────────────────────────────
NAVY   = colors.HexColor("#0D1B2A")
GOLD   = colors.HexColor("#C9A84C")
MUTED  = colors.HexColor("#5A6A7A")
LIGHT  = colors.HexColor("#8A9AAA")
WHITE  = colors.white
BLACK  = colors.black

PAGE_W, PAGE_H = A4
MARGIN = 1.8 * cm


def _styles() -> Dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()

    return {
        "name": ParagraphStyle(
            "name",
            fontName="Helvetica-Bold",
            fontSize=22,
            textColor=WHITE,
            spaceAfter=4,
        ),
        "role": ParagraphStyle(
            "role",
            fontName="Helvetica",
            fontSize=11,
            textColor=colors.HexColor("#E2C97E"),
            spaceAfter=6,
        ),
        "contact": ParagraphStyle(
            "contact",
            fontName="Helvetica",
            fontSize=8,
            textColor=colors.HexColor("#B0BEC5"),
            spaceAfter=0,
        ),
        "section_title": ParagraphStyle(
            "section_title",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            textColor=GOLD,
            spaceBefore=14,
            spaceAfter=4,
            letterSpacing=1.2,
        ),
        "job_title": ParagraphStyle(
            "job_title",
            fontName="Helvetica-Bold",
            fontSize=10,
            textColor=BLACK,
            spaceAfter=1,
        ),
        "company": ParagraphStyle(
            "company",
            fontName="Helvetica-Oblique",
            fontSize=9,
            textColor=GOLD,
            spaceAfter=4,
        ),
        "bullet": ParagraphStyle(
            "bullet",
            fontName="Helvetica",
            fontSize=8.5,
            textColor=MUTED,
            leftIndent=12,
            spaceAfter=2,
            bulletIndent=4,
            bulletFontName="Helvetica",
        ),
        "body": ParagraphStyle(
            "body",
            fontName="Helvetica",
            fontSize=8.5,
            textColor=MUTED,
            spaceAfter=4,
            leading=13,
        ),
        "small": ParagraphStyle(
            "small",
            fontName="Helvetica",
            fontSize=7.5,
            textColor=LIGHT,
            spaceAfter=2,
        ),
        "skill_label": ParagraphStyle(
            "skill_label",
            fontName="Helvetica-Bold",
            fontSize=7.5,
            textColor=MUTED,
            spaceAfter=2,
        ),
        "skill_value": ParagraphStyle(
            "skill_value",
            fontName="Helvetica",
            fontSize=8,
            textColor=MUTED,
            spaceAfter=6,
        ),
    }


def _hr(color=GOLD, thickness=0.8):
    return HRFlowable(
        width="100%",
        thickness=thickness,
        color=color,
        spaceAfter=6,
        spaceBefore=0,
    )


def generate_cv_pdf(
    user: Any,
    cv: Any,
) -> bytes:
    """
    Build a PDF from a User ORM object + CV ORM object.
    Returns the PDF as bytes.
    """
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=MARGIN,
        rightMargin=MARGIN,
        topMargin=0,          # header band fills the top
        bottomMargin=MARGIN,
    )

    s = _styles()
    story = []

    personal = cv.personal or {}
    education = cv.education or []
    experience = cv.experience or []
    skills = cv.skills or {}
    summary_block = cv.summary or {}
    projects = cv.projects or []

    # ── HEADER BAND ───────────────────────────────────────────────
    # Prefer name stored in CV personal data; fall back to account name
    first_name   = personal.get("first_name") or user.first_name
    last_name    = personal.get("last_name")  or user.last_name
    display_name = f"{first_name} {last_name}".strip()
    display_email = personal.get("email") or user.email

    contact_parts = []
    if display_email:             contact_parts.append(display_email)
    if personal.get("phone"):     contact_parts.append(personal["phone"])
    if personal.get("location"):  contact_parts.append(personal["location"])

    header_data = [
        [Paragraph(_safe(display_name), s["name"])],
        [Paragraph(_safe(personal.get("professional_title", "")), s["role"])],
        [Paragraph("  |  ".join(_safe(p) for p in contact_parts), s["contact"])],
    ]

    header_table = Table(header_data, colWidths=[PAGE_W - 2 * MARGIN])
    header_table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), NAVY),
        ("TOPPADDING",    (0, 0), (-1, -1), 18),
        ("BOTTOMPADDING", (0, -1), (-1, -1), 16),
        ("LEFTPADDING",   (0, 0), (-1, -1), 18),
        ("RIGHTPADDING",  (0, 0), (-1, -1), 18),
    ]))
    story.append(header_table)
    story.append(Spacer(1, 14))

    # ── TWO-COLUMN BODY ───────────────────────────────────────────
    left: List = []
    right: List = []

    # ── LEFT: Summary ────────────────────────────────────────────
    gen_summary = summary_block.get("generated_text", "")
    if gen_summary:
        left.append(Paragraph("PROFESSIONAL SUMMARY", s["section_title"]))
        left.append(_hr())
        left.append(Paragraph(_safe(gen_summary), s["body"]))
        left.append(Spacer(1, 8))

    # ── LEFT: Experience ─────────────────────────────────────────
    if experience:
        left.append(Paragraph("WORK EXPERIENCE", s["section_title"]))
        left.append(_hr())
        for exp in experience:
            dates = " \u2013 ".join(filter(None, [exp.get("start_date"), exp.get("end_date")]))
            # Title + dates on the same line using a mini table
            title_row = Table(
                [[Paragraph(_safe(exp.get("title", "")), s["job_title"]),
                  Paragraph(_safe(dates), s["small"])]],
                colWidths=["*", 3 * cm],
            )
            title_row.setStyle(TableStyle([
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("ALIGN", (1, 0), (1, 0), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 0),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 0),
            ]))
            left.append(title_row)
            left.append(Paragraph(_safe(exp.get("company", "")), s["company"]))
            for bullet in exp.get("bullets", []):
                left.append(Paragraph(f"\u2022 {_safe(bullet)}", s["bullet"]))
            left.append(Spacer(1, 8))

    # ── LEFT: Projects ───────────────────────────────────────────
    if projects:
        left.append(Paragraph("PROJECTS", s["section_title"]))
        left.append(_hr())
        for proj in projects:
            left.append(Paragraph(_safe(proj.get("name", "")), s["job_title"]))
            if proj.get("technologies"):
                left.append(Paragraph(_safe(proj["technologies"]), s["company"]))
            for bullet in proj.get("bullets", []):
                left.append(Paragraph(f"\u2022 {_safe(bullet)}", s["bullet"]))
            if proj.get("description") and not proj.get("bullets"):
                left.append(Paragraph(_safe(proj["description"]), s["body"]))
            left.append(Spacer(1, 8))

    # ── RIGHT: Education ─────────────────────────────────────────
    if education:
        right.append(Paragraph("EDUCATION", s["section_title"]))
        right.append(_hr())
        for edu in education:
            right.append(Paragraph(_safe(edu.get("degree", "")), s["job_title"]))
            right.append(Paragraph(_safe(edu.get("institution", "")), s["body"]))
            dates = " \u2013 ".join(filter(None, [edu.get("start_year"), edu.get("end_year")]))
            if dates:
                right.append(Paragraph(_safe(dates), s["small"]))
            if edu.get("gpa"):
                right.append(Paragraph(f"GPA: {_safe(edu['gpa'])}", s["small"]))
            right.append(Spacer(1, 8))

    # ── RIGHT: Skills ────────────────────────────────────────────
    if skills:
        right.append(Paragraph("SKILLS", s["section_title"]))
        right.append(_hr())
        skill_map = {
            "technical": "Technical",
            "tools": "Tools & Frameworks",
            "soft": "Soft Skills",
            "languages": "Languages",
        }
        for key, label in skill_map.items():
            items = skills.get(key, [])
            if items:
                right.append(Paragraph(label.upper(), s["skill_label"]))
                right.append(Paragraph(", ".join(_safe(i) for i in items), s["skill_value"]))

    # ── Merge into two-column table ──────────────────────────────
    # Pad shorter column
    max_len = max(len(left), len(right))
    left  += [Spacer(1, 0)] * (max_len - len(left))
    right += [Spacer(1, 0)] * (max_len - len(right))

    LEFT_W  = (PAGE_W - 2 * MARGIN) * 0.62
    RIGHT_W = (PAGE_W - 2 * MARGIN) * 0.35

    body_rows = [[l, r] for l, r in zip(left, right)]
    body_table = Table(body_rows, colWidths=[LEFT_W, RIGHT_W], hAlign="LEFT")
    body_table.setStyle(TableStyle([
        ("VALIGN",       (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING",  (0, 0), (-1, -1), 0),
        ("RIGHTPADDING", (0, 0), (-1, -1), 0),
        ("TOPPADDING",   (0, 0), (-1, -1), 0),
        ("BOTTOMPADDING",(0, 0), (-1, -1), 0),
        ("LEFTPADDING",  (1, 0), (1, -1), 16),  # gap between columns
    ]))
    story.append(body_table)

    doc.build(story)
    return buffer.getvalue()
