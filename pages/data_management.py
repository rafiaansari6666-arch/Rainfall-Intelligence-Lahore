"""
Data Management page (Stage 2).

Provides transparent, user-controlled inspection of uploaded rainfall data:
  - Dataset metadata summary
  - Detailed viewer for every validation issue category
  - Explicit (never silent) cleaning actions with full audit log
  - One-click reset back to the untouched original uploaded dataset
  - Exports: Cleaned CSV & Processed Excel workbook (.xlsx)
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict

import pandas as pd
import streamlit as st

from utils.data_processing import (
    build_dataset_metadata,
    dataframe_to_csv_bytes,
    dataframe_to_excel_bytes,
    get_public_columns_df,
)
from utils.validation import validate_rainfall_data


def _log_action(action: str, details: str) -> None:
    """Append a user-initiated action entry to the session audit log."""
    log = st.session_state.setdefault("cleaning_log", [])
    log.append(
        {
            "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "Action": action,
            "Details": details,
        }
    )


def _refresh_metadata_and_validation(updated_df: pd.DataFrame) -> None:
    """Recompute metadata and validation report after an explicit cleaning action."""
    old_meta = st.session_state["dataset_meta"]
    new_meta = build_dataset_metadata(
        updated_df,
        filename=old_meta["filename"],
        data_format=old_meta["format"],
        sheet_name=old_meta.get("sheet_name"),
        has_station_col=old_meta.get("has_station_col", True),
    )
    new_validation = validate_rainfall_data(
        updated_df,
        data_format=new_meta["format"],
        has_coordinates=new_meta["has_coordinates"],
    )
    st.session_state["working_df"] = updated_df
    st.session_state["dataset_meta"] = new_meta
    st.session_state["validation_report"] = new_validation


def _build_station_summary(df: pd.DataFrame) -> pd.DataFrame:
    """Return a lightweight station summary sheet for Excel export."""
    valid = df.dropna(subset=["rainfall_mm"])
    if valid.empty:
        return pd.DataFrame()
    return (
        valid.groupby("station_name", as_index=False)
        .agg(
            Records=("rainfall_mm", "count"),
            Total_Rainfall_mm=("rainfall_mm", "sum"),
            Mean_Rainfall_mm=("rainfall_mm", "mean"),
            Min_Rainfall_mm=("rainfall_mm", "min"),
            Max_Rainfall_mm=("rainfall_mm", "max"),
        )
        .sort_values("Total_Rainfall_mm", ascending=False)
    )


def render() -> None:
    """Render the Data Management page."""
    st.markdown(
        """
        <div class="ri-page-header">
            <div class="ri-hero-badge">Stage 2 &bull; Quality Review &amp; Exports</div>
            <h1>Data Management</h1>
            <p>
                Inspect data-quality findings, apply explicit user-approved cleaning actions,
                audit every change, and download your processed rainfall dataset.
            </p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    working_df: pd.DataFrame | None = st.session_state.get("working_df")
    meta: Dict[str, Any] | None = st.session_state.get("dataset_meta")
    validation: Dict[str, Any] | None = st.session_state.get("validation_report")

    if working_df is None or meta is None or validation is None:
        st.info("No rainfall dataset is currently loaded in this session.")
        if st.button("Upload Rainfall Data", type="primary"):
            st.session_state["nav_page"] = "Upload Rainfall Data"
            st.rerun()
        return

    # ------------------------------------------------------------------
    # Dataset Overview
    # ------------------------------------------------------------------
    st.subheader("Active Dataset Summary")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Records", f"{meta['row_count']:,}")
    c2.metric("Valid Rainfall", f"{meta['valid_rainfall_count']:,}")
    c3.metric("Stations", f"{meta['station_count']:,}")
    c4.metric(
        "Years",
        f"{meta['year_min']}–{meta['year_max']}" if meta["year_count"] else "N/A",
    )
    c5.metric("Coordinates", "Available" if meta["has_coordinates"] else "Missing")

    st.caption(
        f"File: **{meta['filename']}** | Format: **{meta['format_label']}** | "
        f"Resolution: **{meta['temporal_resolution']}** | "
        f"Saved copy: `{st.session_state.get('saved_upload_path', 'Session memory')}`"
    )

    # ------------------------------------------------------------------
    # Validation Issue Explorer
    # ------------------------------------------------------------------
    st.markdown("---")
    st.subheader("Data-Quality Issue Inspector")
    st.dataframe(validation["summary_table"], use_container_width=True, hide_index=True)

    issues = validation["issues"]
    tabs = st.tabs(
        [
            f"Missing ({len(issues['missing_values'])})",
            f"Duplicates ({len(issues['duplicates'])})",
            f"Coordinates ({len(issues['invalid_coordinates'])})",
            f"Negative ({len(issues['negative_rainfall'])})",
            f"Bad Dates ({len(issues['invalid_dates'])})",
            f"Non-Numeric ({len(issues['non_numeric_rainfall'])})",
            f"Outliers ({len(issues['unusual_rainfall'])})",
        ]
    )

    tab_notes = [
        ("missing_values", "Rows containing missing values in key columns. Review before deciding whether to keep or exclude."),
        ("duplicates", "Rows sharing identical station and date/year keys."),
        ("invalid_coordinates", "Rows with non-numeric, out-of-range, partial, likely swapped, or >100 km-from-Lahore coordinates."),
        ("negative_rainfall", "Rainfall values below 0 mm, which are physically impossible."),
        ("invalid_dates", "Raw date or year values that could not be parsed cleanly."),
        ("non_numeric_rainfall", "Text cells inside the rainfall column (e.g., 'Trace', 'N/A', '--') converted to missing."),
        ("unusual_rainfall", "Statistical upper outliers (above Q3 + 3×IQR). NOTE: Extreme readings during Lahore monsoon cloudbursts may be genuine observations!"),
    ]

    for tab, (key, caption_txt) in zip(tabs, tab_notes):
        with tab:
            st.caption(caption_txt)
            issue_df = issues.get(key, pd.DataFrame())
            if issue_df.empty:
                st.success("No flagged records in this category.")
            else:
                st.dataframe(issue_df, use_container_width=True, hide_index=True)

    # ------------------------------------------------------------------
    # Explicit User-Approved Cleaning Actions (Never Silent!)
    # ------------------------------------------------------------------
    st.markdown("---")
    st.subheader("Explicit Data Cleaning Controls")
    st.caption(
        "The application never alters your uploaded file automatically. Use the controls below "
        "only if you want to apply a specific action to the current working copy. "
        "You can reset to the original uploaded data at any time."
    )

    m = validation["metrics"]
    col_a, col_b, col_c = st.columns(3)

    with col_a:
        if st.button(
            f"Drop Negative Rainfall ({m['negative_rainfall']})",
            disabled=(m["negative_rainfall"] == 0),
            use_container_width=True,
        ):
            before = len(working_df)
            updated = working_df[~(working_df["rainfall_mm"].notna() & (working_df["rainfall_mm"] < 0))].reset_index(drop=True)
            _refresh_metadata_and_validation(updated)
            _log_action("Drop Negative Rainfall", f"Removed {before - len(updated)} row(s) with rainfall < 0 mm.")
            st.rerun()

        if st.button(
            f"Drop Missing Rainfall Rows ({int(working_df['rainfall_mm'].isna().sum())})",
            disabled=(int(working_df["rainfall_mm"].isna().sum()) == 0),
            use_container_width=True,
        ):
            before = len(working_df)
            updated = working_df.dropna(subset=["rainfall_mm"]).reset_index(drop=True)
            _refresh_metadata_and_validation(updated)
            _log_action("Drop Missing Rainfall", f"Removed {before - len(updated)} row(s) with missing rainfall values.")
            st.rerun()

    with col_b:
        dup_key = (
            ["station_name", "date"]
            if (meta["format"] == "long" and working_df["date"].notna().any())
            else (["station_name", "year", "month"] if (meta["format"] == "long" and working_df["month"].notna().any()) else ["station_name", "year"])
        )
        if st.button(
            f"Keep First of Duplicates ({m['duplicates']})",
            disabled=(m["duplicates"] == 0),
            use_container_width=True,
        ):
            before = len(working_df)
            updated = working_df.drop_duplicates(subset=dup_key, keep="first").reset_index(drop=True)
            _refresh_metadata_and_validation(updated)
            _log_action("Deduplicate (Keep First)", f"Removed {before - len(updated)} duplicate row(s) on {dup_key}.")
            st.rerun()

        if st.button(
            f"Drop Bad Date/Year Rows ({m['invalid_dates']})",
            disabled=(m["invalid_dates"] == 0),
            use_container_width=True,
        ):
            before = len(working_df)
            if meta["format"] == "long":
                updated = working_df[working_df["year"].notna() & working_df["month"].notna()].reset_index(drop=True)
            else:
                updated = working_df[working_df["year"].notna()].reset_index(drop=True)
            _refresh_metadata_and_validation(updated)
            _log_action("Drop Invalid Dates", f"Removed {before - len(updated)} row(s) with unparseable date/year values.")
            st.rerun()

    with col_c:
        if st.button(
            "Trim Station Name Whitespace",
            disabled=(not meta.get("has_station_col", True)),
            use_container_width=True,
        ):
            updated = working_df.copy()
            updated["station_name"] = (
                updated["station_name"].astype("string").str.strip().str.replace(r"\s+", " ", regex=True)
            )
            _refresh_metadata_and_validation(updated)
            _log_action("Normalize Station Names", "Collapsed repeated spaces and trimmed outer whitespace.")
            st.rerun()

        if st.button(
            "Swap Longitude & Latitude",
            disabled=(not meta["has_coordinates"]),
            help="Use only if Latitude and Longitude columns were accidentally reversed in the source file.",
            use_container_width=True,
        ):
            updated = working_df.copy()
            updated["longitude"], updated["latitude"] = updated["latitude"].copy(), updated["longitude"].copy()
            updated["_raw_longitude"], updated["_raw_latitude"] = updated["_raw_latitude"].copy(), updated["_raw_longitude"].copy()
            _refresh_metadata_and_validation(updated)
            _log_action("Swap Coordinates", "Swapped Longitude and Latitude values across all rows.")
            st.rerun()

    # Reset to untouched original standardized dataset
    st.markdown("<div style='height:8px;'></div>", unsafe_allow_html=True)
    r1, r2 = st.columns([1.6, 2.4])
    with r1:
        if st.button("Reset to Original Uploaded Data", use_container_width=True):
            orig = st.session_state["standardized_original_df"].copy()
            _refresh_metadata_and_validation(orig)
            _log_action("Reset Dataset", "Restored original standardized data before cleaning actions.")
            st.rerun()

    # ------------------------------------------------------------------
    # Full Working Table Preview & Audit Log
    # ------------------------------------------------------------------
    st.markdown("---")
    tab_data, tab_raw, tab_log = st.tabs(
        ["Current Working Table", "Original Uploaded File", "Audit Log"]
    )
    with tab_data:
        st.dataframe(get_public_columns_df(working_df), use_container_width=True, height=340)
    with tab_raw:
        raw_df = st.session_state.get("raw_df")
        if raw_df is not None:
            st.dataframe(raw_df, use_container_width=True, height=340)
    with tab_log:
        log_entries = st.session_state.get("cleaning_log", [])
        if log_entries:
            st.dataframe(pd.DataFrame(log_entries), use_container_width=True, hide_index=True)

    # ------------------------------------------------------------------
    # Export Processed Data (only available when data is loaded)
    # ------------------------------------------------------------------
    st.markdown("---")
    st.subheader("Export Processed Data")
    public_df = get_public_columns_df(working_df)
    csv_bytes = dataframe_to_csv_bytes(public_df)
    excel_bytes = dataframe_to_excel_bytes(
        cleaned_df=public_df,
        summary_df=_build_station_summary(public_df),
        quality_df=validation["summary_table"],
    )

    stem = meta["filename"].rsplit(".", 1)[0]
    e1, e2 = st.columns(2)
    with e1:
        st.download_button(
            label="Download Cleaned Rainfall CSV",
            data=csv_bytes,
            file_name=f"{stem}_cleaned.csv",
            mime="text/csv",
            type="primary",
            use_container_width=True,
        )
    with e2:
        st.download_button(
            label="Download Processed Excel (.xlsx)",
            data=excel_bytes,
            file_name=f"{stem}_processed.xlsx",
            mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            use_container_width=True,
        )

    # ------------------------------------------------------------------
    # Session Reset
    # ------------------------------------------------------------------
    st.markdown("---")
    with st.expander("Remove Dataset from Current Session"):
        confirm_clear = st.checkbox("I understand this will clear the active dataset from this session.")
        if st.button("Clear Session Data", disabled=not confirm_clear):
            for key in (
                "raw_df",
                "standardized_original_df",
                "working_df",
                "dataset_meta",
                "validation_report",
                "column_mapping",
                "saved_upload_path",
                "cleaning_log",
            ):
                st.session_state.pop(key, None)
            st.rerun()
