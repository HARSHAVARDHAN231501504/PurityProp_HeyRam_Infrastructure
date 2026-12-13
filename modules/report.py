"""Report generation module (PDF via ReportLab, Word via python-docx, CSV via Pandas, JSON)."""

from __future__ import annotations

import datetime as dt
import io
import json
from typing import Any
from xml.sax.saxutils import escape

import pandas as pd
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    CondPageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

import config
from modules.schemas import get_effective_field_value


def _safe_p(text: Any, style: ParagraphStyle) -> Paragraph:
    """Safely XML-escape text for ReportLab Paragraph."""
    s = escape(str(text if text is not None else "-")).replace("\n", "<br/>")
    return Paragraph(s, style)


def _summarize_property_info(extracted_docs: list[dict[str, Any]]) -> dict[str, str]:
    """Assemble a concise property summary purely from extracted/corrected fields."""
    summary_keys = [
        ("Survey Number(s)", "survey_number"),
        ("Subdivision", "subdivision_number"),
        ("Village", "village"),
        ("Taluk", "taluk"),
        ("District", "district"),
        ("Land Area", "land_area"),
        ("Current / Patta Owner", "owner_name"),
        ("Sale Deed Buyer", "buyer_name"),
        ("Sale Deed Seller", "seller_name"),
        ("Sale Amount", "sale_amount"),
    ]
    out: dict[str, str] = {}
    for label, key in summary_keys:
        vals: list[str] = []
        for doc in extracted_docs:
            fields = doc.get("fields", {})
            val = None
            if key in fields:
                st = fields[key].get("status")
                if st in {config.STATUS_EXTRACTED, config.STATUS_UNCERTAIN} or fields[key].get(
                    "is_manually_corrected"
                ):
                    val = get_effective_field_value(fields[key])
            elif key in doc.get("derived_attributes", {}):
                val = doc["derived_attributes"][key].get("value")
            if val and str(val).strip() and str(val).strip() not in vals:
                vals.append(str(val).strip())
        out[label] = " | ".join(vals) if vals else "Not Extracted"
    return out


class _NumberedCanvas(canvas.Canvas):
    """ReportLab canvas supporting 'Page X of Y' footer and header rule."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._saved_page_states: list[dict[str, Any]] = []

    def showPage(self) -> None:
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self) -> None:
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_page_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_page_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = A4
        self.saveState()
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(18 * mm, 16 * mm, width - 18 * mm, 16 * mm)

        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#475569"))
        self.drawString(
            18 * mm,
            11 * mm,
            f"{config.APP_NAME} ({config.ORGANIZATION}) — Preliminary Analysis Report",
        )
        self.drawRightString(
            width - 18 * mm,
            11 * mm,
            f"Page {page_num} of {total_pages}",
        )
        self.restoreState()


def generate_pdf_report(state: dict[str, Any]) -> bytes:
    """Generate a comprehensive multi-section preliminary verification PDF report."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=18 * mm,
        bottomMargin=22 * mm,
        title=f"{config.APP_NAME} Preliminary Property Analysis Report",
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F294A")
    banner_blue = colors.HexColor("#1E3A8A")
    header_bg = colors.HexColor("#DCEBFA")
    header_rule = colors.HexColor("#2563EB")
    light_blue = colors.HexColor("#EEF5FC")
    border_col = colors.HexColor("#CBD5E1")

    title_style = ParagraphStyle(
        "PPTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=17,
        leading=21,
        textColor=colors.white,
        alignment=0,
        spaceAfter=4,
    )
    subtitle_style = ParagraphStyle(
        "PPSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#DBEAFE"),
    )
    h2_style = ParagraphStyle(
        "PPH2",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11.5,
        leading=15,
        textColor=navy,
        spaceBefore=10,
        spaceAfter=4,
    )
    body_style = ParagraphStyle(
        "PPBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9,
        leading=12.5,
        textColor=colors.HexColor("#1E293B"),
    )
    cell_style = ParagraphStyle(
        "PPCell",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#0F172A"),
    )
    cell_bold = ParagraphStyle(
        "PPCellBold",
        parent=cell_style,
        fontName="Helvetica-Bold",
        textColor=navy,
    )
    cell_header = ParagraphStyle(
        "PPCellHeader",
        parent=cell_style,
        fontName="Helvetica-Bold",
        fontSize=8.5,
        leading=11,
        textColor=navy,
    )
    cell_center = ParagraphStyle(
        "PPCellCenter",
        parent=cell_style,
        alignment=1,
    )
    cell_header_center = ParagraphStyle(
        "PPCellHeaderCenter",
        parent=cell_header,
        alignment=1,
    )

    def make_table(data: list[list[Any]], col_widths: list[float]) -> Table:
        tbl = Table(data, colWidths=col_widths, repeatRows=1, splitByRow=1)
        tbl.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), header_bg),
                    ("TEXTCOLOR", (0, 0), (-1, 0), navy),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                    ("LINEBELOW", (0, 0), (-1, 0), 1.2, header_rule),
                    ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                    ("GRID", (0, 0), (-1, -1), 0.4, border_col),
                    ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
                    ("VALIGN", (0, 1), (-1, -1), "TOP"),
                    ("TOPPADDING", (0, 0), (-1, -1), 5),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
                    ("LEFTPADDING", (0, 0), (-1, -1), 6),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        return tbl

    story: list[Any] = []
    gen_date = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    prop_type = state.get("property_type", config.PROP_UNKNOWN)

    # 1. Header Banner + Title & Generation Date
    banner = Table(
        [
            [
                [
                    Paragraph(f"{config.APP_NAME} — Preliminary Property Analysis Report", title_style),
                    Paragraph(
                        f"{config.APP_SUBTITLE} | Organization: {config.ORGANIZATION}<br/>"
                        f"Generated: {escape(gen_date)} | Property Type: {escape(prop_type)}",
                        subtitle_style,
                    ),
                ]
            ]
        ],
        colWidths=[174 * mm],
    )
    banner.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), banner_blue),
                ("TOPPADDING", (0, 0), (-1, -1), 11),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 11),
                ("LEFTPADDING", (0, 0), (-1, -1), 12),
                ("RIGHTPADDING", (0, 0), (-1, -1), 12),
            ]
        )
    )
    story.append(banner)
    story.append(Spacer(1, 7))

    # Mandatory Disclaimer Box (Top)
    disc_box = Table(
        [[_safe_p(f"MANDATORY DISCLAIMER: {config.MANDATORY_DISCLAIMER}", cell_bold)]],
        colWidths=[174 * mm],
    )
    disc_box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#FEF3C7")),
                ("BOX", (0, 0), (-1, -1), 0.8, colors.HexColor("#D97706")),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(disc_box)
    story.append(Spacer(1, 6))

    def add_section_heading(title: str, min_space_mm: float = 38.0) -> None:
        story.append(CondPageBreak(min_space_mm * mm))
        story.append(Paragraph(title, h2_style))

    # 2. Property Information Summary
    add_section_heading("1. Property Information Summary (Extracted from Documents)")
    prop_summary = _summarize_property_info(state.get("extracted_docs", []))
    prop_rows = [[_safe_p("Attribute", cell_header), _safe_p("Extracted / Corrected Summary", cell_header)]]
    for k, v in prop_summary.items():
        prop_rows.append([_safe_p(k, cell_bold), _safe_p(v, cell_style)])
    story.append(make_table(prop_rows, [52 * mm, 122 * mm]))
    story.append(Spacer(1, 6))

    # 3. Documents Received & Classification
    add_section_heading("2. Documents Received & Detected Document Types")
    doc_rows = [
        [
            _safe_p("Filename", cell_header),
            _safe_p("Detected Type", cell_header),
            _safe_p("Conf.", cell_header_center),
            _safe_p("Extraction Path", cell_header),
            _safe_p("Status", cell_header),
        ]
    ]
    text_by_name = {t["filename"]: t for t in state.get("text_results", [])}
    for cls in state.get("classified_docs", []):
        tr = text_by_name.get(cls["filename"], {})
        doc_rows.append(
            [
                _safe_p(cls["filename"], cell_style),
                _safe_p(cls["document_type"], cell_style),
                _safe_p(f"{cls.get('confidence', 0):.2f}", cell_center),
                _safe_p(tr.get("extraction_path", "-"), cell_style),
                _safe_p(
                    f"{cls.get('status', '-')}{' (Manual)' if cls.get('manual_override') else ''}",
                    cell_style,
                ),
            ]
        )
    if len(doc_rows) == 1:
        doc_rows.append([_safe_p("No documents uploaded", cell_style), "", "", "", ""])
    story.append(make_table(doc_rows, [53 * mm, 41 * mm, 14 * mm, 40 * mm, 26 * mm]))
    story.append(Spacer(1, 6))

    # 4. Extracted Details with Statuses
    add_section_heading("3. Extracted Details & Extraction Statuses")
    ext_rows = [
        [
            _safe_p("Document", cell_header),
            _safe_p("Field", cell_header),
            _safe_p("Value (Active)", cell_header),
            _safe_p("Status", cell_header),
            _safe_p("Page / Conf.", cell_header_center),
        ]
    ]
    missing_unreadable_rows: list[list[Any]] = []

    for doc_item in state.get("extracted_docs", []):
        fname = doc_item["filename"]
        for f in doc_item.get("fields", {}).values():
            val = get_effective_field_value(f)
            disp_val = val if val else "-"
            if f.get("is_manually_corrected"):
                disp_val = f"{disp_val} [Corrected; Orig: {f.get('original_value') or 'None'}]"
            conf_str = f"{f['confidence']:.2f}" if f.get("confidence") is not None else "-"
            pg_str = str(f["page"]) if f.get("page") is not None else "-"
            ext_rows.append(
                [
                    _safe_p(fname, cell_style),
                    _safe_p(f["field_name"], cell_style),
                    _safe_p(disp_val, cell_style),
                    _safe_p(f["status"], cell_style),
                    _safe_p(f"P.{pg_str} / {conf_str}", cell_center),
                ]
            )
            if f["status"] in {config.STATUS_NOT_FOUND, config.STATUS_UNREADABLE, config.STATUS_UNCERTAIN}:
                missing_unreadable_rows.append(
                    [
                        _safe_p(fname, cell_style),
                        _safe_p(f["field_name"], cell_style),
                        _safe_p(f["status"], cell_style),
                        _safe_p(f.get("notes") or "Verify against physical document.", cell_style),
                    ]
                )

    if len(ext_rows) == 1:
        ext_rows.append([_safe_p("No structured fields extracted", cell_style), "", "", "", ""])
    story.append(make_table(ext_rows, [48 * mm, 32 * mm, 51 * mm, 22 * mm, 21 * mm]))
    story.append(Spacer(1, 6))

    # 5. Comparison Results
    add_section_heading("4. Cross-Document Comparison Results")
    cmp_rows = [
        [
            _safe_p("Field", cell_header),
            _safe_p("Result", cell_header),
            _safe_p("Values Compared", cell_header),
            _safe_p("Explanation", cell_header),
        ]
    ]
    for cmp_row in state.get("comparison_results", []):
        vals_str = "\n".join(
            f"{k}: {v}" for k, v in cmp_row.get("values_by_document", {}).items()
        )
        cmp_rows.append(
            [
                _safe_p(cmp_row["field_name"], cell_bold),
                _safe_p(cmp_row["status"], cell_style),
                _safe_p(vals_str or "-", cell_style),
                _safe_p(cmp_row["explanation"], cell_style),
            ]
        )
    story.append(make_table(cmp_rows, [32 * mm, 28 * mm, 62 * mm, 52 * mm]))
    story.append(Spacer(1, 6))

    # 6. Possible Discrepancies & Items Requiring Professional Review
    add_section_heading("5. Possible Discrepancies & Items Requiring Professional Review")
    disc_rows = [
        [
            _safe_p("Issue", cell_header),
            _safe_p("Attention", cell_header),
            _safe_p("Involved Values", cell_header),
            _safe_p("Why Attention Needed & Action", cell_header),
        ]
    ]
    for d in state.get("discrepancies", []):
        clean_vals = str(d["conflicting_values"]).replace(" | ", "\n")
        disc_rows.append(
            [
                _safe_p(d["issue"], cell_bold),
                _safe_p(d["attention_level"], cell_style),
                _safe_p(clean_vals, cell_style),
                _safe_p(f"{d['why_attention_needed']}\nAction: {d['recommended_action']}", cell_style),
            ]
        )
    if len(disc_rows) == 1:
        disc_rows.append([_safe_p("No discrepancies flagged in current checks.", cell_style), "-", "-", "-"])
    story.append(make_table(disc_rows, [38 * mm, 24 * mm, 50 * mm, 62 * mm]))
    story.append(Spacer(1, 6))

    # 7. Missing Documents
    add_section_heading("6. Expected & Missing Documents Assessment")
    exp = state.get("expected_assessment", {})
    if exp.get("clarification_message"):
        story.append(Paragraph(escape(exp["clarification_message"]), body_style))
        story.append(Spacer(1, 4))
    exp_rows = [
        [
            _safe_p("Document Type", cell_header),
            _safe_p("Requirement", cell_header),
            _safe_p("Upload Status", cell_header),
            _safe_p("Uploaded File(s)", cell_header),
        ]
    ]
    for item in exp.get("items", []):
        exp_rows.append(
            [
                _safe_p(item["document_type"], cell_style),
                _safe_p(item["requirement_level"], cell_style),
                _safe_p(item["status"], cell_bold),
                _safe_p(", ".join(item["uploaded_files"]) or "-", cell_style),
            ]
        )
    story.append(make_table(exp_rows, [48 * mm, 36 * mm, 34 * mm, 56 * mm]))
    story.append(Spacer(1, 6))

    # 8. Missing and Unreadable Information
    add_section_heading("7. Missing, Unreadable & Uncertain Information", min_space_mm=28.0)
    if missing_unreadable_rows:
        mu_table = [
            [
                _safe_p("Document", cell_header),
                _safe_p("Field", cell_header),
                _safe_p("Status", cell_header),
                _safe_p("Notes", cell_header),
            ]
        ] + missing_unreadable_rows
        story.append(make_table(mu_table, [44 * mm, 36 * mm, 26 * mm, 68 * mm]))
    else:
        story.append(Paragraph("All schema fields across classified documents were extracted.", body_style))
    story.append(Spacer(1, 6))

    # 9. Official Source-Check Status
    add_section_heading("8. Official Source Verification Status & Guide")
    off_rows = [
        [
            _safe_p("Source", cell_header),
            _safe_p("Detail to Verify", cell_header),
            _safe_p("Result", cell_header),
            _safe_p("Limitations", cell_header),
        ]
    ]
    for rec in state.get("official_checks", []):
        off_rows.append(
            [
                _safe_p(rec["source_name"], cell_style),
                _safe_p(rec["detail_checked"], cell_style),
                _safe_p(rec["result"], cell_style),
                _safe_p(rec["limitations"], cell_style),
            ]
        )
    story.append(make_table(off_rows, [38 * mm, 48 * mm, 36 * mm, 52 * mm]))
    story.append(Spacer(1, 6))

    # 10. Limitations & Mandatory Disclaimer
    add_section_heading("9. Limitations of Preliminary Analysis", min_space_mm=35.0)
    limitations = [
        "OCR and rule/AI extraction depend on scan quality and document formatting.",
        "This report performs preliminary document consistency checks only and does NOT establish legal title, ownership validity, or encumbrance clearance.",
        "Official government portals (TNREGINET, Tamil Nilam, DTCP/CMDA) were not automatically queried due to CAPTCHA/login protections.",
        "Original registered documents and certified SRO extracts must be inspected by a qualified legal/real-estate professional.",
    ]
    for lim in limitations:
        story.append(Paragraph(f"• {escape(lim)}", body_style))
    story.append(Spacer(1, 6))

    final_disc = Table(
        [[_safe_p(f"DISCLAIMER: {config.MANDATORY_DISCLAIMER}", cell_bold)]],
        colWidths=[174 * mm],
    )
    final_disc.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), light_blue),
                ("BOX", (0, 0), (-1, -1), 0.8, navy),
                ("TOPPADDING", (0, 0), (-1, -1), 6),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                ("LEFTPADDING", (0, 0), (-1, -1), 8),
                ("RIGHTPADDING", (0, 0), (-1, -1), 8),
            ]
        )
    )
    story.append(final_disc)

    doc.build(story, canvasmaker=_NumberedCanvas)
    return buf.getvalue()


def _add_word_page_number_footer(section: Any) -> None:
    """Add Page X of Y fields to a Word document footer."""
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    r1 = p.add_run(f"{config.APP_NAME} ({config.ORGANIZATION})   |   Page ")
    r1.font.size = Pt(8)

    fld1 = OxmlElement("w:fldSimple")
    fld1.set(qn("w:instr"), "PAGE")
    p._p.append(fld1)

    r2 = p.add_run(" of ")
    r2.font.size = Pt(8)

    fld2 = OxmlElement("w:fldSimple")
    fld2.set(qn("w:instr"), "NUMPAGES")
    p._p.append(fld2)


def _add_word_table(doc: Document, headers: list[str], rows: list[list[str]]) -> None:
    tbl = doc.add_table(rows=1, cols=len(headers))
    tbl.style = "Table Grid"
    hdr_cells = tbl.rows[0].cells
    navy = RGBColor(15, 41, 74)
    for idx, h in enumerate(headers):
        hdr_cells[idx].text = h
        tc_pr = hdr_cells[idx]._tc.get_or_add_tcPr()
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear")
        shd.set(qn("w:color"), "auto")
        shd.set(qn("w:fill"), "DCEBFA")
        tc_pr.append(shd)
        for run in hdr_cells[idx].paragraphs[0].runs:
            run.bold = True
            run.font.size = Pt(9)
            run.font.color.rgb = navy
    for row in rows:
        row_cells = tbl.add_row().cells
        for idx, val in enumerate(row):
            row_cells[idx].text = str(val if val is not None else "-")
            for run in row_cells[idx].paragraphs[0].runs:
                run.font.size = Pt(8.5)


def generate_word_report(state: dict[str, Any]) -> bytes:
    """Generate a structured Word (.docx) preliminary analysis report."""
    doc = Document()
    for section in doc.sections:
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.7)
        section.right_margin = Inches(0.7)
        _add_word_page_number_footer(section)

    navy = RGBColor(15, 41, 74)
    title_p = doc.add_heading(f"{config.APP_NAME} — Preliminary Property Analysis Report", level=0)
    if title_p.runs:
        title_p.runs[0].font.color.rgb = navy

    meta = doc.add_paragraph(
        f"{config.APP_SUBTITLE}\nOrganization: {config.ORGANIZATION}\n"
        f"Generated: {dt.datetime.now().strftime('%Y-%m-%d %H:%M:%S')} | "
        f"Property Type: {state.get('property_type', config.PROP_UNKNOWN)}"
    )
    meta.paragraph_format.space_after = Pt(6)

    disc_p = doc.add_paragraph()
    disc_run = disc_p.add_run(f"MANDATORY DISCLAIMER: {config.MANDATORY_DISCLAIMER}")
    disc_run.bold = True

    # 1. Property summary
    doc.add_heading("1. Property Information Summary", level=1)
    prop_summary = _summarize_property_info(state.get("extracted_docs", []))
    _add_word_table(doc, ["Attribute", "Value"], [[k, v] for k, v in prop_summary.items()])

    # 2. Documents received
    doc.add_heading("2. Documents Received & Detected Types", level=1)
    text_by_name = {t["filename"]: t for t in state.get("text_results", [])}
    doc_rows = []
    for cls in state.get("classified_docs", []):
        tr = text_by_name.get(cls["filename"], {})
        doc_rows.append(
            [
                cls["filename"],
                cls["document_type"],
                f"{cls.get('confidence', 0):.2f}",
                tr.get("extraction_path", "-"),
                cls.get("status", "-"),
            ]
        )
    _add_word_table(
        doc,
        ["Filename", "Detected Type", "Confidence", "Extraction Path", "Status"],
        doc_rows or [["No documents", "-", "-", "-", "-"]],
    )

    # 3. Extracted details
    doc.add_heading("3. Extracted Details & Statuses", level=1)
    ext_rows = []
    missing_unreadable = []
    for d in state.get("extracted_docs", []):
        for f in d.get("fields", {}).values():
            val = get_effective_field_value(f) or "-"
            if f.get("is_manually_corrected"):
                val = f"{val} [Corrected; Original: {f.get('original_value') or 'None'}]"
            ext_rows.append(
                [
                    d["filename"],
                    f["field_name"],
                    val,
                    f["status"],
                    f"Page {f.get('page') or '-'} / {f.get('confidence') if f.get('confidence') is not None else '-'}",
                ]
            )
            if f["status"] in {config.STATUS_NOT_FOUND, config.STATUS_UNREADABLE, config.STATUS_UNCERTAIN}:
                missing_unreadable.append(
                    [d["filename"], f["field_name"], f["status"], f.get("notes") or "Verify manually"]
                )
    _add_word_table(
        doc,
        ["Document", "Field", "Value", "Status", "Page / Confidence"],
        ext_rows or [["-", "-", "-", "-", "-"]],
    )

    # 4. Comparison results
    doc.add_heading("4. Cross-Document Comparison Results", level=1)
    cmp_rows = []
    for c in state.get("comparison_results", []):
        vals = "; ".join(f"{k}: {v}" for k, v in c.get("values_by_document", {}).items())
        cmp_rows.append([c["field_name"], c["status"], vals or "-", c["explanation"]])
    _add_word_table(doc, ["Field", "Result", "Values Compared", "Explanation"], cmp_rows)

    # 5. Discrepancies & review items
    doc.add_heading("5. Possible Discrepancies & Items Requiring Professional Review", level=1)
    disc_rows = [
        [
            d["issue"],
            d["attention_level"],
            ", ".join(d.get("involved_documents", [])),
            d["conflicting_values"],
            f"{d['why_attention_needed']} Action: {d['recommended_action']}",
        ]
        for d in state.get("discrepancies", [])
    ]
    _add_word_table(
        doc,
        ["Issue", "Attention Level", "Documents", "Values", "Explanation & Recommended Action"],
        disc_rows or [["None identified", "-", "-", "-", "-"]],
    )

    # 6. Missing documents
    doc.add_heading("6. Missing & Expected Documents", level=1)
    exp = state.get("expected_assessment", {})
    if exp.get("clarification_message"):
        doc.add_paragraph(exp["clarification_message"])
    exp_rows = [
        [
            i["document_type"],
            i["requirement_level"],
            i["status"],
            ", ".join(i["uploaded_files"]) or "-",
        ]
        for i in exp.get("items", [])
    ]
    _add_word_table(doc, ["Document Type", "Requirement", "Status", "Uploaded File(s)"], exp_rows)

    # 7. Missing / unreadable fields
    doc.add_heading("7. Missing and Unreadable Information", level=1)
    _add_word_table(
        doc,
        ["Document", "Field", "Status", "Notes"],
        missing_unreadable or [["All fields extracted", "-", "-", "-"]],
    )

    # 8. Official checks
    doc.add_heading("8. Official Source Verification Status", level=1)
    off_rows = [
        [r["source_name"], r["detail_checked"], r["result"], r["limitations"]]
        for r in state.get("official_checks", [])
    ]
    _add_word_table(doc, ["Source", "Detail Checked", "Result", "Limitations"], off_rows)

    # 9. Limitations & Disclaimer
    doc.add_heading("9. Limitations & Disclaimer", level=1)
    doc.add_paragraph(
        "• Automated OCR and extraction accuracy depends on document legibility.\n"
        "• Preliminary consistency findings do not confirm legal ownership, title validity, or encumbrance clearance.\n"
        "• Official portals (TNREGINET, Tamil Nilam, DTCP/CMDA) require interactive CAPTCHA/login and were not automatically queried."
    )
    end_disc = doc.add_paragraph()
    end_run = end_disc.add_run(f"DISCLAIMER: {config.MANDATORY_DISCLAIMER}")
    end_run.bold = True

    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()


def generate_extracted_csv(state: dict[str, Any]) -> bytes:
    """Export all extracted & manually corrected fields to CSV using Pandas."""
    rows: list[dict[str, Any]] = []
    for doc_item in state.get("extracted_docs", []):
        for f in doc_item.get("fields", {}).values():
            rows.append(
                {
                    "Document": doc_item["filename"],
                    "Document Type": doc_item["document_type"],
                    "Field Key": f["field_key"],
                    "Field Name": f["field_name"],
                    "Active Value": get_effective_field_value(f) or "",
                    "Original Extracted Value": f.get("original_value") or "",
                    "Normalized Value": f.get("normalized_value") or "",
                    "Manually Corrected": bool(f.get("is_manually_corrected")),
                    "Status": f["status"],
                    "Confidence": f.get("confidence"),
                    "Page": f.get("page"),
                    "Extraction Method": f.get("extraction_method"),
                    "Notes": f.get("notes") or "",
                }
            )
    df = pd.DataFrame(rows)
    return df.to_csv(index=False).encode("utf-8-sig")


def generate_json_export(state: dict[str, Any]) -> bytes:
    """Export structured analysis data (documents, comparisons, discrepancies) as formatted JSON."""
    payload = {
        "application": config.APP_NAME,
        "organization": config.ORGANIZATION,
        "generated_at": state.get("generated_at"),
        "last_updated": state.get("last_updated"),
        "property_type": state.get("property_type"),
        "metrics": state.get("metrics"),
        "documents": state.get("extracted_docs", []),
        "comparisons": state.get("comparison_results", []),
        "expected_documents": state.get("expected_assessment", {}),
        "discrepancies": state.get("discrepancies", []),
        "official_checks": state.get("official_checks", []),
        "disclaimer": config.MANDATORY_DISCLAIMER,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")
