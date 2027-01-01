"""
Upload Rainfall Data page (Stage 2).

Allows uploading ONE Excel (.xlsx / .xls) or CSV (.csv) rainfall file,
automatically detects Format A (Long), Format B (Annual), or Format C (Wide),
lets the user confirm or manually adjust column mappings, validates data
quality WITHOUT modifying or deleting any records, and loads the verified
dataset into the current Streamlit session.
"""

from __future__ import annotations

from datetime import datetime
import html
from typing import Dict, List, Optional

import pandas as pd
import streamlit as st

from utils.data_processing import (
    FORMAT_LABELS,
    build_dataset_metadata,
    detect_format_and_columns,
    get_file_extension,
    get_public_columns_df,
    list_excel_sheets,
    read_uploaded_table,
    save_uploaded_file,
    standardize_dataframe,
)
from utils.validation import validate_rainfall_data

NONE_OPTION = "— Not present / Skip —"


def _selectbox_with_default(
    label: str,
    options: List[str],
    default: Optional[str],
    key: str,
    required: bool = False,
    help_text: str = "",
) -> Optional[str]:
    """Render a selectbox that cleanly pre-selects a detected column if present."""
    choices = options if required else [NONE_OPTION] + options
    index = 0
    if default and default in choices:
        index = choices.index(default)
    selected = st.selectbox(label, options=choices, index=index, key=key, help=help_text)
    return None if selected == NONE_OPTION else selected


def _status_badge(status: str) -> str:
    colors = {
        "Pass": ("#065F46", "#D1FAE5"),
        "Warning": ("#92400E", "#FEF3C7"),
        "Error": ("#991B1B", "#FEE2E2"),
        "Info": ("#1E40AF", "#DBEAFE"),
    }
    fg, bg = colors.get(status, ("#334155", "#E2E8F0"))
    return f'<span style="color:{fg};background:{bg};padding:2px 9px;border-radius:12px;font-weight:600;font-size:0.82rem;">{status}</span>'


def render() -> None:
    """Render the Upload Rainfall Data page."""
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 2 &bull; Single-File Ingestion</div>
            <h1>Upload Rainfall Data</h1>
            <p>
                Upload <strong>one</strong> Excel (<code>.xlsx</code>, <code>.xls</code>) or
                CSV (<code>.csv</code>) file containing Lahore rainfall records.
                No separate shapefile, DEM, or station list is required.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Collapsible format guide (schema examples only — never loaded as real data)
    with st.expander("Supported Rainfall File Formats (Reference Guide)", expanded=False):
        t1, t2, t3 = st.tabs(["Format A: Long (Dated)", "Format B: Annual", "Format C: Wide (Years)"])
        with t1:
            st.caption("One row per station and date (daily or monthly observations). Coordinates are optional.")
            st.code("Station_Name | Longitude | Latitude | Date       | Rainfall_mm\nExample Stn  | 74.3587   | 31.5204  | 2023-07-01 | 215.4", language="text")
        with t2:
            st.caption("One row per station and year (annual totals). Coordinates are optional.")
            st.code("Station_Name | Longitude | Latitude | Year | Rainfall_mm\nExample Stn  | 74.3587   | 31.5204  | 2023 | 842.0", language="text")
        with t3:
            st.caption("One row per station with calendar years as separate column headers.")
            st.code("Station_Name | Longitude | Latitude | 2015  | 2016  | ... | 2025\nExample Stn  | 74.3587   | 31.5204  | 710.2 | 645.8 | ... | 802.1", language="text")

    # ------------------------------------------------------------------
    # Step 1: File Uploader
    # ------------------------------------------------------------------
    st.subheader("1. Select Rainfall File")
    uploaded_file = st.file_uploader(
        "Upload Excel (.xlsx, .xls) or CSV (.csv)",
        type=["xlsx", "xls", "csv"],
        help="This is the ONLY required dataset for the entire platform.",
    )

    if uploaded_file is None:
        if st.session_state.get("working_df") is not None:
            meta = st.session_state["dataset_meta"]
            st.success(
                f"Currently active dataset in session: **{meta['filename']}** "
                f"({meta['row_count']:,} rows, {meta['year_count']} year(s), {meta['station_count']} station(s)). "
                "Upload a new file above to replace it."
            )
            c1, c2 = st.columns(2)
            with c1:
                if st.button("Open Dashboard", type="primary"):
                    st.session_state["nav_page"] = "Dashboard"
                    st.rerun()
            with c2:
                if st.button("Inspect in Data Management"):
                    st.session_state["nav_page"] = "Data Management"
                    st.rerun()
        return

    file_bytes = uploaded_file.getvalue()
    filename = uploaded_file.name
    ext = get_file_extension(filename)

    # Sheet selection for Excel workbooks
    selected_sheet: Optional[str] = None
    if ext in (".xlsx", ".xls"):
        try:
            sheet_names = list_excel_sheets(file_bytes, filename)
        except ValueError as exc:
            st.error(str(exc))
            return
        if len(sheet_names) > 1:
            selected_sheet = st.selectbox(
                "Select Excel Worksheet",
                options=sheet_names,
                help="This workbook contains multiple sheets. Choose the sheet holding rainfall records.",
            )
        elif sheet_names:
            selected_sheet = sheet_names[0]

    # Read raw table
    try:
        with st.spinner("Reading uploaded file..."):
            raw_df = read_uploaded_table(file_bytes, filename, sheet_name=selected_sheet)
    except ValueError as exc:
        st.error(str(exc))
        return

    st.success(
        f"Loaded **{filename}**"
        f"{f' (sheet: **{selected_sheet}**)' if selected_sheet else ''}: "
        f"**{len(raw_df):,} rows** × **{len(raw_df.columns)} columns**."
    )

    with st.expander("Preview Raw Uploaded Data (First 20 Rows)", expanded=True):
        st.dataframe(raw_df.head(20), use_container_width=True)
        st.caption(f"Detected columns: {', '.join(raw_df.columns)}")

    # ------------------------------------------------------------------
    # Step 2: Automatic Format & Column Detection
    # ------------------------------------------------------------------
    st.markdown("---")
    st.subheader("2. Confirm Format & Column Mapping")

    detection = detect_format_and_columns(raw_df)
    conf_colors = {"high": "success", "medium": "warning", "low": "error"}
    conf_text = {
        "high": "High confidence automatic detection",
        "medium": "Medium confidence detection — please verify column selections below",
        "low": "Low confidence detection — please manually choose format and columns",
    }
    getattr(st, conf_colors[detection["confidence"]])(
        f"**{conf_text[detection['confidence']]}** — Suggested layout: **{FORMAT_LABELS[detection['format']]}**"
    )
    for note in detection["notes"]:
        st.caption(f"• {note}")

    columns_list = list(raw_df.columns)
    format_keys = ["long", "annual", "wide"]
    default_fmt_idx = format_keys.index(detection["format"])

    # Scope widget keys to file signature so changing files refreshes defaults cleanly
    file_sig = f"{filename}_{len(file_bytes)}_{selected_sheet or 'csv'}"

    selected_format = st.radio(
        "Dataset Structure",
        options=format_keys,
        index=default_fmt_idx,
        format_func=lambda k: FORMAT_LABELS[k],
        horizontal=True,
        key=f"fmt_{file_sig}",
    )

    st.markdown("##### Common Columns (Station & Optional Coordinates)")
    cm1, cm2, cm3 = st.columns(3)
    with cm1:
        station_col = _selectbox_with_default(
            "Station Name (optional)",
            columns_list,
            detection["mapping"].get("station_name"),
            key=f"stn_{file_sig}",
            help_text="Select the column identifying each rainfall station.",
        )
    with cm2:
        lon_col = _selectbox_with_default(
            "Longitude / X (optional)",
            columns_list,
            detection["mapping"].get("longitude"),
            key=f"lon_{file_sig}",
            help_text="WGS84 decimal degrees (e.g., ~74.35 for Lahore). Leave skipped if unavailable.",
        )
    with cm3:
        lat_col = _selectbox_with_default(
            "Latitude / Y (optional)",
            columns_list,
            detection["mapping"].get("latitude"),
            key=f"lat_{file_sig}",
            help_text="WGS84 decimal degrees (e.g., ~31.52 for Lahore). Leave skipped if unavailable.",
        )

    mapping: Dict[str, Optional[str]] = {
        "station_name": station_col,
        "longitude": lon_col,
        "latitude": lat_col,
        "date": None,
        "year": None,
        "month": None,
        "rainfall_mm": None,
    }
    selected_year_cols: List[str] = []

    st.markdown("##### Time & Rainfall Columns")
    if selected_format == "long":
        date_mode = st.radio(
            "How is time represented?",
            options=["Single Date Column", "Separate Year & Month Columns"],
            index=0 if (detection["mapping"].get("date") or not detection["mapping"].get("month")) else 1,
            horizontal=True,
            key=f"dmode_{file_sig}",
        )
        t1, t2, t3 = st.columns(3)
        if date_mode == "Single Date Column":
            with t1:
                mapping["date"] = _selectbox_with_default(
                    "Date Column *",
                    columns_list,
                    detection["mapping"].get("date"),
                    key=f"date_{file_sig}",
                    required=True,
                )
        else:
            with t1:
                mapping["year"] = _selectbox_with_default(
                    "Year Column *",
                    columns_list,
                    detection["mapping"].get("year"),
                    key=f"yr_long_{file_sig}",
                    required=True,
                )
            with t2:
                mapping["month"] = _selectbox_with_default(
                    "Month Column *",
                    columns_list,
                    detection["mapping"].get("month"),
                    key=f"mo_long_{file_sig}",
                    required=True,
                )
        with t3:
            mapping["rainfall_mm"] = _selectbox_with_default(
                "Rainfall (mm) Column *",
                columns_list,
                detection["mapping"].get("rainfall_mm"),
                key=f"rain_long_{file_sig}",
                required=True,
            )

    elif selected_format == "annual":
        a1, a2 = st.columns(2)
        with a1:
            mapping["year"] = _selectbox_with_default(
                "Year Column *",
                columns_list,
                detection["mapping"].get("year"),
                key=f"yr_ann_{file_sig}",
                required=True,
            )
        with a2:
            mapping["rainfall_mm"] = _selectbox_with_default(
                "Rainfall (mm) Column *",
                columns_list,
                detection["mapping"].get("rainfall_mm"),
                key=f"rain_ann_{file_sig}",
                required=True,
            )

    else:  # wide
        default_years = [c for c in detection["year_columns"] if c in columns_list]
        exclude_choices = {c for c in (station_col, lon_col, lat_col) if c}
        candidate_year_cols = [c for c in columns_list if c not in exclude_choices]
        valid_defaults = [c for c in default_years if c in candidate_year_cols]
        selected_year_cols = st.multiselect(
            "Select Year Columns to Unpivot *",
            options=candidate_year_cols,
            default=valid_defaults,
            key=f"ycols_{file_sig}",
            help="Each selected column will be converted into (Station, Year, Rainfall_mm) rows.",
        )

    # ------------------------------------------------------------------
    # Step 3: Live Standardization Preview & Non-Destructive Validation
    # ------------------------------------------------------------------
    st.markdown("---")
    st.subheader("3. Data-Quality Validation Summary")

    try:
        with st.spinner("Standardizing and validating rainfall records..."):
            standardized_df = standardize_dataframe(
                raw_df=raw_df,
                data_format=selected_format,
                mapping=mapping,
                year_columns=selected_year_cols,
            )
            metadata = build_dataset_metadata(
                standardized_df,
                filename=filename,
                data_format=selected_format,
                sheet_name=selected_sheet,
                has_station_col=(station_col is not None),
            )
            validation = validate_rainfall_data(
                standardized_df,
                data_format=selected_format,
                has_coordinates=metadata["has_coordinates"],
            )
    except ValueError as exc:
        st.warning(f"Column mapping incomplete: {exc}")
        return

    # Overall status banner
    if validation["overall_status"] == "good":
        st.success(validation["overall_message"])
    elif validation["overall_status"] == "warning":
        st.warning(validation["overall_message"])
    else:
        st.error(validation["overall_message"])

    # Quick validation metric cards
    m = validation["metrics"]
    q_cols = st.columns(6)
    q_cols[0].metric("Standardized Rows", f"{len(standardized_df):,}")
    q_cols[1].metric("Missing Rows", f"{m['missing_rows']:,}")
    q_cols[2].metric("Duplicates", f"{m['duplicates']:,}")
    q_cols[3].metric("Negative Rain", f"{m['negative_rainfall']:,}")
    q_cols[4].metric("Bad Dates/Years", f"{m['invalid_dates']:,}")
    q_cols[5].metric("Coord. Flags", f"{m['invalid_coordinates']:,}")

    # Validation check summary table with colored badges
    summary_rows_html = []
    for _, row in validation["summary_table"].iterrows():
        summary_rows_html.append(
            f"<tr>"
            f"<td><strong>{html.escape(str(row['Check']))}</strong></td>"
            f"<td>{_status_badge(row['Status'])}</td>"
            f"<td style='text-align:right;'>{row['Flagged Rows']:,}</td>"
            f"<td>{html.escape(str(row['Details']))}</td>"
            f"</tr>"
        )
    st.markdown(
        f"""
        <table class="ri-table">
            <thead>
                <tr><th>Validation Check</th><th>Status</th><th style="text-align:right;">Flagged Rows</th><th>Details</th></tr>
            </thead>
            <tbody>{''.join(summary_rows_html)}</tbody>
        </table>
        """,
        unsafe_allow_html=True,
    )

    st.caption(
        "No rows have been deleted or modified. Review any flagged records inside "
        "**Data Management** after loading."
    )

    # Preview standardized data
    with st.expander("Preview Standardized Rainfall Table (First 25 Rows)", expanded=False):
        st.dataframe(get_public_columns_df(standardized_df).head(25), use_container_width=True)

    # ------------------------------------------------------------------
    # Step 4: Confirm & Load into Session
    # ------------------------------------------------------------------
    st.markdown("---")
    btn_col1, btn_col2 = st.columns([2, 3])
    with btn_col1:
        confirm = st.button(
            "Confirm & Load Dataset into Session",
            type="primary",
            use_container_width=True,
        )
    with btn_col2:
        st.caption(
            "Saves a copy inside `data/uploads/` and activates this dataset "
            "across the Dashboard, Data Management, and all upcoming analysis modules."
        )

    if confirm:
        saved_path = save_uploaded_file(file_bytes, filename)
        st.session_state["raw_df"] = raw_df.copy()
        st.session_state["standardized_original_df"] = standardized_df.copy()
        st.session_state["working_df"] = standardized_df.copy()
        st.session_state["dataset_meta"] = metadata
        st.session_state["validation_report"] = validation
        st.session_state["column_mapping"] = mapping
        st.session_state["saved_upload_path"] = str(saved_path)
        st.session_state["cleaning_log"] = [
            {
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "Action": "Dataset Uploaded & Loaded",
                "Details": (
                    f"{filename} ({metadata['format_label']}), "
                    f"{len(standardized_df):,} rows standardized without modifications."
                ),
            }
        ]
        st.success(
            f"**{filename}** is now active in this session! "
            "Use the sidebar or buttons below to view the Dashboard or inspect quality issues."
        )
        nav_c1, nav_c2 = st.columns(2)
        with nav_c1:
            if st.button("Go to Dashboard", key="after_upload_dash"):
                st.session_state["nav_page"] = "Dashboard"
                st.rerun()
        with nav_c2:
            if st.button("Open Data Management", key="after_upload_dm"):
                st.session_state["nav_page"] = "Data Management"
                st.rerun()
