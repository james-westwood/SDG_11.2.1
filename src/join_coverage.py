"""Join coverage checks: how many rows of the left side of a join find a partner.

A join that silently drops rows (a key that lost its leading zeros, a stray space, a stop
missing from NaPTAN) shrinks the result without any error. check_join counts the drops, lists
examples, reports "near misses" (keys that would match after trimming, upper-casing or removing
leading zeros, which are never fixed here) and can enforce a minimum match rate from config.yaml.
"""
import dataclasses
import datetime
import logging
import os
from typing import Any, List, Optional

import pandas as pd

logger = logging.getLogger(__name__)

JOIN_NAMES = (
    "bus_stop_times_to_naptan",
    "bus_trips_to_stop_times",
    "rail_mca_to_msn_tiploc",
    "rail_msn_to_station_locations",
    "rail_station_to_naptan",
    "stops_to_oa_buffers",
    "oa_to_population",
    "oa_to_centroids",
    "oa_to_ruc",
    "oa_to_disability",
    "oa_to_la_lookup",
    "ni_bus_stop_locations",
    "ni_rail_stop_locations",
    "nptdr_bus_locations_to_stops",
    "nptdr_rail_locations_to_qb",
)

_MAX_EXAMPLES = 10

REPORT_COLUMNS = ["join", "n_left", "n_matched", "n_dropped", "match_rate", "min_rate",
                  "n_near_miss", "examples", "timestamp", "input_files", "timetable_date"]


@dataclasses.dataclass
class JoinReport:
    name: str
    n_left: int
    n_matched: int
    n_dropped: int
    match_rate: float
    min_rate: Optional[float] = None
    examples: List[Any] = dataclasses.field(default_factory=list)
    n_near_miss: int = 0
    near_miss_examples: List[Any] = dataclasses.field(default_factory=list)
    breakdown: Optional[pd.DataFrame] = None


class JoinCoverageError(ValueError):
    """A join matched fewer left rows than its configured minimum rate."""

    def __init__(self, message, report):
        super().__init__(message)
        self.report = report


def _normalise(key):
    return str(key).strip().upper().lstrip("0")


def _as_object_series(keys):
    if isinstance(keys, pd.Series):
        return keys.astype(object).reset_index(drop=True)
    return pd.Series(list(keys), dtype=object)


def _matched_mask(left, right):
    """True where the left key equals a right key exactly; nulls never match."""
    return (left.notna() & left.isin(set(right.dropna()))).to_numpy()


def check_join(left_keys, right_keys, name, min_rate=None):
    """Count how many left rows have an exactly equal key on the right.

    Args:
        left_keys: iterable or Series of the left join keys (one per row).
        right_keys: iterable or Series of the right join keys.
        name (str): the join name, used in the log and the error.
        min_rate (float, optional): minimum match rate; below it JoinCoverageError is raised.

    Returns:
        JoinReport
    """
    left = _as_object_series(left_keys)
    right = _as_object_series(right_keys)
    matched = _matched_mask(left, right)
    n_left = len(left)
    n_matched = int(matched.sum())
    rate = n_matched / n_left if n_left else 1.0

    unmatched = left[~matched]
    non_null = unmatched.dropna()
    examples = list(non_null.drop_duplicates().head(_MAX_EXAMPLES))

    right_norm = {_normalise(k) for k in right.dropna()}
    near = non_null[non_null.map(_normalise).isin(right_norm)]
    report = JoinReport(name=name, n_left=n_left, n_matched=n_matched,
                        n_dropped=n_left - n_matched, match_rate=rate, min_rate=min_rate,
                        examples=examples, n_near_miss=len(near),
                        near_miss_examples=list(near.drop_duplicates().head(_MAX_EXAMPLES)))
    logger.info("Join %s: %d of %d left rows matched (%.4f), %d dropped, %d near misses; "
                "examples %s", name, n_matched, n_left, rate, report.n_dropped,
                report.n_near_miss, examples)
    if min_rate is not None and rate < min_rate:
        raise JoinCoverageError(
            f"Join {name}: match rate {rate:.4f} ({n_matched} of {n_left}) is below the "
            f"minimum {min_rate}; {report.n_dropped} dropped, e.g. {examples}", report)
    return report


def coverage_by_group(left_keys, right_keys, groups, name=""):
    """Match counts per group (e.g. ATCO area code), one row per group sorted by group."""
    left = _as_object_series(left_keys)
    right = _as_object_series(right_keys)
    df = pd.DataFrame({"group": list(groups), "matched": _matched_mask(left, right)})
    out = df.groupby("group", sort=True)["matched"].agg(n_left="size", n_matched="sum")
    out = out.reset_index()
    out["n_matched"] = out["n_matched"].astype(int)
    out["n_dropped"] = out["n_left"] - out["n_matched"]
    out["match_rate"] = out["n_matched"] / out["n_left"]
    return out[["group", "n_left", "n_matched", "n_dropped", "match_rate"]]


def record_join(reports, config, left_keys, right_keys, name, breakdown=None):
    """check_join with the threshold from config["join_coverage"], appended to ``reports``.

    Does nothing (returns None) when ``reports`` is None, so callers keep their old behaviour.
    The report is appended before a JoinCoverageError is raised.
    """
    if reports is None:
        return None
    min_rate = ((config or {}).get("join_coverage") or {}).get(name)
    try:
        report = check_join(left_keys, right_keys, name, min_rate=min_rate)
    except JoinCoverageError as err:
        err.report.breakdown = breakdown
        reports.append(err.report)
        raise
    report.breakdown = breakdown
    reports.append(report)
    return report


def _files_for(meta, name):
    files = meta.get("input_files") or []
    if isinstance(files, dict):
        files = files.get(name, [])
    return ";".join(str(f) for f in files)


def write_reports(reports, path, meta):
    """Write or update the join coverage CSV: one row per join, upserted by join name.

    meta: {"timetable_date": ..., "input_files": {join name: [paths]} or [paths]}.
    A report with a breakdown also writes <path stem>_<join name>_by_group.csv.
    """
    path = os.fspath(path)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    now = datetime.datetime.now().isoformat(timespec="seconds")
    rows = [{"join": r.name, "n_left": r.n_left, "n_matched": r.n_matched,
             "n_dropped": r.n_dropped, "match_rate": r.match_rate,
             "min_rate": "" if r.min_rate is None else r.min_rate,
             "n_near_miss": r.n_near_miss,
             "examples": ";".join(str(e) for e in r.examples),
             "timestamp": now, "input_files": _files_for(meta, r.name),
             "timetable_date": meta.get("timetable_date", "")} for r in reports]
    new = pd.DataFrame(rows, columns=REPORT_COLUMNS)
    if os.path.exists(path):
        old = pd.read_csv(path, dtype=str, keep_default_na=False)
        old = old[~old["join"].isin(new["join"])].reindex(columns=REPORT_COLUMNS, fill_value="")
        new = pd.concat([old, new.astype(str)], ignore_index=True)
    new.to_csv(path, index=False)

    stem, _ = os.path.splitext(path)
    for r in reports:
        if r.breakdown is not None:
            r.breakdown.to_csv(f"{stem}_{r.name}_by_group.csv", index=False)
