"""Tests for qa_checks.las_outside_tolerance and its report section (FIX-14).

  las_outside_tolerance(results, census, tolerance=0.005) -> DataFrame
      one row per census LA whose total population (Series blank, individual, whole-LA row)
      differs from census_pop by more than tolerance (relative), or has no results total.
      Columns la, nation, results_pop, census_pop, diff_pct (signed, in percent; NaN
      results_pop for an LA missing from the results). Sorted by abs(diff_pct) descending
      (missing LAs first). Works on the UK table (Nation column, blank-LA rows ignored).
  build_report includes a section listing these LAs.
"""
from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
_qs = importlib.util.spec_from_file_location("qa_checks", REPO_ROOT / "scripts" / "qa_checks.py")
qa = importlib.util.module_from_spec(_qs)
_qs.loader.exec_module(qa)


# --- qa_checks per-LA comparison (new function las_outside_tolerance) ---

def _results_and_census():
    cols = ["Year", "Sex", "Age", "Disability Status", "Local Authority", "Urban/Rural",
            "Series", "Observation Status", "Unit Multiplier", "Unit Measure", "Value"]
    rows = [[2011, "", "", "", la, "", "", "Undefined", "Units", "individual", v]
            for la, v in [("Exact", 1000), ("Inside", 1004), ("High", 1010), ("Low", 980),
                          ("Edge", 1005)]]
    census = pd.DataFrame({
        "la": ["Exact", "Inside", "High", "Low", "Edge", "NoResults"],
        "nation": ["England and Wales"] * 4 + ["Scotland", "Scotland"],
        "census_pop": [1000, 1000, 1000, 1000, 1000, 50]})
    return pd.DataFrame(rows, columns=cols), census


def test_las_outside_tolerance_flags_only_las_beyond_half_percent():
    res, cen = _results_and_census()
    out = qa.las_outside_tolerance(res, cen)
    assert set(out["la"]) == {"High", "Low", "NoResults"}
    assert {"la", "nation", "results_pop", "census_pop", "diff_pct"} <= set(out.columns)


def test_las_outside_tolerance_reports_signed_diff_and_orders_largest_first():
    res, cen = _results_and_census()
    out = qa.las_outside_tolerance(res, cen).set_index("la")
    assert out.loc["High", "diff_pct"] == pytest.approx(1.0)
    assert out.loc["Low", "diff_pct"] == pytest.approx(-2.0)
    assert out.loc["High", "results_pop"] == 1010 and out.loc["High", "census_pop"] == 1000
    assert out.loc["Low", "nation"] == "England and Wales"
    ordered = qa.las_outside_tolerance(res, cen)["la"].tolist()
    assert ordered.index("Low") < ordered.index("High")


def test_las_outside_tolerance_tolerance_argument():
    res, cen = _results_and_census()
    assert set(qa.las_outside_tolerance(res, cen, tolerance=0.02)["la"]) == {"NoResults"}


def test_las_outside_tolerance_empty_when_all_within():
    res, cen = _results_and_census()
    ok = cen[cen["la"].isin(["Exact", "Inside"])]
    assert len(qa.las_outside_tolerance(res, ok)) == 0


def test_las_outside_tolerance_works_on_uk_table_with_nation_and_blank_la_rows():
    res, cen = _results_and_census()
    res.insert(0, "Nation", "England and Wales")
    extra = res.iloc[[0]].copy()
    extra["Local Authority"] = ""
    extra["Value"] = 99999
    res = pd.concat([res, extra], ignore_index=True)
    assert set(qa.las_outside_tolerance(res, cen)["la"]) == {"High", "Low", "NoResults"}


def test_build_report_lists_las_outside_tolerance():
    res, cen = _results_and_census()
    report = qa.build_report(res, cen)
    # a section heading containing "outside tolerance" (any case), listing the flagged LAs
    heads = [l for l in report.splitlines() if l.startswith("#") and "outside tolerance" in l.lower()]
    assert len(heads) == 1
    section = report.split(heads[0], 1)[1].split("\n## ", 1)[0]
    assert "High" in section and "Low" in section and "NoResults" in section
    assert "Exact" not in section and "Inside" not in section
