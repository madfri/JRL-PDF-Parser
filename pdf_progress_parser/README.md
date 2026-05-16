# PDF Progress Report Parser

A Python + Streamlit web application that extracts project progress data from monthly progress report PDFs, visualizes S-curves, and exports structured reports in **PDF** or **DOCX** format.

## Features

1. **Upload PDF** – Drag & drop any project monthly progress report PDF.
2. **Auto-Extract** – Parses:
   - Contract & report metadata (contract number, report month, PM, etc.)
   - Progress summary table (Planned Early, Planned Late, Actual, Variance, Weeks behind/ahead)
   - Key milestones & key dates
   - Current progress overview & planned activities
   - Station-level S-curve breakdowns
3. **Visualize** – Interactive Plotly charts:
   - S-Curve (cumulative progress over time)
   - Station-level progress comparison
   - Progress summary bar charts
4. **Download** – Export extracted data as:
   - **PDF** (formatted report with tables & charts)
   - **DOCX** (editable Word document with tables & charts)

## Optimized For

This parser is tuned for **LTA Singapore-style Monthly Progress Reports** (e.g., Contract J175D), but works generically for any PDF containing:
- Section 4.2 Progress Report tables
- Section 4.3 Key Date Status
- Appendix H Physical Progress S-Curve

## Tech Stack

| Layer | Technology |
|-------|------------|
| Language | **Python 3** |
| UI Framework | **Streamlit** |
| PDF Parsing | **pdfplumber** |
| Data Processing | **pandas** |
| Charts | **plotly** |
| PDF Export | **fpdf2** |
| DOCX Export | **python-docx** |

## Installation (UV — Recommended)

```bash
cd pdf_progress_parser

# One command — UV creates venv, resolves deps, and installs everything
uv sync
```

That's it. No `pip`, no `activate`, no manual steps.

### Why UV?
- **~10-100x faster** than pip (Rust-powered resolver)
- **Native lock file** (`uv.lock`) guarantees reproducible builds
- **No activation needed** — `uv run` handles the environment automatically
- **Global cache** — dependencies are cached system-wide, never re-downloaded

## Running the App

```bash
# Option 1: Using the provided script
./run.sh

# Option 2: Manual with UV
uv run streamlit run app.py
```

### Adding/updating dependencies

```bash
# Add a new package
uv add package-name

# Add a dev dependency
uv add --dev pytest

# Update lock file after editing pyproject.toml
uv sync
```

Then open your browser to **http://localhost:8501**.

## Project Structure

```
pdf_progress_parser/
├── app.py              # Streamlit UI (file upload, display, download)
├── parser.py           # PDF extraction logic (tables, text, metadata)
├── s_curve.py          # Plotly chart generation (S-curve & bar charts)
├── exporters.py        # PDF & DOCX export engines
├── requirements.txt    # Python dependencies
├── run.sh              # Convenience startup script
└── README.md           # This file
```

## How It Works

1. **PDF Upload** → Streamlit saves the file to a temp location.
2. **Parse** → `parser.py` uses `pdfplumber` to:
   - Extract all tables (progress summary, milestones, etc.)
   - Extract full text for regex-based metadata & overview extraction
   - Detect station-level S-curve data
3. **Display** → Streamlit renders:
   - Summary metrics (overall actual %, planned %, variance)
   - Data tables
   - Interactive Plotly charts
4. **Export** → `exporters.py` generates:
   - PDF via `fpdf2` with tables and embedded chart images
   - DOCX via `python-docx` with styled tables and images

## Customization

- **Parser tuning**: Edit `parser.py` to adjust regex patterns for different report formats.
- **Charts**: Edit `s_curve.py` to change colors, chart types, or add new visualizations.
- **Export layout**: Edit `exporters.py` to modify PDF/DOCX styling.

## Sample Output

For the sample PDF `J175D-CNCRD- JRL3-ZZ-W-PJM-RP-XXX-0017.pdf`, the app extracts:

| Description | Planned Early | Planned Late | Actual | Variance |
|-------------|--------------|--------------|--------|----------|
| Overall | 32.21% | 23.70% | 3.35% | -28.86% |
| Design | 89.24% | 78.56% | 23.16% | -66.08% |
| PMF | 51.45% | 46.66% | 4.90% | -46.55% |
| Installation | 15.51% | 0.80% | 0.00% | -15.51% |

## License

Internal use only.
