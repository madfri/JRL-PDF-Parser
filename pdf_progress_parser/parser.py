"""
PDF Progress Report Parser
Extracts project progress data, S-curve info, and key dates from LTA-style monthly progress reports.
"""
import re
import pdfplumber
from typing import Dict, List, Any, Optional
from dataclasses import dataclass, field, asdict


@dataclass
class ReportInfo:
    contract_no: str = ""
    contract_title: str = ""
    report_no: str = ""
    report_month: str = ""
    report_year: str = ""
    report_date: str = ""
    prepared_by: str = ""
    reviewed_by: str = ""
    project_manager: str = ""


@dataclass
class ProgressItem:
    description: str = ""
    planned_early: Optional[float] = None
    planned_late: Optional[float] = None
    actual: Optional[float] = None
    variance_early: Optional[float] = None
    weeks_ahead_behind_early: Optional[str] = ""
    weeks_ahead_behind_late: Optional[str] = ""


@dataclass
class Milestone:
    category: str = ""
    sn: str = ""
    description: str = ""
    key_date: str = ""
    target_date: str = ""
    achieved_date: str = ""
    forecast_date: str = ""
    remarks: str = ""


@dataclass
class ProgressReport:
    info: ReportInfo = field(default_factory=ReportInfo)
    overview_current: List[str] = field(default_factory=list)
    overview_planned: List[str] = field(default_factory=list)
    progress_summary: List[ProgressItem] = field(default_factory=list)
    key_dates: List[Milestone] = field(default_factory=list)
    s_curve_monthly: Dict[str, List[float]] = field(default_factory=dict)
    s_curve_station_data: List[Dict[str, Any]] = field(default_factory=list)
    safety_summary: Dict[str, Any] = field(default_factory=dict)
    raw_text: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return {
            "info": asdict(self.info),
            "overview_current": self.overview_current,
            "overview_planned": self.overview_planned,
            "progress_summary": [asdict(i) for i in self.progress_summary],
            "key_dates": [asdict(i) for i in self.key_dates],
            "s_curve_monthly": self.s_curve_monthly,
            "s_curve_station_data": self.s_curve_station_data,
            "safety_summary": self.safety_summary,
        }


def _clean_number(val: Any) -> Optional[float]:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if s in ("-", "", "None", "nan"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _clean_text(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip().replace("\n", " ")


def extract_report_info(text: str) -> ReportInfo:
    info = ReportInfo()

    # Contract number and title
    m = re.search(r"CONTRACT\s+([A-Z0-9]+)", text, re.IGNORECASE)
    if m:
        info.contract_no = m.group(1)

    m = re.search(
        r"SUPPLY AND INSTALLATION OF ELECTRICAL SERVICES FOR\s+(.*?)(?:\n|STAGE \d)",
        text, re.IGNORECASE | re.DOTALL,
    )
    if m:
        info.contract_title = _clean_text(m.group(1))

    # Report number and month
    m = re.search(
        r"Monthly Progress Report No\.\s+(\d+)\s+for the Month of\s+(\w+)\s+(\d{4})",
        text, re.IGNORECASE,
    )
    if m:
        info.report_no = m.group(1)
        info.report_month = m.group(2)
        info.report_year = m.group(3)

    # Alternative format: "FOR THE MONTH OF FEBRUARY 2026"
    m = re.search(r"FOR THE MONTH OF\s+(\w+)\s+(\d{4})", text, re.IGNORECASE)
    if m and not info.report_month:
        info.report_month = m.group(1)
        info.report_year = m.group(2)

    # Report number alternative
    m = re.search(r"MONTHLY PROGRESS REPORT NO\.\s+(\d+)", text, re.IGNORECASE)
    if m and not info.report_no:
        info.report_no = m.group(1)

    # Date from cover page - look for proper dates with month names, avoid phone numbers
    # Search in first 2000 chars, prefer dates after "Our Ref No" or before "Attention:"
    date_match = re.search(
        r"(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\s+(\d{4})",
        text[:2000], re.IGNORECASE,
    )
    if date_match:
        info.report_date = f"{date_match.group(1)} {date_match.group(2)} {date_match.group(3)}"

    # Prepared by / Reviewed by - capture name before role words
    m = re.search(
        r"Prepared by:\s*([A-Za-z\s]+?)(?:\s+(?:Engineer|Project Manager|Manager|Officer|Coordinator)|\s+\d)",
        text, re.IGNORECASE,
    )
    if m:
        info.prepared_by = _clean_text(m.group(1))

    m = re.search(
        r"Reviewed by:\s*([A-Za-z\s]+?)(?:\s+(?:Project Manager|Manager|Engineer|Officer)|\s+\d)",
        text, re.IGNORECASE,
    )
    if m:
        info.reviewed_by = _clean_text(m.group(1))
        info.project_manager = info.reviewed_by

    return info


def _clean_overview_item(text: str) -> str:
    """Clean up extracted overview items by removing page headers and trailing contractor codes."""
    text = _clean_text(text)
    # Remove trailing contractor codes like "J112", "J113" at the very end
    text = re.sub(r"\s+J1\d{2}\s*$", "", text)
    # Remove page header fragments
    text = re.sub(r"\s+\d+\s+CONTRACT\s+.*?(?=\Z)", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+CONTRACT\s+[A-Z0-9]+.*?(?=\Z)", "", text, flags=re.IGNORECASE)
    # Remove trailing standalone numbers (page numbers)
    text = re.sub(r"\s+\d+\s*$", "", text)
    return text.strip()


def extract_overview(text: str) -> (List[str], List[str]):
    current = []
    planned = []

    # Current progress overview (section 1.1)
    # Avoid matching table of contents by requiring the section to contain actual item numbers like 1.1.1
    m = re.search(
        r"1\.1\s+Overview of the progress of Reporting month\s*\n+(.*?)(?=1\.2\s+Planned Activities|2\s+SAFETY)",
        text, re.DOTALL | re.IGNORECASE,
    )
    if m:
        section = m.group(1)
        # Match numbered items like 1.1.1, 1.1.2 etc. and capture until next numbered item
        bullets = re.findall(
            r"1\.1\.\d+\s+(.*?)(?=1\.1\.\d+|\n\s*\n\d+\s+\w|\Z)",
            section, re.DOTALL,
        )
        current = [_clean_overview_item(b) for b in bullets if _clean_text(b)]

    # Planned activities (section 1.2)
    m = re.search(
        r"1\.2\s+Planned Activities for the coming month\.\s*\n+(.*?)(?=2\s+SAFETY|3\s+CONTRACTOR|\Z)",
        text, re.DOTALL | re.IGNORECASE,
    )
    if m:
        section = m.group(1)
        bullets = re.findall(
            r"1\.2\.\d+\s+(.*?)(?=1\.2\.\d+|\n\s*\n\d+\s+\w|\Z)",
            section, re.DOTALL,
        )
        planned = [_clean_overview_item(b) for b in bullets if _clean_text(b)]

    return current, planned


def extract_progress_summary(tables: List[List[List[Any]]]) -> List[ProgressItem]:
    items = []
    for table in tables:
        if not table or len(table) < 2:
            continue
        header = [_clean_text(c) for c in table[0]]
        # Look for progress summary table signature
        has_progress = any("Planned" in h and "Early" in h for h in header if h)
        has_actual = any("Actual" in h for h in header if h)
        if has_progress and has_actual:
            for row in table[1:]:
                if len(row) < 5:
                    continue
                desc = _clean_text(row[0])
                if not desc or desc.lower() in ("description", "overall") and not _clean_number(row[1]):
                    continue
                item = ProgressItem(
                    description=desc,
                    planned_early=_clean_number(row[1]),
                    planned_late=_clean_number(row[2]),
                    actual=_clean_number(row[3]),
                    variance_early=_clean_number(row[4]) if len(row) > 4 else None,
                    weeks_ahead_behind_early=_clean_text(row[5]) if len(row) > 5 else "",
                    weeks_ahead_behind_late=_clean_text(row[7]) if len(row) > 7 else "",
                )
                items.append(item)
            break
    return items


def extract_key_dates(tables: List[List[List[Any]]]) -> List[Milestone]:
    milestones = []
    collecting = False
    current_category = ""
    current_desc_prefix = ""

    for table in tables:
        if not table:
            continue
        header = [_clean_text(c) for c in table[0]]
        # Check if key dates table
        if any("Key Date" in h for h in header if h) and any("Target" in h for h in header if h):
            collecting = True
            for row in table[1:]:
                if len(row) < 4:
                    continue
                # Category row (A, B, C...)
                if _clean_text(row[0]) in ("A", "B", "C", "D", "E", "F") and not _clean_number(row[2]):
                    current_category = _clean_text(row[0])
                    current_desc_prefix = _clean_text(row[1])
                    continue
                # Station/item row
                sn = _clean_text(row[0])
                desc = _clean_text(row[1])
                if not desc and current_desc_prefix:
                    desc = current_desc_prefix
                elif current_desc_prefix and desc:
                    desc = f"{current_desc_prefix} - {desc}"
                key_date = _clean_text(row[2])
                target = _clean_text(row[3]) if len(row) > 3 else ""
                achieved = _clean_text(row[4]) if len(row) > 4 else ""
                forecast = _clean_text(row[5]) if len(row) > 5 else ""
                remarks = _clean_text(row[6]) if len(row) > 6 else ""
                if not sn and not desc:
                    continue
                milestones.append(
                    Milestone(
                        category=current_category,
                        sn=sn,
                        description=desc,
                        key_date=key_date,
                        target_date=target,
                        achieved_date=achieved,
                        forecast_date=forecast,
                        remarks=remarks,
                    )
                )
    return milestones


def extract_s_curve_data(text: str) -> Dict[str, Any]:
    data = {"monthly": {}, "stations": []}

    # Look for cumulative progress sequences on the S-curve page
    # The S-curve page usually contains long sequences of numbers
    lines = text.splitlines()
    s_curve_section = False
    for i, line in enumerate(lines):
        if "Physical Progress S-Curve" in line or "PHYSICAL PROGRESS S-CURVE" in line:
            s_curve_section = True
        if s_curve_section:
            nums = re.findall(r"\b\d{2}\.\d{2}\b", line)
            if len(nums) >= 10:
                # This is likely a cumulative curve line
                values = [float(n) for n in nums]
                # Try to determine which curve it is
                if "planned early" in text.lower() or "planned late" in text.lower():
                    # Heuristic: first long sequence is planned early, second is planned late
                    pass
                if "monthly" not in data or not data["monthly"]:
                    data["monthly"]["planned_early"] = values
                elif "planned_late" not in data["monthly"]:
                    data["monthly"]["planned_late"] = values
                else:
                    data["monthly"]["actual"] = values
                break  # Only capture first significant sequence for simplicity

    # Extract station-level S-curve data
    station_patterns = [
        r"(JS\d+\s*:\s*[^\n]+?)\s+([\d\.]+)\s+([\d\.]+)\s+([\d\.]+)\s+([\d\.]+)",
        r"(JW\d+\s*:\s*[^\n]+?)\s+([\d\.]+)\s+([\d\.]+)\s+([\d\.]+)\s+([\d\.]+)",
    ]
    for pattern in station_patterns:
        for m in re.finditer(pattern, text, re.MULTILINE):
            data["stations"].append({
                "station": _clean_text(m.group(1)),
                "weightage": float(m.group(2)),
                "planned_early": float(m.group(3)),
                "planned_late": float(m.group(4)),
                "actual": float(m.group(5)),
            })

    return data


def parse_pdf(pdf_path: str) -> ProgressReport:
    report = ProgressReport()
    all_tables = []
    full_text = ""

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            full_text += text + "\n"
            tables = page.extract_tables()
            if tables:
                all_tables.extend(tables)

    report.raw_text = full_text
    report.info = extract_report_info(full_text)
    report.overview_current, report.overview_planned = extract_overview(full_text)
    report.progress_summary = extract_progress_summary(all_tables)
    report.key_dates = extract_key_dates(all_tables)

    s_data = extract_s_curve_data(full_text)
    report.s_curve_monthly = s_data.get("monthly", {})
    report.s_curve_station_data = s_data.get("stations", [])

    # Safety summary extraction
    accident_match = re.search(
        r"Contractor's Monthly Incident / Accident Summary.*?REPORTING MONTH:\s+(\w+).*?TOTAL NO OF EMPLOYEES.*?\n.*?\n.*?\n.*?\n.*?\n.*?\n",
        full_text, re.DOTALL | re.IGNORECASE,
    )
    if accident_match:
        report.safety_summary["reporting_month"] = accident_match.group(1)

    # Extract manhours if available
    manhours_match = re.search(r"TOTAL\s+MANHOURS\s+WORKED.*?([\d,]+)", full_text, re.IGNORECASE)
    if manhours_match:
        report.safety_summary["total_manhours"] = manhours_match.group(1)

    return report
