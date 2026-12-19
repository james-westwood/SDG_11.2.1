"""2011 stop list from the NPTDR October 2011 NaPTAN CSV zip (TASK-28).

Produces a frame with the columns and dtypes of the 2026 Stops.feather (ATCOCode, NaptanCode,
CommonName, Easting int32, Northing int32, StopType and Status categorical). The stop type filter
is the one the 2026 build applies in time_table_utils.filter_stops; the status filter is left to
that function later, so DEL rows are kept as "inactive".
"""

from __future__ import annotations

import logging
import zipfile
from pathlib import Path

import pandas as pd

import time_table.time_table_utils as ttu

logger = logging.getLogger(__name__)

MEMBER = "Stops.csv"
USECOLS = ["ATCOCode", "SMSNumber", "CommonName", "Easting", "Northing", "StopType",
           "RecordStatus"]
OUT_COLUMNS = ["ATCOCode", "NaptanCode", "CommonName", "Easting", "Northing", "StopType", "Status"]
STATUS_MAP = {"ACT": "active", "DEL": "inactive", "PEN": "pending"}
MAX_NON_NUMERIC_SHARE = 0.005
MAX_EASTING, MAX_NORTHING = 700_000, 1_300_000  # Great Britain bounds, inclusive; 0 is a placeholder


def _kept_types(types: pd.Series) -> pd.Series:
    """Boolean mask of rows whose StopType passes the 2026 type filter (time_table_utils)."""
    probe = pd.DataFrame({"StopType": types.to_numpy(), "Status": "active"}, index=types.index)
    return types.index.isin(ttu.filter_stops(probe).index)


def build_stops_2011(zip_path) -> pd.DataFrame:
    """Reads Stops.csv from the NaPTAN CSV zip and returns the 2011 stops frame.

    Sets build_stops_2011.last_report with rows_read, dropped_missing_coordinates,
    dropped_out_of_bounds (a coordinate of 0 or outside Easting 0-700000, Northing 0-1300000), rows_kept.

    Raises:
        ValueError: member missing, no rows after the type filter, more than 0.5 % of rows with
            non-numeric coordinates, or a duplicate ATCOCode among the kept rows.
    """
    with zipfile.ZipFile(zip_path) as z:
        if MEMBER not in z.namelist():
            raise ValueError(f"member {MEMBER} missing from {zip_path}")
        with z.open(MEMBER) as f:
            raw = pd.read_csv(f, usecols=USECOLS, dtype=str, keep_default_na=False,
                              encoding="latin-1")

    rows_read = len(raw)
    df = raw[_kept_types(raw["StopType"])].copy()
    if df.empty:
        raise ValueError(f"No rows left in {MEMBER} after the stop type filter")

    coords = {}
    unparseable = pd.Series(False, index=df.index)
    missing = pd.Series(False, index=df.index)
    for col in ["Easting", "Northing"]:
        text = df[col].str.strip()
        num = pd.to_numeric(text, errors="coerce")
        blank = text == ""
        unparseable |= num.isna() & ~blank
        missing |= num.isna()
        coords[col] = num
    share = unparseable.sum() / len(df)
    if share > MAX_NON_NUMERIC_SHARE:
        raise ValueError(f"Non-numeric coordinates in {unparseable.sum()} of {len(df)} rows "
                         f"({share:.2%}), over the {MAX_NON_NUMERIC_SHARE:.1%} limit")

    dropped = int(missing.sum())
    if dropped:
        logger.warning("Dropped %d stops with missing or non-numeric coordinates", dropped)
    df["Easting"] = coords["Easting"]
    df["Northing"] = coords["Northing"]
    df = df[~missing]
    in_bounds = ((df["Easting"] > 0) & (df["Easting"] <= MAX_EASTING)
                 & (df["Northing"] > 0) & (df["Northing"] <= MAX_NORTHING))
    out_of_bounds = int((~in_bounds).sum())
    if out_of_bounds:
        logger.warning("Dropped %d stops with a coordinate of 0 or outside Great Britain bounds",
                       out_of_bounds)
    df = df[in_bounds]

    unknown = set(df["RecordStatus"]) - set(STATUS_MAP)
    if unknown:
        raise ValueError(f"Unknown RecordStatus values {sorted(unknown)}")

    dup = df.loc[df["ATCOCode"].duplicated(keep=False), "ATCOCode"]
    if len(dup):
        raise ValueError(f"Duplicate ATCOCode among kept stops: {sorted(set(dup))[:10]}")

    out = pd.DataFrame({
        "ATCOCode": df["ATCOCode"].astype(str),
        "NaptanCode": df["SMSNumber"].astype(str),
        "CommonName": df["CommonName"].astype(str),
        "Easting": df["Easting"].astype("int32"),
        "Northing": df["Northing"].astype("int32"),
        "StopType": df["StopType"].astype("category"),
        "Status": df["RecordStatus"].map(STATUS_MAP).astype("category"),
    })[OUT_COLUMNS].reset_index(drop=True)

    build_stops_2011.last_report = {"rows_read": rows_read,
                                    "dropped_missing_coordinates": dropped,
                                    "dropped_out_of_bounds": out_of_bounds,
                                    "rows_kept": len(out)}
    return out


def write_stops_2011(zip_path, out_path) -> pd.DataFrame:
    """Builds the 2011 stops and writes them as feather, creating the folder."""
    df = build_stops_2011(zip_path)
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_feather(out_path)
    return df
