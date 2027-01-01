"""
Dashboard page for Rainfall Intelligence – Lahore (Stage 1).

Displays real-time KPIs and interactive Plotly charts derived strictly from
the user's uploaded rainfall dataset. Never displays fabricated statistics
or sample data as real observations.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from utils.data_processing import MONTH_LABELS

# Consistent scientific blue-and-white color palette
PRIMARY_BLUE = "#0B5FA5"
SECONDARY_BLUE = "#1E88E5"
SKY_BLUE = "#38BDF8"
DEEP_NAVY = "#102A43"
ACCENT_ORANGE = "#D97706"


def _apply_chart_theme(fig: go.Figure, height: int = 360) -> go.Figure:
    """Apply clean scientific typography and blue-white styling to Plotly figures."""
    fig.update_layout(
        height=height,
        template="plotly_white",
        font=dict(family="Segoe UI, Roboto, Arial, sans-serif", color=DEEP_NAVY, size=12),
        title_font=dict(size=15, color=DEEP_NAVY),
        paper_bgcolor="#FFFFFF",
        plot_bgcolor="#F9FCFF",
        margin=dict(l=40, r=24, t=52, b=40),
        hoverlabel=dict(bgcolor="#FFFFFF", bordercolor=PRIMARY_BLUE, font_color=DEEP_NAVY),
        xaxis=dict(showgrid=False, linecolor="#CBD5E1"),
        yaxis=dict(showgrid=True, gridcolor="#E2E8F0", linecolor="#CBD5E1"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    return fig


def _render_kpi_card(label: str, value: str, subtitle: str = "") -> str:
    """Return HTML markup for a clean white-and-blue scientific KPI card."""
    sub_html = f'<div class="ri-kpi-sub">{subtitle}</div>' if subtitle else ""
    return (
        f'<div class="ri-kpi-card">'
        f'  <div class="ri-kpi-label">{label}</div>'
        f'  <div class="ri-kpi-value">{value}</div>'
        f'  {sub_html}'
        f'</div>'
    )


def _render_empty_state() -> None:
    """Shown when no rainfall file has been uploaded in the current session."""
    st.markdown(
        """
        <div class="ri-hero">
            <div class="ri-hero-badge">Climate Research &amp; GIS Analytics Platform</div>
            <h1>Rainfall Intelligence – Lahore</h1>
            <p>
                Analyze historical rainfall records, detect statistically tested trends,
                generate spatial interpolation surfaces, and run machine-learning rainfall
                estimates for Lahore, Pakistan — starting from <strong>a single Excel or CSV file</strong>.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.info(
        "**No rainfall dataset loaded yet.** This dashboard never displays sample or "
        "invented statistics as real observations. Upload your rainfall file to activate "
        "KPIs, interactive charts, and data-quality diagnostics."
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown(
            """
            <div class="ri-info-card">
                <h4>1. Single-File Upload</h4>
                <p>Upload one <code>.xlsx</code>, <code>.xls</code>, or <code>.csv</code> file.
                No shapefiles, DEM, LULC, or soil datasets are required.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c2:
        st.markdown(
            """
            <div class="ri-info-card">
                <h4>2. Flexible Formats</h4>
                <p>Automatically detects <strong>Long</strong> (Date), <strong>Annual</strong> (Year),
                and <strong>Wide</strong> (2015–2025 columns) layouts with manual override.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
    with c3:
        st.markdown(
            """
            <div class="ri-info-card">
                <h4>3. Transparent Science</h4>
                <p>Non-destructive validation flags missing rows, duplicates, bad coordinates,
                and outliers without silently altering your data.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.markdown("<div style='height: 12px;'></div>", unsafe_allow_html=True)
    if st.button("Upload Rainfall Data", type="primary", use_container_width=False):
        st.session_state["nav_page"] = "Upload Rainfall Data"
        st.rerun()

    st.markdown("---")
    st.subheader("Platform Capabilities Roadmap")
    roadmap_df = pd.DataFrame(
        [
            {"Module": "Dashboard & Navigation", "Stage": "Stage 1", "Status": "Active"},
            {"Module": "Upload, Detection & Data Management", "Stage": "Stage 2", "Status": "Active"},
            {"Module": "Historical & Trend Analysis (Mann-Kendall, Sen's Slope)", "Stage": "Stage 3", "Status": "Planned"},
            {"Module": "GIS Mapping & Spatial Interpolation (IDW, Spline, Kriging)", "Stage": "Stage 4", "Status": "Planned"},
            {"Module": "AI Rainfall Prediction (Chronological ML Models)", "Stage": "Stage 5", "Status": "Planned"},
            {"Module": "AI Rainfall Assistant & PDF Research Reports", "Stage": "Stage 6", "Status": "Planned"},
        ]
    )
    st.dataframe(roadmap_df, use_container_width=True, hide_index=True)


def render() -> None:
    """Render the main Dashboard page."""
    working_df: pd.DataFrame | None = st.session_state.get("working_df")
    metadata: dict | None = st.session_state.get("dataset_meta")
    validation: dict | None = st.session_state.get("validation_report")

    if working_df is None or metadata is None:
        _render_empty_state()
        return

    # Header banner for active dataset
    st.markdown(
        f"""
        <div class="ri-page-header">
            <div class="ri-hero-badge">Active Dataset &bull; {metadata['temporal_resolution']} Resolution</div>
            <h1>Rainfall Intelligence Dashboard</h1>
            <p>
                Source file: <strong>{metadata['filename']}</strong>
                {f" (Sheet: <strong>{metadata['sheet_name']}</strong>)" if metadata.get('sheet_name') else ""}
                &nbsp;|&nbsp; Format: <strong>{metadata['format_label']}</strong>
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Alert banner if validation detected warnings or errors
    if validation:
        if validation["overall_status"] == "error":
            st.error(
                f"Data Quality Alert: {validation['overall_message']} "
                "Open **Data Management** to inspect flagged rows."
            )
        elif validation["overall_status"] == "warning":
            st.warning(
                f"Data Quality Notice: {validation['overall_message']} "
                "You can review details in **Data Management**."
            )

    if not metadata.get("has_coordinates", False):
        st.info(
            "Spatial coordinates (Longitude/Latitude) are not available in this dataset. "
            "Statistical analysis is active, while GIS mapping and interpolation will be disabled."
        )

    # ------------------------------------------------------------------
    # Interactive Filters
    # ------------------------------------------------------------------
    with st.expander("Filter Dashboard View", expanded=True):
        f_col1, f_col2, f_col3 = st.columns(3)

        # Year filter
        all_years = sorted(working_df["year"].dropna().astype(int).unique().tolist())
        selected_years = all_years
        with f_col1:
            if len(all_years) >= 2:
                yr_range = st.slider(
                    "Year Range",
                    min_value=min(all_years),
                    max_value=max(all_years),
                    value=(min(all_years), max(all_years)),
                    step=1,
                )
                selected_years = [y for y in all_years if yr_range[0] <= y <= yr_range[1]]
            elif len(all_years) == 1:
                st.selectbox("Year", options=all_years, disabled=True)
                selected_years = all_years
            else:
                st.caption("No valid years available to filter.")

        # Month filter (only active if dataset contains month values)
        available_months = sorted(working_df["month"].dropna().astype(int).unique().tolist())
        selected_months = available_months
        with f_col2:
            if available_months:
                month_options = [MONTH_LABELS[m] for m in available_months]
                chosen_labels = st.multiselect(
                    "Months",
                    options=month_options,
                    default=month_options,
                    help="Filter charts and KPIs by specific calendar months.",
                )
                label_to_num = {v: k for k, v in MONTH_LABELS.items()}
                selected_months = [label_to_num[lbl] for lbl in chosen_labels]
            else:
                st.text_input("Months", value="Annual dataset (no monthly column)", disabled=True)

        # Station filter
        all_stations = sorted(working_df["station_name"].dropna().astype(str).unique().tolist())
        selected_stations = all_stations
        with f_col3:
            if all_stations:
                selected_stations = st.multiselect(
                    "Stations",
                    options=all_stations,
                    default=all_stations,
                    help="Select one or more monitoring stations.",
                )
            else:
                st.text_input("Stations", value="No station names detected", disabled=True)

    # Apply filters safely
    filtered = working_df.copy()
    if all_years:
        filtered = filtered[filtered["year"].isna() | filtered["year"].isin(selected_years)]
    if available_months:
        if not selected_months:
            st.warning("Please select at least one month to display statistics.")
            return
        filtered = filtered[filtered["month"].isin(selected_months)]
    if all_stations:
        if not selected_stations:
            st.warning("Please select at least one station to display statistics.")
            return
        filtered = filtered[filtered["station_name"].astype(str).isin(selected_stations)]

    numeric_rain = filtered["rainfall_mm"].dropna()
    if numeric_rain.empty:
        st.warning("No valid numeric rainfall values match the current filters.")
        return

    # ------------------------------------------------------------------
    # KPI Summary Cards (7 required metrics)
    # ------------------------------------------------------------------
    total_rain = float(numeric_rain.sum())
    avg_rain = float(numeric_rain.mean())
    max_rain = float(numeric_rain.max())
    min_rain = float(numeric_rain.min())
    n_stations = int(filtered["station_name"].dropna().nunique()) if metadata.get("has_station_col", True) else 0
    n_years = int(filtered["year"].dropna().nunique())

    if filtered["date"].notna().any():
        latest_obs = filtered["date"].dropna().max().strftime("%Y-%m-%d")
    elif n_years > 0:
        latest_obs = str(int(filtered["year"].dropna().max()))
    else:
        latest_obs = "N/A"

    row1 = st.columns(4)
    row1[0].markdown(
        _render_kpi_card("Total Rainfall", f"{total_rain:,.1f} mm", f"Sum across {len(numeric_rain):,} valid records"),
        unsafe_allow_html=True,
    )
    row1[1].markdown(
        _render_kpi_card("Average Rainfall", f"{avg_rain:,.1f} mm", "Mean per observation"),
        unsafe_allow_html=True,
    )
    row1[2].markdown(
        _render_kpi_card("Maximum Rainfall", f"{max_rain:,.1f} mm", "Highest single record"),
        unsafe_allow_html=True,
    )
    row1[3].markdown(
        _render_kpi_card("Minimum Rainfall", f"{min_rain:,.1f} mm", "Lowest single record"),
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height: 10px;'></div>", unsafe_allow_html=True)
    row2 = st.columns(3)
    row2[0].markdown(
        _render_kpi_card("Monitoring Stations", f"{n_stations}", "Unique stations in filter"),
        unsafe_allow_html=True,
    )
    row2[1].markdown(
        _render_kpi_card("Years Available", f"{n_years}", (
            f"{int(filtered['year'].dropna().min())} – {int(filtered['year'].dropna().max())}"
            if n_years > 0 else "No year column"
        )),
        unsafe_allow_html=True,
    )
    row2[2].markdown(
        _render_kpi_card("Latest Observation", latest_obs, "Most recent valid record"),
        unsafe_allow_html=True,
    )

    st.markdown("<div style='height: 18px;'></div>", unsafe_allow_html=True)

    # ------------------------------------------------------------------
    # Prepare aggregated series for charts
    # ------------------------------------------------------------------
    # Note: When multiple stations exist, average across stations per year shows
    # representative Lahore annual rainfall while total sums all station readings.
    valid_yr_df = filtered.dropna(subset=["year", "rainfall_mm"]).copy()
    annual_stats = pd.DataFrame()
    if not valid_yr_df.empty:
        valid_yr_df["year"] = valid_yr_df["year"].astype(int)
        per_station_year = (
            valid_yr_df.groupby(["year", "station_name"], as_index=False)["rainfall_mm"].sum()
        )
        annual_stats = (
            per_station_year.groupby("year", as_index=False)
            .agg(
                total_mm=("rainfall_mm", "sum"),
                mean_station_mm=("rainfall_mm", "mean"),
                station_count=("station_name", "nunique"),
            )
            .sort_values("year")
        )

    # ------------------------------------------------------------------
    # Row 1 Charts: Annual Rainfall + Monthly Rainfall
    # ------------------------------------------------------------------
    col_left, col_right = st.columns(2)

    with col_left:
        if not annual_stats.empty:
            y_col = "mean_station_mm" if n_stations > 1 else "total_mm"
            y_label = "Mean Station Rainfall (mm/yr)" if n_stations > 1 else "Annual Rainfall (mm)"
            title_txt = (
                "Annual Rainfall (Mean Across Selected Stations)"
                if n_stations > 1
                else "Annual Total Rainfall"
            )
            fig_annual = px.bar(
                annual_stats,
                x="year",
                y=y_col,
                text_auto=".0f",
                labels={"year": "Year", y_col: y_label},
                title=title_txt,
                color=y_col,
                color_continuous_scale=["#93C5FD", SECONDARY_BLUE, PRIMARY_BLUE],
            )
            fig_annual.update_layout(coloraxis_showscale=False)
            fig_annual.update_traces(
                textposition="outside",
                hovertemplate="<b>Year %{x}</b><br>Rainfall: %{y:,.1f} mm<extra></extra>",
            )
            st.plotly_chart(_apply_chart_theme(fig_annual), use_container_width=True)
        else:
            st.info("Annual chart requires valid Year and Rainfall values.")

    with col_right:
        valid_mo_df = filtered.dropna(subset=["month", "rainfall_mm"]).copy()
        if not valid_mo_df.empty:
            valid_mo_df["month"] = valid_mo_df["month"].astype(int)
            # Sum per year-station-month first so daily records aggregate to monthly totals
            if valid_mo_df["year"].notna().any():
                monthly_totals = (
                    valid_mo_df.dropna(subset=["year"])
                    .groupby(["year", "station_name", "month"], as_index=False)["rainfall_mm"]
                    .sum()
                )
            else:
                monthly_totals = valid_mo_df.groupby(["station_name", "month"], as_index=False)["rainfall_mm"].sum()

            monthly_agg = (
                monthly_totals.groupby(["month"], as_index=False)["rainfall_mm"]
                .mean()
                .sort_values("month")
            )
            monthly_agg["month_name"] = monthly_agg["month"].map(MONTH_LABELS)
            fig_monthly = px.bar(
                monthly_agg,
                x="month_name",
                y="rainfall_mm",
                labels={"month_name": "Month", "rainfall_mm": "Mean Rainfall (mm)"},
                title="Monthly Rainfall Pattern (Mean)",
                color="rainfall_mm",
                color_continuous_scale=["#BAE6FD", "#0284C7", PRIMARY_BLUE],
            )
            fig_monthly.update_layout(coloraxis_showscale=False)
            fig_monthly.update_traces(
                hovertemplate="<b>%{x}</b><br>Mean Rainfall: %{y:,.1f} mm<extra></extra>"
            )
            st.plotly_chart(_apply_chart_theme(fig_monthly), use_container_width=True)
        else:
            st.markdown(
                """
                <div class="ri-chart-placeholder">
                    <h4>Monthly Rainfall Chart Unavailable</h4>
                    <p>This dataset does not contain monthly or daily dates (annual values only).
                    Upload a Format A (dated) file to unlock monthly and seasonal patterns.</p>
                </div>
                """,
                unsafe_allow_html=True,
            )

    # ------------------------------------------------------------------
    # Row 2 Charts: Station-wise Comparison + Distribution
    # ------------------------------------------------------------------
    col_l2, col_r2 = st.columns(2)

    with col_l2:
        station_df = filtered.dropna(subset=["rainfall_mm"]).copy()
        if metadata.get("has_station_col", True) and not station_df.empty:
            stn_agg = (
                station_df.groupby("station_name", as_index=False)
                .agg(total_mm=("rainfall_mm", "sum"), mean_mm=("rainfall_mm", "mean"))
                .sort_values("total_mm", ascending=True)
            )
            fig_stn = px.bar(
                stn_agg,
                x="total_mm",
                y="station_name",
                orientation="h",
                labels={"total_mm": "Total Recorded Rainfall (mm)", "station_name": "Station"},
                title="Station-wise Rainfall Comparison (Total)",
                color="total_mm",
                color_continuous_scale=["#BFDBFE", PRIMARY_BLUE],
            )
            fig_stn.update_layout(coloraxis_showscale=False)
            fig_stn.update_traces(
                hovertemplate="<b>%{y}</b><br>Total: %{x:,.1f} mm<extra></extra>"
            )
            chart_h = max(360, min(620, 42 * len(stn_agg) + 110))
            st.plotly_chart(_apply_chart_theme(fig_stn, height=chart_h), use_container_width=True)
        else:
            st.info("No station column detected for station-wise comparison.")

    with col_r2:
        fig_dist = px.histogram(
            filtered.dropna(subset=["rainfall_mm"]),
            x="rainfall_mm",
            nbins=min(30, max(8, int(np.sqrt(len(numeric_rain))))),
            marginal="box",
            labels={"rainfall_mm": "Rainfall (mm)", "count": "Number of Records"},
            title="Rainfall Distribution (Histogram & Box Plot)",
            color_discrete_sequence=[SECONDARY_BLUE],
        )
        fig_dist.update_traces(opacity=0.88)
        st.plotly_chart(_apply_chart_theme(fig_dist), use_container_width=True)

    # ------------------------------------------------------------------
    # Row 3 Chart: Exploratory Rainfall Trend Chart
    # ------------------------------------------------------------------
    if not annual_stats.empty:
        y_col = "mean_station_mm" if n_stations > 1 else "total_mm"
        y_label = "Mean Station Rainfall (mm/yr)" if n_stations > 1 else "Annual Rainfall (mm)"
        fig_trend = go.Figure()
        fig_trend.add_trace(
            go.Scatter(
                x=annual_stats["year"],
                y=annual_stats[y_col],
                mode="lines+markers",
                name="Observed Annual Rainfall",
                line=dict(color=PRIMARY_BLUE, width=2.8),
                marker=dict(size=8, color=SKY_BLUE, line=dict(color=PRIMARY_BLUE, width=1.5)),
                hovertemplate="<b>Year %{x}</b><br>Rainfall: %{y:,.1f} mm<extra></extra>",
            )
        )

        # Add simple linear visual fit only when at least 3 years exist
        if len(annual_stats) >= 3:
            x_vals = annual_stats["year"].to_numpy(dtype=float)
            y_vals = annual_stats[y_col].to_numpy(dtype=float)
            slope, intercept = np.polyfit(x_vals, y_vals, 1)
            trend_y = slope * x_vals + intercept
            fig_trend.add_trace(
                go.Scatter(
                    x=annual_stats["year"],
                    y=trend_y,
                    mode="lines",
                    name=f"Exploratory Linear Fit ({slope:+.2f} mm/yr)",
                    line=dict(color=ACCENT_ORANGE, width=2.2, dash="dash"),
                    hovertemplate="<b>Year %{x}</b><br>Fit: %{y:,.1f} mm<extra></extra>",
                )
            )

        fig_trend.update_layout(
            title="Annual Rainfall Trend Overview",
            xaxis_title="Year",
            yaxis_title=y_label,
        )
        st.plotly_chart(_apply_chart_theme(fig_trend, height=370), use_container_width=True)
        st.caption(
            "Note: The dashed line is an exploratory linear regression fit for visual reference only. "
            "Formal statistical significance testing (Mann-Kendall test & Sen's slope) will be provided "
            "in the **Rainfall Trend Analysis** module (Stage 3)."
        )
