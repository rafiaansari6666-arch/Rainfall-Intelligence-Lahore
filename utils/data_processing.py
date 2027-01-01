"""
Data loading, format detection, column mapping, standardization, and export
utilities for Rainfall Intelligence – Lahore.

Supported upload formats (ONLY ONE file is required):
  - Format A (Long / Daily / Monthly):
        Station_Name | Longitude | Latitude | Date | Rainfall_mm
  - Format B (Annual):
        Station_Name | Longitude | Latitude | Year | Rainfall_mm
  - Format C (Wide / Multi-year matrix):
        Station_Name | Longitude | Latitude | 2015 | 2016 | ... | 2025

Coordinates (Longitude / Latitude) are optional. If missing, statistical
analysis remains available while spatial analysis is cleanly disabled.

All functions in this module are non-destructive: original uploaded rows
and raw problematic values are preserved for user inspection.
"""

from __future__ import annotations

import io
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

# Reference directory where uploaded files are saved for the current workspace
PROJECT_ROOT = Path(__file__).resolve().parent.parent
UPLOADS_DIR = PROJECT_ROOT / "data" / "uploads"

# Canonical column names used internally across all pages
CANONICAL_COLUMNS = [
    "station_name",
    "longitude",
    "latitude",
    "date",
    "year",
    "month",
    "rainfall_mm",
]

MONTH_LABELS = {
    1: "Jan",
    2: "Feb",
    3: "Mar",
    4: "Apr",
    5: "May",
    6: "Jun",
    7: "Jul",
    8: "Aug",
    9: "Sep",
    10: "Oct",
    11: "Nov",
    12: "Dec",
}

FORMAT_LABELS = {
    "long": "Format A — Long (Dated: Daily/Monthly)",
    "annual": "Format B — Annual (Year Column)",
    "wide": "Format C — Wide (Year Columns)",
}


def sanitize_filename(filename: str) -> str:
    """Return a filesystem-safe version of an uploaded filename."""
    name = Path(filename).name
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("_") or "uploaded_rainfall.csv"


def save_uploaded_file(file_bytes: bytes, filename: str) -> Path:
    """Persist uploaded file bytes inside data/uploads/ and return the saved path."""
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = sanitize_filename(filename)
    destination = UPLOADS_DIR / safe_name
    destination.write_bytes(file_bytes)
    return destination


def get_file_extension(filename: str) -> str:
    """Return lowercase file extension including the dot (e.g., '.xlsx')."""
    return Path(filename).suffix.lower()


def list_excel_sheets(file_bytes: bytes, filename: str) -> List[str]:
    """
    Return the list of sheet names inside an Excel (.xlsx or .xls) file.
    Raises a clear ValueError if the file cannot be read or xlrd is missing.
    """
    ext = get_file_extension(filename)
    buffer = io.BytesIO(file_bytes)

    if ext == ".xlsx":
        try:
            excel_file = pd.ExcelFile(buffer, engine="openpyxl")
            return list(excel_file.sheet_names)
        except Exception as exc:
            raise ValueError(
                f"Could not read Excel (.xlsx) workbook sheets: {exc}. "
                "Please verify the file is not corrupted or password-protected."
            ) from exc

    if ext == ".xls":
        try:
            import xlrd  # noqa: F401
        except ImportError as exc:
            raise ValueError(
                "Reading legacy .xls files requires the 'xlrd' package. "
                "Please install it with `pip install xlrd>=2.0.1` or convert the file to .xlsx/.csv."
            ) from exc
        try:
            excel_file = pd.ExcelFile(buffer, engine="xlrd")
            return list(excel_file.sheet_names)
        except Exception as exc:
            raise ValueError(
                f"Could not read legacy Excel (.xls) file: {exc}. "
                "If this file is an HTML/XML table saved with a .xls extension, "
                "please re-save it as .xlsx or .csv in Microsoft Excel."
            ) from exc

    return []


def read_uploaded_table(
    file_bytes: bytes,
    filename: str,
    sheet_name: Optional[str] = None,
) -> pd.DataFrame:
    """
    Read uploaded CSV, XLSX, or XLS bytes into a raw pandas DataFrame.

    - Tries UTF-8 (with BOM), then latin-1/cp1252 for CSV files.
    - Strips accidental leading/trailing whitespace from column headers.
    - Drops completely empty trailing rows/columns only? No — we preserve rows
      strictly as uploaded so validation can report missing values honestly.
    """
    if not file_bytes:
        raise ValueError("The uploaded file is empty (0 bytes).")

    ext = get_file_extension(filename)
    buffer = io.BytesIO(file_bytes)

    if ext == ".csv":
        last_error: Optional[Exception] = None
        for encoding in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                buffer.seek(0)
                df = pd.read_csv(buffer, encoding=encoding)
                break
            except Exception as exc:
                last_error = exc
        else:
            raise ValueError(
                f"Could not parse CSV file '{filename}': {last_error}. "
                "Ensure it is a valid comma-separated text file."
            ) from last_error

    elif ext == ".xlsx":
        try:
            df = pd.read_excel(buffer, sheet_name=sheet_name or 0, engine="openpyxl")
        except Exception as exc:
            raise ValueError(f"Could not read .xlsx file '{filename}': {exc}") from exc

    elif ext == ".xls":
        try:
            import xlrd  # noqa: F401
        except ImportError as exc:
            raise ValueError(
                "Reading .xls files requires 'xlrd>=2.0.1'. "
                "Install it or save the file as .xlsx or .csv."
            ) from exc
        try:
            df = pd.read_excel(buffer, sheet_name=sheet_name or 0, engine="xlrd")
        except Exception as exc:
            raise ValueError(f"Could not read .xls file '{filename}': {exc}") from exc

    else:
        raise ValueError(
            f"Unsupported file type '{ext}'. Please upload a .csv, .xlsx, or .xls file."
        )

    if df.empty or len(df.columns) == 0:
        raise ValueError(
            f"The selected table in '{filename}' contains no data rows or columns."
        )

    # Convert column names cleanly to strings and trim outer whitespace
    cleaned_headers: List[str] = []
    seen_counts: Dict[str, int] = {}
    for col in df.columns:
        label = str(col).strip()
        if label.endswith(".0") and label[:-2].isdigit():
            label = label[:-2]
        if label in seen_counts:
            seen_counts[label] += 1
            label = f"{label}_{seen_counts[label]}"
        else:
            seen_counts[label] = 0
        cleaned_headers.append(label)

    df.columns = cleaned_headers
    return df


def _normalize_col(name: str) -> str:
    """Normalize a column header for flexible keyword matching."""
    return re.sub(r"[^a-z0-9]+", " ", str(name).lower()).strip()


def extract_year_from_header(col_name: Any) -> Optional[int]:
    """
    If a column header represents a 4-digit calendar year (1900–2100),
    return that integer year; otherwise return None.

    Examples that match: '2015', '2025.0', 'Year_2018', 'Rain 2020 (mm)'.
    """
    text = str(col_name).strip()
    if re.fullmatch(r"(19|20|21)\d{2}(\.0+)?", text):
        return int(float(text))
    match = re.fullmatch(
        r"(?:rain|rainfall|precip|precipitation|yr|year|y)?[\s_\-]*((?:19|20|21)\d{2})(?:[\s_\-]*\(?mm\)?)?",
        text.lower(),
    )
    if match:
        year = int(match.group(1))
        if 1900 <= year <= 2100:
            return year
    return None


def detect_year_columns(df: pd.DataFrame) -> List[str]:
    """Return all columns that appear to represent calendar years (for Format C)."""
    year_cols: List[Tuple[int, str]] = []
    for col in df.columns:
        yr = extract_year_from_header(col)
        if yr is not None:
            year_cols.append((yr, col))
    year_cols.sort(key=lambda item: item[0])
    return [col for _, col in year_cols]


def _pick_best_column(
    columns: List[str],
    exact_candidates: List[str],
    partial_candidates: List[str],
    exclude: Optional[set] = None,
) -> Optional[str]:
    """Score column headers against exact and partial keyword lists."""
    excluded = exclude or set()
    best_col: Optional[str] = None
    best_score = 0

    for col in columns:
        if col in excluded:
            continue
        norm = _normalize_col(col)
        tokens = set(norm.split())
        score = 0

        if norm in exact_candidates:
            score = 100
        else:
            for cand in exact_candidates:
                if cand in tokens:
                    score = max(score, 80)
            for cand in partial_candidates:
                if cand in norm:
                    score = max(score, 50)

        if score > best_score:
            best_score = score
            best_col = col

    return best_col


def detect_format_and_columns(df: pd.DataFrame) -> Dict[str, Any]:
    """
    Automatically detect the rainfall table format (long, annual, or wide)
    and suggest the most likely column mapping.

    Returns a dictionary containing:
      - format: 'long' | 'annual' | 'wide'
      - confidence: 'high' | 'medium' | 'low'
      - mapping: dict of role -> column name (or None)
      - year_columns: list of column names detected for Format C
      - notes: human-readable list of detection reasons
    """
    cols = list(df.columns)
    year_cols = detect_year_columns(df)
    notes: List[str] = []

    station_col = _pick_best_column(
        cols,
        exact_candidates=["station name", "station", "site", "gauge", "observatory", "location", "name", "town", "station id"],
        partial_candidates=["station", "gauge", "observ", "site", "locat", "town"],
    )
    lon_col = _pick_best_column(
        cols,
        exact_candidates=["longitude", "lon", "lng", "long", "x", "easting", "dd lon", "long dd"],
        partial_candidates=["longitud", "lon", "lng", "easting", "x coord"],
        exclude={station_col} if station_col else set(),
    )
    lat_col = _pick_best_column(
        cols,
        exact_candidates=["latitude", "lat", "y", "northing", "dd lat", "lat dd"],
        partial_candidates=["latitud", "lat", "northing", "y coord"],
        exclude={c for c in (station_col, lon_col) if c},
    )

    used_geo = {c for c in (station_col, lon_col, lat_col) if c}

    date_col = _pick_best_column(
        cols,
        exact_candidates=["date", "datetime", "timestamp", "obs date", "observation date", "reading date", "day"],
        partial_candidates=["date", "time", "stamp"],
        exclude=used_geo,
    )
    year_col = _pick_best_column(
        cols,
        exact_candidates=["year", "yr", "calendar year", "obs year"],
        partial_candidates=["year", "yr"],
        exclude=used_geo | ({date_col} if date_col else set()),
    )
    month_col = _pick_best_column(
        cols,
        exact_candidates=["month", "mon", "month name", "month num", "mo"],
        partial_candidates=["month"],
        exclude=used_geo | {c for c in (date_col, year_col) if c},
    )
    rainfall_col = _pick_best_column(
        cols,
        exact_candidates=[
            "rainfall mm", "rainfall", "rain mm", "rain", "precipitation mm",
            "precipitation", "precip mm", "precip", "total rainfall", "annual rainfall",
            "monthly rainfall", "value", "mm",
        ],
        partial_candidates=["rainfall", "rain", "precip", "rf ", " prcp"],
        exclude=used_geo | {c for c in (date_col, year_col, month_col) if c},
    )

    # Heuristic 1: Format C (Wide) — 2 or more 4-digit year columns
    if len(year_cols) >= 2:
        detected_format = "wide"
        confidence = "high" if station_col else "medium"
        notes.append(f"Detected {len(year_cols)} year columns ({year_cols[0]} … {year_cols[-1]}).")
        if not station_col:
            notes.append("No explicit station column matched; please select one manually.")

    # Heuristic 2: Format A (Long) — explicit Date column (or Year + Month columns)
    elif date_col is not None or (year_col is not None and month_col is not None):
        detected_format = "long"
        if date_col and rainfall_col:
            confidence = "high"
            notes.append(f"Detected date column '{date_col}' and rainfall column '{rainfall_col}'.")
        elif year_col and month_col and rainfall_col:
            confidence = "high"
            notes.append(f"Detected year ('{year_col}'), month ('{month_col}'), and rainfall ('{rainfall_col}').")
        else:
            confidence = "medium"
            notes.append("Detected a dated layout, but some columns may need manual selection.")

    # Heuristic 3: Format B (Annual) — Year column without Date/Month
    elif year_col is not None:
        detected_format = "annual"
        confidence = "high" if rainfall_col else "medium"
        notes.append(f"Detected annual year column '{year_col}'.")
        if not rainfall_col:
            notes.append("Please choose which column contains rainfall values (mm).")

    # Fallback: Check if a column contains date-like strings
    else:
        inferred_date = _infer_date_column_from_values(df, exclude=used_geo)
        if inferred_date:
            date_col = inferred_date
            detected_format = "long"
            confidence = "low"
            notes.append(f"Inferred '{inferred_date}' may contain dates based on cell values. Please confirm.")
        else:
            detected_format = "long"
            confidence = "low"
            notes.append("Could not confidently detect the file format. Please select the format and columns below.")

    if lon_col and lat_col:
        notes.append(f"Detected spatial coordinates: '{lon_col}' (Longitude) and '{lat_col}' (Latitude).")
    else:
        notes.append("No complete Longitude/Latitude pair detected — spatial mapping will be disabled unless mapped.")

    return {
        "format": detected_format,
        "confidence": confidence,
        "mapping": {
            "station_name": station_col,
            "longitude": lon_col,
            "latitude": lat_col,
            "date": date_col,
            "year": year_col,
            "month": month_col,
            "rainfall_mm": rainfall_col,
        },
        "year_columns": year_cols,
        "notes": notes,
    }


def _infer_date_column_from_values(df: pd.DataFrame, exclude: set) -> Optional[str]:
    """Scan non-numeric text/datetime columns for parseable date values."""
    sample = df.head(30)
    for col in df.columns:
        if col in exclude:
            continue
        series = sample[col]
        if pd.api.types.is_datetime64_any_dtype(series):
            return col
        if pd.api.types.is_object_dtype(series):
            non_null = series.dropna().astype(str).str.strip()
            if len(non_null) < 3:
                continue
            parsed = pd.to_datetime(non_null, errors="coerce", format="mixed")
            if parsed.notna().mean() >= 0.8:
                return col
    return None


def _parse_month_series(series: pd.Series) -> pd.Series:
    """Parse month values given as numbers (1-12) or names ('Jan', 'January')."""
    numeric = pd.to_numeric(series, errors="coerce")
    if numeric.notna().sum() >= series.notna().sum() * 0.5:
        valid = numeric.where((numeric >= 1) & (numeric <= 12) & (numeric % 1 == 0))
        return valid.astype("Int64")

    month_map = {
        "jan": 1, "january": 1,
        "feb": 2, "february": 2,
        "mar": 3, "march": 3,
        "apr": 4, "april": 4,
        "may": 5,
        "jun": 6, "june": 6,
        "jul": 7, "july": 7,
        "aug": 8, "august": 8,
        "sep": 9, "sept": 9, "september": 9,
        "oct": 10, "october": 10,
        "nov": 11, "november": 11,
        "dec": 12, "december": 12,
    }
    mapped = series.astype(str).str.strip().str.lower().map(month_map)
    return pd.to_numeric(mapped, errors="coerce").astype("Int64")


def _clean_text_series(series: pd.Series) -> pd.Series:
    """Convert a column to trimmed strings while preserving true missing values."""
    result = series.astype("string").str.strip()
    return result.replace({"": pd.NA, "nan": pd.NA, "NaN": pd.NA, "None": pd.NA, "none": pd.NA})


def standardize_dataframe(
    raw_df: pd.DataFrame,
    data_format: str,
    mapping: Dict[str, Optional[str]],
    year_columns: Optional[List[str]] = None,
) -> pd.DataFrame:
    """
    Convert a raw uploaded DataFrame into the canonical schema WITHOUT deleting
    any rows or silently fixing bad values.

    Canonical columns:
      station_name, longitude, latitude, date, year, month, rainfall_mm,
      _source_row, _raw_date_value, _raw_rainfall_value
    """
    df = raw_df.copy()
    row_numbers = pd.Series(np.arange(1, len(df) + 1), index=df.index, dtype="int64")

    station_col = mapping.get("station_name")
    lon_col = mapping.get("longitude")
    lat_col = mapping.get("latitude")

    if data_format == "wide":
        selected_year_cols = year_columns or []
        if not selected_year_cols:
            raise ValueError("Please select at least one year column for Wide format (Format C).")

        id_df = pd.DataFrame({"_source_row": row_numbers})
        if station_col and station_col in df.columns:
            id_df["station_name"] = _clean_text_series(df[station_col])
        else:
            id_df["station_name"] = pd.Series(["Station " + str(i) for i in row_numbers], dtype="string")

        id_df["longitude"] = pd.to_numeric(df[lon_col], errors="coerce") if lon_col and lon_col in df.columns else np.nan
        id_df["latitude"] = pd.to_numeric(df[lat_col], errors="coerce") if lat_col and lat_col in df.columns else np.nan
        id_df["_raw_longitude"] = df[lon_col].astype("string") if lon_col and lon_col in df.columns else pd.Series([pd.NA] * len(df), dtype="string")
        id_df["_raw_latitude"] = df[lat_col].astype("string") if lat_col and lat_col in df.columns else pd.Series([pd.NA] * len(df), dtype="string")

        # Attach selected year values and melt to canonical long form
        melt_input = pd.concat([id_df.reset_index(drop=True), df[selected_year_cols].reset_index(drop=True)], axis=1)
        melted = melt_input.melt(
            id_vars=["_source_row", "station_name", "longitude", "latitude", "_raw_longitude", "_raw_latitude"],
            value_vars=selected_year_cols,
            var_name="_year_header",
            value_name="_raw_rainfall_raw",
        )

        years = melted["_year_header"].apply(extract_year_from_header)
        melted["year"] = pd.to_numeric(years, errors="coerce").astype("Int64")
        melted["month"] = pd.Series([pd.NA] * len(melted), dtype="Int64")
        melted["date"] = pd.Series([pd.NaT] * len(melted), dtype="datetime64[ns]")
        melted["_raw_date_value"] = melted["_year_header"].astype("string")
        melted["_raw_rainfall_value"] = melted["_raw_rainfall_raw"].astype("string")
        melted["rainfall_mm"] = pd.to_numeric(melted["_raw_rainfall_raw"], errors="coerce")

        out = melted[
            [
                "station_name", "longitude", "latitude", "date", "year", "month",
                "rainfall_mm", "_source_row", "_raw_date_value", "_raw_rainfall_value",
                "_raw_longitude", "_raw_latitude",
            ]
        ].copy()
        out = out.sort_values(["station_name", "year", "_source_row"], na_position="last").reset_index(drop=True)
        return out

    # Format A (long) or Format B (annual)
    out = pd.DataFrame(index=df.index)
    out["_source_row"] = row_numbers

    if station_col and station_col in df.columns:
        out["station_name"] = _clean_text_series(df[station_col])
    else:
        out["station_name"] = pd.Series(["All Stations / Unnamed"] * len(df), index=df.index, dtype="string")

    if lon_col and lon_col in df.columns:
        out["_raw_longitude"] = df[lon_col].astype("string")
        out["longitude"] = pd.to_numeric(df[lon_col], errors="coerce")
    else:
        out["_raw_longitude"] = pd.Series([pd.NA] * len(df), index=df.index, dtype="string")
        out["longitude"] = np.nan

    if lat_col and lat_col in df.columns:
        out["_raw_latitude"] = df[lat_col].astype("string")
        out["latitude"] = pd.to_numeric(df[lat_col], errors="coerce")
    else:
        out["_raw_latitude"] = pd.Series([pd.NA] * len(df), index=df.index, dtype="string")
        out["latitude"] = np.nan

    rainfall_col = mapping.get("rainfall_mm")
    if not rainfall_col or rainfall_col not in df.columns:
        raise ValueError("Please select a Rainfall (mm) column before continuing.")
    out["_raw_rainfall_value"] = df[rainfall_col].astype("string")
    out["rainfall_mm"] = pd.to_numeric(df[rainfall_col], errors="coerce")

    if data_format == "annual":
        year_col = mapping.get("year")
        if not year_col or year_col not in df.columns:
            raise ValueError("Please select a Year column for Annual format (Format B).")
        out["_raw_date_value"] = df[year_col].astype("string")
        numeric_year = pd.to_numeric(df[year_col], errors="coerce")
        valid_year = numeric_year.where((numeric_year >= 1900) & (numeric_year <= 2100) & (numeric_year % 1 == 0))
        out["year"] = valid_year.astype("Int64")
        out["month"] = pd.Series([pd.NA] * len(df), index=df.index, dtype="Int64")
        out["date"] = pd.Series([pd.NaT] * len(df), index=df.index, dtype="datetime64[ns]")

    else:  # Format A (long)
        date_col = mapping.get("date")
        year_col = mapping.get("year")
        month_col = mapping.get("month")

        if date_col and date_col in df.columns:
            out["_raw_date_value"] = df[date_col].astype("string")
            parsed_dates = pd.to_datetime(df[date_col], errors="coerce", format="mixed")
            out["date"] = parsed_dates
            out["year"] = parsed_dates.dt.year.astype("Int64")
            out["month"] = parsed_dates.dt.month.astype("Int64")
        elif year_col and year_col in df.columns and month_col and month_col in df.columns:
            out["_raw_date_value"] = (
                df[year_col].astype("string").fillna("?") + "-" + df[month_col].astype("string").fillna("?")
            )
            numeric_year = pd.to_numeric(df[year_col], errors="coerce")
            valid_year = numeric_year.where((numeric_year >= 1900) & (numeric_year <= 2100) & (numeric_year % 1 == 0))
            out["year"] = valid_year.astype("Int64")
            out["month"] = _parse_month_series(df[month_col])
            # Construct a first-of-month date only where both year and month are valid
            constructed = pd.to_datetime(
                {"year": out["year"], "month": out["month"], "day": 1},
                errors="coerce",
            )
            out["date"] = constructed
        else:
            raise ValueError(
                "For Long format (Format A), please select either a Date column "
                "or both Year and Month columns."
            )

    return out[
        [
            "station_name", "longitude", "latitude", "date", "year", "month",
            "rainfall_mm", "_source_row", "_raw_date_value", "_raw_rainfall_value",
            "_raw_longitude", "_raw_latitude",
        ]
    ].reset_index(drop=True)


def infer_temporal_resolution(df: pd.DataFrame) -> str:
    """Describe whether the standardized dataset is Annual, Monthly, Daily, or Unknown."""
    if df["month"].notna().sum() == 0:
        return "Annual" if df["year"].notna().sum() > 0 else "Unknown"

    valid_dates = df["date"].dropna().sort_values().drop_duplicates()
    if len(valid_dates) < 2:
        return "Monthly / Dated"

    diffs = valid_dates.diff().dt.days.dropna()
    median_gap = float(diffs.median()) if not diffs.empty else 30.0
    if median_gap <= 2:
        return "Daily"
    if 20 <= median_gap <= 40:
        return "Monthly"
    if median_gap >= 300:
        return "Annual"
    return "Sub-annual / Irregular"


def build_dataset_metadata(
    df: pd.DataFrame,
    filename: str,
    data_format: str,
    sheet_name: Optional[str] = None,
    has_station_col: bool = True,
) -> Dict[str, Any]:
    """Summarize key structural properties of the active standardized dataset."""
    valid_rain = df["rainfall_mm"].dropna()
    valid_years = df["year"].dropna().astype(int)
    valid_lon = df["longitude"].dropna()
    valid_lat = df["latitude"].dropna()
    has_coordinates = (
        len(valid_lon) > 0
        and len(valid_lat) > 0
        and bool(((df["longitude"].between(-180, 180)) & (df["latitude"].between(-90, 90))).any())
    )

    station_count = int(df["station_name"].dropna().nunique()) if has_station_col else 0
    year_list = sorted(valid_years.unique().tolist())

    latest_obs = "Not available"
    if df["date"].notna().any():
        latest_obs = df["date"].dropna().max().strftime("%Y-%m-%d")
    elif year_list:
        latest_obs = str(max(year_list))

    return {
        "filename": filename,
        "sheet_name": sheet_name,
        "format": data_format,
        "format_label": FORMAT_LABELS.get(data_format, data_format),
        "temporal_resolution": infer_temporal_resolution(df),
        "has_station_col": has_station_col,
        "has_coordinates": has_coordinates,
        "has_monthly_data": bool(df["month"].notna().any()),
        "row_count": int(len(df)),
        "valid_rainfall_count": int(len(valid_rain)),
        "station_count": station_count,
        "years": year_list,
        "year_count": len(year_list),
        "year_min": min(year_list) if year_list else None,
        "year_max": max(year_list) if year_list else None,
        "latest_observation": latest_obs,
    }


def get_public_columns_df(df: pd.DataFrame) -> pd.DataFrame:
    """Return a clean user-facing copy of the canonical DataFrame without internal columns."""
    visible = [col for col in CANONICAL_COLUMNS if col in df.columns]
    return df[visible].copy()


def dataframe_to_csv_bytes(df: pd.DataFrame) -> bytes:
    """Serialize a DataFrame to UTF-8 CSV bytes for Streamlit downloads."""
    return df.to_csv(index=False).encode("utf-8-sig")


def dataframe_to_excel_bytes(
    cleaned_df: pd.DataFrame,
    summary_df: Optional[pd.DataFrame] = None,
    quality_df: Optional[pd.DataFrame] = None,
) -> bytes:
    """Serialize processed rainfall data (and optional summary sheets) to .xlsx bytes."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        cleaned_df.to_excel(writer, index=False, sheet_name="Rainfall_Data")
        if summary_df is not None and not summary_df.empty:
            summary_df.to_excel(writer, index=False, sheet_name="Summary")
        if quality_df is not None and not quality_df.empty:
            quality_df.to_excel(writer, index=False, sheet_name="Quality_Report")
    buffer.seek(0)
    return buffer.getvalue()
