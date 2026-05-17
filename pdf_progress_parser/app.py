"""
Streamlit UI for PDF Progress Report Parser.
Run with: streamlit run app.py
"""
import io
import base64
import streamlit as st
import plotly.graph_objects as go

from parser import parse_pdf, ProgressReport
from s_curve import generate_s_curve, generate_station_progress_chart
from exporters import export_to_pdf, export_to_docx
import llm_chat

st.set_page_config(
    page_title="PDF Progress Report Parser",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)

# Custom CSS
st.markdown(
    """
    <style>
    .main-header {
        font-size: 2.2rem;
        font-weight: 700;
        color: #1f4e79;
        margin-bottom: 0.5rem;
    }
    .sub-header {
        font-size: 1.1rem;
        color: #555;
        margin-bottom: 1.5rem;
    }
    .metric-card {
        background-color: #f8f9fa;
        border-radius: 8px;
        padding: 1rem;
        border-left: 4px solid #1f4e79;
    }
    .slippage-alert {
        background-color: #fff3cd;
        border-left: 4px solid #ffc107;
        padding: 1rem;
        border-radius: 4px;
        color: #856404;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


def get_download_link(data: bytes, filename: str, mime: str, label: str) -> str:
    b64 = base64.b64encode(data).decode()
    return f'<a href="data:{mime};base64,{b64}" download="{filename}">{label}</a>'


# Sidebar
with st.sidebar:
    st.image("https://cdn-icons-png.flaticon.com/512/2911/2911228.png", width=80)
    st.title("PDF Parser")
    st.markdown("Extract progress reports & S-curves from project PDFs.")
    st.divider()
    st.markdown("**Supported PDFs:**")
    st.markdown("- LTA Monthly Progress Reports")
    st.markdown("- Contractor progress submissions")
    st.markdown("- Reports with S-curve appendices")
    st.divider()
    st.caption("v1.0 – Built with Streamlit + pdfplumber")

# Main header
st.markdown('<div class="main-header">📊 PDF Progress Report Parser</div>', unsafe_allow_html=True)
st.markdown(
    '<div class="sub-header">Upload a project monthly progress report PDF to extract progress data, '
    'generate S-curves, and download structured reports.</div>',
    unsafe_allow_html=True,
)

# Upload section
uploaded_file = st.file_uploader(
    "Upload PDF Document",
    type=["pdf"],
    accept_multiple_files=False,
    help="Select a Monthly Progress Report PDF (e.g., LTA Contract J175D style)",
)

if uploaded_file is not None:
    # Save to temp
    temp_path = "/tmp/uploaded_progress_report.pdf"
    with open(temp_path, "wb") as f:
        f.write(uploaded_file.getvalue())

    with st.spinner("🔍 Parsing PDF and extracting progress data..."):
        try:
            report: ProgressReport = parse_pdf(temp_path)
        except Exception as e:
            st.error(f"Failed to parse PDF: {e}")
            st.stop()

    info = report.info

    # Reset chat history when a new report is uploaded
    report_key = f"{info.contract_no}_{info.report_month}_{info.report_year}"
    if st.session_state.get("last_report_key") != report_key:
        st.session_state.chat_history = []
        st.session_state.last_report_key = report_key

    # Tabs
    tabs = st.tabs(["📋 Summary", "📈 S-Curve & Charts", "📅 Milestones", "📝 Overview Text", "💬 Ask AI", "⬇️ Download"])

    # ---------- TAB 1: Summary ----------
    with tabs[0]:
        st.subheader("Project Information")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Contract No", info.contract_no or "N/A")
        col2.metric("Report No", info.report_no or "N/A")
        col3.metric("Month", f"{info.report_month or 'N/A'} {info.report_year or ''}")
        col4.metric("Project Manager", info.project_manager or "N/A")

        st.divider()

        st.subheader("Progress Summary")
        if report.progress_summary:
            # Build DataFrame-like display
            summary_data = []
            overall_actual = 0.0
            overall_planned_early = 0.0
            overall_variance = 0.0
            for item in report.progress_summary:
                summary_data.append({
                    "Description": item.description,
                    "Planned Early (%)": item.planned_early,
                    "Planned Late (%)": item.planned_late,
                    "Actual (%)": item.actual,
                    "Variance": item.variance_early,
                    "Wks (Early)": item.weeks_ahead_behind_early,
                    "Wks (Late)": item.weeks_ahead_behind_late,
                })
                if item.description and "overall" in item.description.lower():
                    overall_actual = item.actual or 0.0
                    overall_planned_early = item.planned_early or 0.0
                    overall_variance = item.variance_early or 0.0

            st.dataframe(summary_data, use_container_width=True, hide_index=True)

            # Highlight cards
            st.divider()
            st.subheader("Key Metrics")
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Overall Actual", f"{overall_actual:.2f}%")
            c2.metric("Planned Early", f"{overall_planned_early:.2f}%")
            c3.metric("Variance", f"{overall_variance:.2f}%", delta=f"{overall_variance:.2f}%")
            c4.metric("Status", "Behind Schedule" if overall_variance < 0 else "On Track",
                      delta="Critical" if overall_variance < -20 else "Moderate" if overall_variance < 0 else "Good")

            if overall_variance < 0:
                st.markdown(
                    f'<div class="slippage-alert">⚠️ The project is behind schedule by '
                    f'{abs(overall_variance):.2f}% against planned early baseline '
                    f'({info.report_month} {info.report_year}).</div>',
                    unsafe_allow_html=True,
                )
        else:
            st.info("No progress summary table found in the PDF.")

    # ---------- TAB 2: S-Curve & Charts ----------
    with tabs[1]:
        st.subheader("S-Curve & Progress Visualization")

        fig = generate_s_curve(report.s_curve_monthly, report.progress_summary, report.info)
        st.plotly_chart(fig, use_container_width=True)

        if report.s_curve_station_data:
            station_fig = generate_station_progress_chart(report.s_curve_station_data)
            if station_fig:
                st.plotly_chart(station_fig, use_container_width=True)
        else:
            st.info("Station-level S-curve data not detected in this PDF.")

    # ---------- TAB 3: Milestones ----------
    with tabs[2]:
        st.subheader("Key Date Status / Milestones")
        if report.key_dates:
            milestone_data = []
            for m in report.key_dates:
                milestone_data.append({
                    "Category": m.category,
                    "S/N": m.sn,
                    "Description": m.description,
                    "Key Date": m.key_date,
                    "Target Date": m.target_date,
                    "Achieved Date": m.achieved_date,
                    "Forecast Date": m.forecast_date,
                })
            st.dataframe(milestone_data, use_container_width=True, hide_index=True)
        else:
            st.info("No milestone table found in the PDF.")

    # ---------- TAB 4: Overview Text ----------
    with tabs[3]:
        col_a, col_b = st.columns(2)
        with col_a:
            st.subheader("Current Progress (Reporting Month)")
            if report.overview_current:
                for item in report.overview_current[:30]:
                    st.markdown(f"- {item}")
            else:
                st.info("No overview bullets extracted.")
        with col_b:
            st.subheader("Planned Activities (Coming Month)")
            if report.overview_planned:
                for item in report.overview_planned[:30]:
                    st.markdown(f"- {item}")
            else:
                st.info("No planned activities extracted.")

    # ---------- TAB 5: Ask AI ----------
    with tabs[4]:
        st.subheader("💬 Ask AI about this Report")

        # Graceful degradation: if the user hits a quota limit, disable chat
        # but keep the rest of the app fully functional.
        llm_disabled = st.session_state.get("llm_disabled", False)
        llm_disable_reason = st.session_state.get("llm_disable_reason", "")

        if not llm_chat.is_configured():
            st.warning(
                "No LLM API key configured. To enable AI chat:\n\n"
                "1. Get a **free** API key from [Google AI Studio](https://aistudio.google.com/app/apikey) "
                "or [Groq](https://console.groq.com/keys)\n"
                "2. Add it to `.streamlit/secrets.toml` locally, or\n"
                "3. Paste it in **Settings → Secrets** on Streamlit Cloud\n\n"
                "```toml\n[llm]\ngoogle_api_key = \"YOUR_KEY_HERE\"\n"
                "groq_api_key = \"YOUR_KEY_HERE\"\n```"
            )
        elif llm_disabled:
            st.error(f"⚠️ {llm_disable_reason}")
            st.info(
                "The chat has been disabled because the LLM provider quota was reached. "
                "All other features (parsing, charts, export) continue to work normally."
            )
            if st.button("🔄 Retry Connection", use_container_width=True):
                st.session_state.llm_disabled = False
                st.session_state.llm_disable_reason = ""
                st.rerun()
        elif not report.raw_text:
            st.info("No text was extracted from this PDF to ask questions about.")
        else:
            # Initialize chat history in session state
            if "chat_history" not in st.session_state:
                st.session_state.chat_history = []

            # Display existing conversation
            for turn in st.session_state.chat_history:
                with st.chat_message("user"):
                    st.write(turn["question"])
                with st.chat_message("assistant"):
                    st.write(turn["answer"])

            # Input area
            user_q = st.chat_input(
                "e.g., What was the overall actual progress? What milestones are at risk?"
            )
            if user_q:
                with st.chat_message("user"):
                    st.write(user_q)

                with st.spinner("Thinking..."):
                    answer = llm_chat.ask_llm(
                        pdf_text=report.raw_text,
                        user_question=user_q,
                        chat_history=st.session_state.chat_history,
                    )

                # Detect quota exhaustion and disable chat gracefully
                if answer.startswith(llm_chat.QUOTA_EXCEEDED_PREFIX):
                    reason = answer.replace(llm_chat.QUOTA_EXCEEDED_PREFIX, "").strip()
                    st.session_state.llm_disabled = True
                    st.session_state.llm_disable_reason = reason
                    st.rerun()

                with st.chat_message("assistant"):
                    st.write(answer)

                st.session_state.chat_history.append(
                    {"question": user_q, "answer": answer}
                )
                st.rerun()

            st.divider()
            c1, c2, c3 = st.columns([1, 2, 3])
            with c1:
                if st.button("🗑️ Clear Chat", use_container_width=True):
                    st.session_state.chat_history = []
                    st.rerun()
            with c3:
                st.caption(
                    "Powered by Gemini / Groq. Answers are based solely on the uploaded PDF."
                )

    # ---------- TAB 6: Download ----------
    with tabs[5]:
        st.subheader("Download Extracted Report")
        st.markdown("Generate a structured report from the extracted data.")

        # Render charts to images for export
        s_curve_img = None
        station_img = None
        try:
            s_curve_img = fig.to_image(format="png", width=1200, height=600, scale=2)
        except Exception as e:
            st.warning(f"Could not render S-curve for export: {e}")

        if report.s_curve_station_data:
            try:
                sf = generate_station_progress_chart(report.s_curve_station_data)
                if sf:
                    station_img = sf.to_image(format="png", width=1200, height=500, scale=2)
            except Exception:
                pass

        report_dict = report.to_dict()

        col_d1, col_d2 = st.columns(2)

        with col_d1:
            st.markdown("#### PDF Export")
            if st.button("📄 Generate PDF", use_container_width=True):
                with st.spinner("Generating PDF..."):
                    try:
                        pdf_bytes = export_to_pdf(report_dict, s_curve_img or b"", station_img)
                        st.success("PDF generated!")
                        st.markdown(
                            get_download_link(
                                pdf_bytes,
                                f"{info.contract_no}_Progress_Report_{info.report_month}_{info.report_year}.pdf",
                                "application/pdf",
                                "⬇️ Click to Download PDF",
                            ),
                            unsafe_allow_html=True,
                        )
                    except Exception as e:
                        st.error(f"PDF generation failed: {e}")

        with col_d2:
            st.markdown("#### DOCX Export")
            if st.button("📝 Generate DOCX", use_container_width=True):
                with st.spinner("Generating DOCX..."):
                    try:
                        docx_bytes = export_to_docx(report_dict, s_curve_img or b"", station_img)
                        st.success("DOCX generated!")
                        st.markdown(
                            get_download_link(
                                docx_bytes,
                                f"{info.contract_no}_Progress_Report_{info.report_month}_{info.report_year}.docx",
                                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                "⬇️ Click to Download DOCX",
                            ),
                            unsafe_allow_html=True,
                        )
                    except Exception as e:
                        st.error(f"DOCX generation failed: {e}")

        st.divider()
        st.markdown("#### Raw Data (JSON Preview)")
        with st.expander("Show extracted JSON"):
            st.json(report_dict)

else:
    # No file uploaded yet
    st.info("👆 Please upload a PDF progress report to begin.")
    col1, col2, col3 = st.columns(3)
    with col1:
        st.markdown("**1. Upload**")
        st.markdown("Drag & drop your PDF into the uploader above.")
    with col2:
        st.markdown("**2. Extract**")
        st.markdown("The app parses tables, text, and S-curve data automatically.")
    with col3:
        st.markdown("**3. Download**")
        st.markdown("Export the structured report as PDF or DOCX.")

    st.divider()
    st.markdown("### Sample PDF Structure")
    st.markdown(
        "This parser is optimized for monthly progress reports containing: \n"
        "- Cover page with contract & report metadata\n"
        "- Section 4.2 Progress Report tables\n"
        "- Section 4.3 Key Date Status milestones\n"
        "- Appendix H Physical Progress S-Curve\n"
        "- Overview sections (1.1 & 1.2)"
    )
