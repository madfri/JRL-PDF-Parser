"""
Export progress reports to PDF and DOCX formats.
"""
import io
from typing import Dict, Any, List
from fpdf import FPDF
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
import plotly.graph_objects as go
from PIL import Image


def _safe_text(text: str) -> str:
    """Replace Unicode chars that fpdf core fonts cannot handle."""
    if not text:
        return ""
    replacements = {
        "\u2013": "-",   # en-dash
        "\u2014": "-",   # em-dash
        "\u2018": "'",   # left single quote
        "\u2019": "'",   # right single quote
        "\u201c": '"',   # left double quote
        "\u201d": '"',   # right double quote
        "\u2022": "*",   # bullet
        "\u2019": "'",   # apostrophe
    }
    for k, v in replacements.items():
        text = text.replace(k, v)
    return text


class PDFExporter(FPDF):
    def header(self):
        self.set_font("Helvetica", "B", 12)
        self.cell(0, 10, "Progress Report Extract", new_x="LMARGIN", new_y="NEXT", align="C")
        self.ln(2)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}", align="C")


def export_to_pdf(report_data: Dict[str, Any], s_curve_image: bytes, station_image: bytes = None) -> bytes:
    pdf = PDFExporter()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=15)

    info = report_data.get("info", {})

    # Title
    pdf.set_font("Helvetica", "B", 16)
    contract = _safe_text(info.get("contract_no", "Contract"))
    month = _safe_text(info.get("report_month", ""))
    year = _safe_text(info.get("report_year", ""))
    pdf.cell(0, 10, f"{contract} - Monthly Progress Report", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.set_font("Helvetica", "", 12)
    pdf.cell(0, 8, f"Report No: {info.get('report_no', '')}  |  {month} {year}", new_x="LMARGIN", new_y="NEXT", align="C")
    pdf.ln(5)

    # Project Info
    pdf.set_font("Helvetica", "B", 12)
    pdf.cell(0, 8, "Project Information", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "", 10)
    pdf.cell(0, 6, f"Contract Title: {_safe_text(info.get('contract_title', ''))}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Project Manager: {_safe_text(info.get('project_manager', ''))}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Prepared By: {_safe_text(info.get('prepared_by', ''))}", new_x="LMARGIN", new_y="NEXT")
    pdf.cell(0, 6, f"Date: {_safe_text(info.get('report_date', ''))}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    # Progress Summary Table
    progress = report_data.get("progress_summary", [])
    if progress:
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Progress Summary", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "B", 9)

        # Header
        col_widths = [45, 25, 25, 25, 25, 30, 30]
        headers = ["Description", "Planned Early", "Planned Late", "Actual", "Variance", "Wks (Early)", "Wks (Late)"]
        for w, h in zip(col_widths, headers):
            pdf.cell(w, 8, h, border=1, align="C")
        pdf.ln()

        pdf.set_font("Helvetica", "", 9)
        for item in progress:
            row = [
                _safe_text(item.get("description", "")),
                _fmt(item.get("planned_early")),
                _fmt(item.get("planned_late")),
                _fmt(item.get("actual")),
                _fmt(item.get("variance_early")),
                _safe_text(str(item.get("weeks_ahead_behind_early", ""))),
                _safe_text(str(item.get("weeks_ahead_behind_late", ""))),
            ]
            # Handle multi-line description
            line_height = 6
            x_start = pdf.get_x()
            y_start = pdf.get_y()
            pdf.set_xy(x_start, y_start)
            pdf.multi_cell(col_widths[0], line_height, row[0], border=1)
            height = pdf.get_y() - y_start
            pdf.set_xy(x_start + col_widths[0], y_start)
            for w, val in zip(col_widths[1:], row[1:]):
                pdf.cell(w, height, val, border=1, align="C")
            pdf.ln()

    # Key Milestones
    milestones = report_data.get("key_dates", [])
    if milestones:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Key Milestones", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "B", 9)
        col_widths = [15, 70, 25, 25, 25, 25]
        headers = ["S/N", "Description", "Key Date", "Target", "Achieved", "Forecast"]
        for w, h in zip(col_widths, headers):
            pdf.cell(w, 8, h, border=1, align="C")
        pdf.ln()

        pdf.set_font("Helvetica", "", 8)
        for m in milestones[:30]:  # Limit to avoid huge PDFs
            row = [
                _safe_text(m.get("sn", "")),
                _safe_text(m.get("description", "")),
                _safe_text(m.get("key_date", "")),
                _safe_text(m.get("target_date", "")),
                _safe_text(m.get("achieved_date", "")),
                _safe_text(m.get("forecast_date", "")),
            ]
            x_start = pdf.get_x()
            y_start = pdf.get_y()
            pdf.multi_cell(col_widths[1], 6, row[1], border=1)
            height = pdf.get_y() - y_start
            pdf.set_xy(x_start, y_start)
            pdf.cell(col_widths[0], height, row[0], border=1, align="C")
            pdf.set_xy(x_start + col_widths[0] + col_widths[1], y_start)
            for w, val in zip(col_widths[2:], row[2:]):
                pdf.cell(w, height, val, border=1, align="C")
            pdf.ln()

    # Overview
    current = report_data.get("overview_current", [])
    planned = report_data.get("overview_planned", [])
    if current or planned:
        pdf.add_page()
        if current:
            pdf.set_font("Helvetica", "B", 12)
            pdf.cell(0, 8, "Current Progress Overview", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            for item in current[:15]:
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(0, 6, f"* {_safe_text(item)}")
            pdf.ln(3)
        if planned:
            pdf.set_font("Helvetica", "B", 12)
            pdf.cell(0, 8, "Planned Activities for Coming Month", new_x="LMARGIN", new_y="NEXT")
            pdf.set_font("Helvetica", "", 10)
            for item in planned[:15]:
                pdf.set_x(pdf.l_margin)
                pdf.multi_cell(0, 6, f"* {_safe_text(item)}")

    # S-Curve Image
    if s_curve_image:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "S-Curve / Progress Chart", new_x="LMARGIN", new_y="NEXT")
        pdf.image(io.BytesIO(s_curve_image), x=10, y=None, w=190)

    if station_image:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 12)
        pdf.cell(0, 8, "Station-Level Progress", new_x="LMARGIN", new_y="NEXT")
        pdf.image(io.BytesIO(station_image), x=10, y=None, w=190)

    return bytes(pdf.output())


def _fmt(val) -> str:
    if val is None:
        return "-"
    if isinstance(val, (int, float)):
        return f"{val:.2f}"
    return str(val)


def export_to_docx(report_data: Dict[str, Any], s_curve_image: bytes, station_image: bytes = None) -> bytes:
    doc = Document()

    # Title
    title = doc.add_heading("Progress Report Extract", level=0)
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER

    info = report_data.get("info", {})
    contract = info.get("contract_no", "Contract")
    month = info.get("report_month", "")
    year = info.get("report_year", "")

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run(f"{contract} – Monthly Progress Report No. {info.get('report_no', '')}")
    run.bold = True
    run.font.size = Pt(14)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run(f"{month} {year}").font.size = Pt(12)

    doc.add_paragraph()

    # Info table
    doc.add_heading("Project Information", level=1)
    table = doc.add_table(rows=1, cols=2)
    table.style = "Light Grid Accent 1"
    hdr_cells = table.rows[0].cells
    hdr_cells[0].text = "Field"
    hdr_cells[1].text = "Value"
    for k, v in info.items():
        row_cells = table.add_row().cells
        row_cells[0].text = k.replace("_", " ").title()
        row_cells[1].text = str(v)

    doc.add_paragraph()

    # Progress Summary
    progress = report_data.get("progress_summary", [])
    if progress:
        doc.add_heading("Progress Summary", level=1)
        table = doc.add_table(rows=1, cols=7)
        table.style = "Medium Grid 1 Accent 1"
        hdr = table.rows[0].cells
        headers = ["Description", "Planned Early (%)", "Planned Late (%)", "Actual (%)", "Variance", "Wks (Early)", "Wks (Late)"]
        for i, h in enumerate(headers):
            hdr[i].text = h
        for item in progress:
            row = table.add_row().cells
            row[0].text = item.get("description", "")
            row[1].text = _fmt(item.get("planned_early"))
            row[2].text = _fmt(item.get("planned_late"))
            row[3].text = _fmt(item.get("actual"))
            row[4].text = _fmt(item.get("variance_early"))
            row[5].text = str(item.get("weeks_ahead_behind_early", ""))
            row[6].text = str(item.get("weeks_ahead_behind_late", ""))
        doc.add_paragraph()

    # Key Milestones
    milestones = report_data.get("key_dates", [])
    if milestones:
        doc.add_heading("Key Milestones", level=1)
        table = doc.add_table(rows=1, cols=6)
        table.style = "Medium Grid 1 Accent 1"
        hdr = table.rows[0].cells
        headers = ["S/N", "Description", "Key Date", "Target Date", "Achieved Date", "Forecast Date"]
        for i, h in enumerate(headers):
            hdr[i].text = h
        for m in milestones[:40]:
            row = table.add_row().cells
            row[0].text = str(m.get("sn", ""))
            row[1].text = m.get("description", "")
            row[2].text = m.get("key_date", "")
            row[3].text = m.get("target_date", "")
            row[4].text = m.get("achieved_date", "")
            row[5].text = m.get("forecast_date", "")
        doc.add_paragraph()

    # Overview
    current = report_data.get("overview_current", [])
    planned = report_data.get("overview_planned", [])
    if current:
        doc.add_heading("Current Progress Overview", level=1)
        for item in current:
            doc.add_paragraph(item, style="List Bullet")
    if planned:
        doc.add_heading("Planned Activities for Coming Month", level=1)
        for item in planned:
            doc.add_paragraph(item, style="List Bullet")

    # S-Curve Image
    if s_curve_image:
        doc.add_page_break()
        doc.add_heading("S-Curve / Progress Chart", level=1)
        doc.add_picture(io.BytesIO(s_curve_image), width=Inches(6.0))

    if station_image:
        doc.add_page_break()
        doc.add_heading("Station-Level Progress", level=1)
        doc.add_picture(io.BytesIO(station_image), width=Inches(6.0))

    buf = io.BytesIO()
    doc.save(buf)
    buf.seek(0)
    return buf.getvalue()
