"""
S-Curve chart generation using Plotly.
"""
from typing import Dict, List, Any, Optional
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd


def generate_s_curve(
    monthly_data: Dict[str, List[float]],
    progress_summary: List[Any],
    report_info: Any,
) -> go.Figure:
    """
    Generate an S-curve chart from progress data.
    Falls back to a summary bar+line chart if detailed monthly data is unavailable.
    """
    fig = go.Figure()

    months = []
    # Try to generate month labels from report info (Sep 2024 onwards is common for this contract)
    if report_info and hasattr(report_info, "report_month") and report_info.report_month:
        # Generate a sequence from project start to current+future
        start = pd.Timestamp("2024-09-01")
        end = pd.Timestamp("2028-09-01")
        months = pd.date_range(start, end, freq="MS").strftime("%b-%Y").tolist()
    else:
        months = [f"M{i+1}" for i in range(50)]

    has_monthly = bool(monthly_data)

    if has_monthly and "planned_early" in monthly_data:
        pe = monthly_data["planned_early"]
        x_pe = months[: len(pe)]
        fig.add_trace(
            go.Scatter(
                x=x_pe,
                y=pe,
                mode="lines+markers",
                name="Planned Early",
                line=dict(color="#2E86AB", width=3),
                marker=dict(size=6),
            )
        )

    if has_monthly and "planned_late" in monthly_data:
        pl = monthly_data["planned_late"]
        x_pl = months[: len(pl)]
        fig.add_trace(
            go.Scatter(
                x=x_pl,
                y=pl,
                mode="lines+markers",
                name="Planned Late",
                line=dict(color="#A23B72", width=3, dash="dash"),
                marker=dict(size=6),
            )
        )

    if has_monthly and "actual" in monthly_data:
        act = monthly_data["actual"]
        x_act = months[: len(act)]
        fig.add_trace(
            go.Scatter(
                x=x_act,
                y=act,
                mode="lines+markers",
                name="Actual",
                line=dict(color="#F18F01", width=4),
                marker=dict(size=8, symbol="diamond"),
            )
        )

    # If no detailed monthly data, create a summary chart from progress_summary
    if not has_monthly or not monthly_data.get("planned_early"):
        fig = make_subplots(
            rows=1, cols=2,
            subplot_titles=("Progress Summary (%)", "Variance Analysis"),
            specs=[[{"type": "bar"}, {"type": "bar"}]],
        )

        descriptions = [p.description for p in progress_summary if p.description]
        planned_early_vals = [p.planned_early or 0 for p in progress_summary]
        planned_late_vals = [p.planned_late or 0 for p in progress_summary]
        actual_vals = [p.actual or 0 for p in progress_summary]

        fig.add_trace(
            go.Bar(
                x=descriptions,
                y=planned_early_vals,
                name="Planned Early",
                marker_color="#2E86AB",
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Bar(
                x=descriptions,
                y=planned_late_vals,
                name="Planned Late",
                marker_color="#A23B72",
            ),
            row=1, col=1,
        )
        fig.add_trace(
            go.Bar(
                x=descriptions,
                y=actual_vals,
                name="Actual",
                marker_color="#F18F01",
            ),
            row=1, col=1,
        )

        variances = [p.variance_early or 0 for p in progress_summary]
        fig.add_trace(
            go.Bar(
                x=descriptions,
                y=variances,
                name="Variance (Early)",
                marker_color="#C73E1D",
            ),
            row=1, col=2,
        )

        fig.update_layout(
            barmode="group",
            title_text="Project Progress Summary (S-Curve Data Unavailable – Summary View)",
            height=500,
        )
        return fig

    # Full S-curve layout
    title = "Physical Progress S-Curve"
    if report_info and hasattr(report_info, "contract_no"):
        title = f"{report_info.contract_no} – {title}"
    if report_info and hasattr(report_info, "report_month"):
        title += f" ({report_info.report_month} {getattr(report_info, 'report_year', '')})"

    fig.update_layout(
        title=title,
        xaxis_title="Month",
        yaxis_title="Cumulative Progress (%)",
        yaxis=dict(range=[0, 105]),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=550,
        template="plotly_white",
        hovermode="x unified",
    )

    # Add a reference line at 100%
    fig.add_hline(y=100, line_dash="dot", line_color="gray", annotation_text="100%")

    return fig


def generate_station_progress_chart(station_data: List[Dict[str, Any]]) -> Optional[go.Figure]:
    if not station_data:
        return None

    df = pd.DataFrame(station_data)
    fig = go.Figure()

    fig.add_trace(
        go.Bar(
            x=df["station"],
            y=df["planned_early"],
            name="Planned Early",
            marker_color="#2E86AB",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["station"],
            y=df["planned_late"],
            name="Planned Late",
            marker_color="#A23B72",
        )
    )
    fig.add_trace(
        go.Bar(
            x=df["station"],
            y=df["actual"],
            name="Actual",
            marker_color="#F18F01",
        )
    )

    fig.update_layout(
        barmode="group",
        title="Station-Level Progress Breakdown",
        xaxis_title="Station",
        yaxis_title="Progress (%)",
        yaxis=dict(range=[0, 105]),
        height=450,
        template="plotly_white",
    )
    return fig
