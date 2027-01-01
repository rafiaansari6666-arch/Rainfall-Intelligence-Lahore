"""
Non-destructive data quality validation for Rainfall Intelligence – Lahore.

Checks performed:
  1. Missing values (station, coordinates, date/year, rainfall)
  2. Duplicate records (exact duplicates & station + period duplicates)
  3. Invalid coordinates (non-numeric, out-of-range, swapped lat/lon suspicion,
     and distance warning relative to Lahore ~31.52°N, 74.36°E)
  4. Negative rainfall values (< 0 mm)
  5. Incorrect date / year formats (unparseable values)
  6. Unusual rainfall values (IQR-based statistical outliers + extreme reading flag)

IMPORTANT: This module NEVER deletes or alters data. It only inspects the
standardized DataFrame and returns structured diagnostics for user review.
"""

from __future__ import annotations

from typing import Any, Dict, List

import numpy as np
import pandas as pd

# Approximate geographic center of Lahore, Pakistan (for sanity checks ONLY —
# never used to invent coordinates or reject valid external observations).
LAHORE_CENTER_LAT = 31.5204
LAHORE_CENTER_LON = 74.3587


def _haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute approximate great-circle distance in kilometers."""
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = np.radians(lat2 - lat1)
    dl = np.radians(lon2 - lon1)
    a = np.sin(dp / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return float(2.0 * r * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0))))


def validate_rainfall_data(
    df: pd.DataFrame,
    data_format: str = "long",
    has_coordinates: bool = False,
) -> Dict[str, Any]:
    """
    Run all validation checks against a standardized canonical DataFrame.

    Returns a dictionary containing:
      - summary_table: DataFrame of check name, status, count, description
      - issues: dict of check_key -> DataFrame of flagged rows
      - metrics: dict of quick integer counts for UI badges
      - overall_status: 'good' | 'warning' | 'error'
      - overall_message: plain-English summary
      - outlier_bounds: dict with Q1, Q3, IQR, upper_fence, lower_fence
    """
    total_rows = len(df)
    issues: Dict[str, pd.DataFrame] = {}
    summary_rows: List[Dict[str, Any]] = []

    # ------------------------------------------------------------------
    # 1. Missing values
    # ------------------------------------------------------------------
    core_cols = ["station_name", "rainfall_mm"]
    if data_format == "long":
        core_cols.extend(["year", "month"])
    else:
        core_cols.append("year")
    if has_coordinates:
        core_cols.extend(["longitude", "latitude"])

    missing_counts = {col: int(df[col].isna().sum()) for col in core_cols if col in df.columns}
    missing_mask = df[[c for c in core_cols if c in df.columns]].isna().any(axis=1)
    missing_df = df.loc[missing_mask, [c for c in ["_source_row", "station_name", "longitude", "latitude", "date", "year", "month", "rainfall_mm"] if c in df.columns]].copy()
    issues["missing_values"] = missing_df
    total_missing_cells = sum(missing_counts.values())

    if total_missing_cells == 0:
        mv_status = "Pass"
        mv_desc = "No missing values detected in required columns."
    else:
        parts = [f"{col}: {cnt}" for col, cnt in missing_counts.items() if cnt > 0]
        mv_status = "Warning"
        mv_desc = f"{int(missing_mask.sum())} row(s) have missing values ({', '.join(parts)})."

    summary_rows.append(
        {
            "Check": "Missing Values",
            "Status": mv_status,
            "Flagged Rows": int(missing_mask.sum()),
            "Details": mv_desc,
        }
    )

    # ------------------------------------------------------------------
    # 2. Duplicate records (station + date or station + year)
    # ------------------------------------------------------------------
    if data_format == "long" and df["date"].notna().any():
        dup_subset = ["station_name", "date"]
    elif data_format == "long" and df["month"].notna().any():
        dup_subset = ["station_name", "year", "month"]
    else:
        dup_subset = ["station_name", "year"]

    # Exclude rows where all key fields are missing so missing rows aren't mislabeled as duplicates
    non_empty_key = df[dup_subset].notna().all(axis=1)
    dup_mask = non_empty_key & df.duplicated(subset=dup_subset, keep=False)
    dup_df = df.loc[dup_mask, ["_source_row", "station_name", "date", "year", "month", "rainfall_mm"]].sort_values(dup_subset)
    issues["duplicates"] = dup_df

    if dup_mask.sum() == 0:
        dup_status = "Pass"
        dup_desc = f"No duplicate ({' + '.join(dup_subset)}) records found."
    else:
        dup_status = "Warning"
        dup_desc = f"{int(dup_mask.sum())} row(s) share duplicate ({' + '.join(dup_subset)}) keys."

    summary_rows.append(
        {
            "Check": "Duplicate Records",
            "Status": dup_status,
            "Flagged Rows": int(dup_mask.sum()),
            "Details": dup_desc,
        }
    )

    # ------------------------------------------------------------------
    # 3. Invalid coordinates
    # ------------------------------------------------------------------
    if has_coordinates or df["longitude"].notna().any() or df["latitude"].notna().any():
        raw_lon_present = df["_raw_longitude"].notna() & (df["_raw_longitude"].astype(str).str.strip() != "")
        raw_lat_present = df["_raw_latitude"].notna() & (df["_raw_latitude"].astype(str).str.strip() != "")

        non_numeric_coord = (raw_lon_present & df["longitude"].isna()) | (raw_lat_present & df["latitude"].isna())
        partial_coord = df["longitude"].isna() ^ df["latitude"].isna()
        out_of_range = (
            (df["longitude"].notna() & ~df["longitude"].between(-180.0, 180.0))
            | (df["latitude"].notna() & ~df["latitude"].between(-90.0, 90.0))
        )

        # Detect likely swapped Longitude/Latitude near Lahore (~31.5°N, 74.3°E)
        swapped_suspect = (
            df["latitude"].between(72.0, 77.0)
            & df["longitude"].between(29.0, 34.0)
        )

        # Flag stations more than 100 km away from Lahore center (informational warning only)
        far_from_lahore = pd.Series(False, index=df.index)
        valid_coord_idx = df.index[df["longitude"].between(-180, 180) & df["latitude"].between(-90, 90)]
        if len(valid_coord_idx) > 0:
            unique_pairs = df.loc[valid_coord_idx, ["latitude", "longitude"]].drop_duplicates()
            far_pairs = set()
            for _, row in unique_pairs.iterrows():
                if _haversine_km(row["latitude"], row["longitude"], LAHORE_CENTER_LAT, LAHORE_CENTER_LON) > 100.0:
                    far_pairs.add((float(row["latitude"]), float(row["longitude"])))
            if far_pairs:
                far_from_lahore = df.apply(
                    lambda r: (
                        pd.notna(r["latitude"])
                        and pd.notna(r["longitude"])
                        and (float(r["latitude"]), float(r["longitude"])) in far_pairs
                    ),
                    axis=1,
                )

        invalid_coord_mask = non_numeric_coord | partial_coord | out_of_range | swapped_suspect | far_from_lahore
        coord_issue_cols = ["_source_row", "station_name", "_raw_longitude", "_raw_latitude", "longitude", "latitude"]
        coord_df = df.loc[invalid_coord_mask, [c for c in coord_issue_cols if c in df.columns]].copy()

        # Explain exact reason per flagged row
        reasons: List[str] = []
        for idx in coord_df.index:
            r_list = []
            if non_numeric_coord.loc[idx]:
                r_list.append("Non-numeric coordinate")
            if partial_coord.loc[idx]:
                r_list.append("Only one of Lon/Lat provided")
            if out_of_range.loc[idx]:
                r_list.append("Out of WGS84 range (Lat [-90,90], Lon [-180,180])")
            if swapped_suspect.loc[idx]:
                r_list.append("Possible swapped Lat/Lon (near Lahore)")
            if far_from_lahore.loc[idx] and not swapped_suspect.loc[idx]:
                r_list.append(">100 km from Lahore center (verify CRS or location)")
            reasons.append("; ".join(r_list))
        if not coord_df.empty:
            coord_df["Issue_Reason"] = reasons

        issues["invalid_coordinates"] = coord_df

        hard_coord_errors = int((non_numeric_coord | out_of_range | partial_coord).sum())
        if invalid_coord_mask.sum() == 0:
            c_status = "Pass"
            c_desc = "All coordinates are valid WGS84 degrees within the Lahore area."
        elif hard_coord_errors > 0:
            c_status = "Error"
            c_desc = f"{int(invalid_coord_mask.sum())} row(s) flagged ({hard_coord_errors} invalid/non-numeric/out-of-range)."
        else:
            c_status = "Warning"
            c_desc = f"{int(invalid_coord_mask.sum())} row(s) flagged (possible swapped Lat/Lon or >100 km from Lahore)."
    else:
        issues["invalid_coordinates"] = pd.DataFrame()
        c_status = "Info"
        c_desc = "No coordinate columns mapped. Spatial mapping & interpolation will be disabled."

    summary_rows.append(
        {
            "Check": "Invalid Coordinates",
            "Status": c_status,
            "Flagged Rows": int(len(issues["invalid_coordinates"])),
            "Details": c_desc,
        }
    )

    # ------------------------------------------------------------------
    # 4. Negative rainfall values
    # ------------------------------------------------------------------
    neg_mask = df["rainfall_mm"].notna() & (df["rainfall_mm"] < 0)
    neg_df = df.loc[neg_mask, ["_source_row", "station_name", "date", "year", "month", "rainfall_mm"]].copy()
    issues["negative_rainfall"] = neg_df

    if neg_mask.sum() == 0:
        neg_status = "Pass"
        neg_desc = "No negative rainfall values found."
    else:
        neg_status = "Error"
        neg_desc = f"{int(neg_mask.sum())} record(s) have negative rainfall (< 0 mm), which is physically impossible."

    summary_rows.append(
        {
            "Check": "Negative Rainfall",
            "Status": neg_status,
            "Flagged Rows": int(neg_mask.sum()),
            "Details": neg_desc,
        }
    )

    # ------------------------------------------------------------------
    # 5. Incorrect date / year formats & non-numeric rainfall values
    # ------------------------------------------------------------------
    raw_date_present = df["_raw_date_value"].notna() & (df["_raw_date_value"].astype(str).str.strip() != "")
    if data_format == "long":
        bad_date_mask = raw_date_present & (df["year"].isna() | df["month"].isna())
    else:
        bad_date_mask = raw_date_present & df["year"].isna()

    bad_date_df = df.loc[bad_date_mask, ["_source_row", "station_name", "_raw_date_value", "date", "year", "month"]].copy()
    issues["invalid_dates"] = bad_date_df

    if bad_date_mask.sum() == 0:
        dt_status = "Pass"
        dt_desc = "All provided date/year entries parsed cleanly."
    else:
        dt_status = "Error"
        dt_desc = f"{int(bad_date_mask.sum())} row(s) have unrecognized date or year formats."

    summary_rows.append(
        {
            "Check": "Date / Year Format",
            "Status": dt_status,
            "Flagged Rows": int(bad_date_mask.sum()),
            "Details": dt_desc,
        }
    )

    # Check non-numeric strings inside the rainfall column (e.g., 'Trace', 'N/A', '--')
    raw_rain_present = df["_raw_rainfall_value"].notna() & (df["_raw_rainfall_value"].astype(str).str.strip() != "")
    non_num_rain_mask = raw_rain_present & df["rainfall_mm"].isna()
    non_num_rain_df = df.loc[non_num_rain_mask, ["_source_row", "station_name", "_raw_date_value", "_raw_rainfall_value"]].copy()
    issues["non_numeric_rainfall"] = non_num_rain_df

    if non_num_rain_mask.sum() > 0:
        summary_rows.append(
            {
                "Check": "Non-Numeric Rainfall",
                "Status": "Warning",
                "Flagged Rows": int(non_num_rain_mask.sum()),
                "Details": f"{int(non_num_rain_mask.sum())} cell(s) contain text (e.g. 'Trace', 'N/A') instead of numbers.",
            }
        )
    else:
        summary_rows.append(
            {
                "Check": "Non-Numeric Rainfall",
                "Status": "Pass",
                "Flagged Rows": 0,
                "Details": "All non-empty rainfall cells are numeric.",
            }
        )

    # ------------------------------------------------------------------
    # 6. Unusual rainfall values (IQR statistical outliers)
    # ------------------------------------------------------------------
    valid_rain = df["rainfall_mm"].dropna()
    valid_rain = valid_rain[valid_rain >= 0]
    outlier_bounds: Dict[str, Any] = {}
    if len(valid_rain) >= 8:
        q1 = float(valid_rain.quantile(0.25))
        q3 = float(valid_rain.quantile(0.75))
        iqr = q3 - q1
        upper_fence = q3 + 3.0 * iqr if iqr > 0 else float(valid_rain.max())
        outlier_bounds = {
            "q1": q1,
            "q3": q3,
            "iqr": iqr,
            "upper_fence": upper_fence,
        }
        outlier_mask = df["rainfall_mm"].notna() & (df["rainfall_mm"] > upper_fence) & (iqr > 0)
        outlier_df = df.loc[outlier_mask, ["_source_row", "station_name", "date", "year", "month", "rainfall_mm"]].sort_values("rainfall_mm", ascending=False)
        issues["unusual_rainfall"] = outlier_df

        if outlier_mask.sum() == 0:
            out_status = "Pass"
            out_desc = f"No extreme high outliers above {upper_fence:.1f} mm (Q3 + 3×IQR)."
        else:
            out_status = "Warning"
            out_desc = (
                f"{int(outlier_mask.sum())} extreme high reading(s) above {upper_fence:.1f} mm. "
                "Verify whether these are real monsoon storms or data-entry typos."
            )
    else:
        issues["unusual_rainfall"] = pd.DataFrame()
        out_status = "Info"
        out_desc = "Too few numeric rainfall records (< 8) for statistical outlier detection."

    summary_rows.append(
        {
            "Check": "Unusual Rainfall Values",
            "Status": out_status,
            "Flagged Rows": int(len(issues["unusual_rainfall"])),
            "Details": out_desc,
        }
    )

    # ------------------------------------------------------------------
    # Overall readiness status
    # ------------------------------------------------------------------
    summary_table = pd.DataFrame(summary_rows)
    has_errors = bool((summary_table["Status"] == "Error").any())
    has_warnings = bool((summary_table["Status"] == "Warning").any())

    if has_errors:
        overall_status = "error"
        overall_message = (
            "Data loaded with critical quality errors (such as negative rainfall, invalid coordinates, "
            "or unparseable dates). Please review them in Data Management before running analysis."
        )
    elif has_warnings:
        overall_status = "warning"
        overall_message = (
            "Data is usable for analysis, with minor quality warnings to review "
            "(such as missing values, duplicates, text entries, or extreme rainfall readings)."
        )
    else:
        overall_status = "good"
        overall_message = "All automated validation checks passed. Your dataset is ready for analysis."

    return {
        "total_rows": total_rows,
        "summary_table": summary_table,
        "issues": issues,
        "metrics": {
            "missing_rows": int(missing_mask.sum()),
            "missing_cells": int(total_missing_cells),
            "duplicates": int(dup_mask.sum()),
            "invalid_coordinates": int(len(issues["invalid_coordinates"])),
            "negative_rainfall": int(neg_mask.sum()),
            "invalid_dates": int(bad_date_mask.sum()),
            "non_numeric_rainfall": int(non_num_rain_mask.sum()),
            "unusual_rainfall": int(len(issues["unusual_rainfall"])),
        },
        "overall_status": overall_status,
        "overall_message": overall_message,
        "outlier_bounds": outlier_bounds,
    }
