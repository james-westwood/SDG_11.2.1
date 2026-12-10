"""Unit tests for scripts/qa_checks.py (TASK-13, original issue #352).

API under test (module loaded from scripts/qa_checks.py; flat functions, pandas DataFrames):

  load_results(path) -> DataFrame
      Reads the long-format results CSV (columns Year, Sex, Age, Disability Status,
      Local Authority, Urban/Rural, Series, Observation Status, Unit Multiplier,
      Unit Measure, Value). Blank cells are NaN or "" (the functions must cope with both).
      Sex is "male"/"female" or blank; Series is "Served"/"Unserved" or blank (= total);
      Unit Measure is "individual" or "percent" (percent is 0-100).
  load_census(path) -> DataFrame
      Census reference CSV with columns: la (LA name, matches "Local Authority"),
      nation (e.g. England, Wales), census_pop (int, 2011 usual residents).
      Real source: sum QS303 / KS101 usual residents per LA from nomis (E&W).
  Each check takes the DataFrame(s) and returns a list[str] of failure messages;
  an empty list means the check passed. Only whole-LA rows are used (Sex, Age, Disability
  Status, Urban/Rural all blank):
  check_population_totals(results, census, tolerance=0.005)
      total pop (Series blank, individual) per LA and per nation within relative tolerance.
  check_proportions(results)            every percent Value in [0, 100], not NaN.
  check_sex_sum(results)                male + female == persons (Series blank, individual) per LA.
  check_missing_las(results, census)    every census LA has results rows.
  check_served_unserved_sum(results)    served + unserved == total per LA.
  check_percent_consistency(results)    served percent == served/total*100 within 0.01.
  extreme_las(results, n=10) -> (highest: DataFrame, lowest: DataFrame)
      LA-level served percent; each frame has columns la, percent, sorted
      descending / ascending; n rows (fewer if fewer LAs).
  run_checks(results, census, tolerance=0.005) -> dict[str, list[str]]  (check name -> failures)
  build_report(results, census, tolerance=0.005) -> str  markdown
  main(argv) -> int   argv: --results PATH --census PATH --report PATH [--tolerance F]
      writes the report, returns 0 if all checks pass else 1.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd
import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
_spec = importlib.util.spec_from_file_location("qa_checks", REPO_ROOT / "scripts" / "qa_checks.py")
qa = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(qa)

COLS = [
    "Year", "Sex", "Age", "Disability Status", "Local Authority", "Urban/Rural",
    "Series", "Observation Status", "Unit Multiplier", "Unit Measure", "Value",
]

# name, nation, total, males, served share of total
LAS = [
    (f"LA{i:02d}", "England" if i < 8 else "Wales", 1000 + 100 * i, 480 + 50 * i, i / 12)
    for i in range(12)
]


def _row(la, sex="", series="", measure="individual", value=0):
    return [2011, sex, "", "", la, "", series, "Undefined", "Units", measure, value]


def _la_rows(la, total, males, served):
    f = total - males
    sm = round(males * 0.5)
    sf = served - sm
    pct = round(served / total * 100, 2)
    return [
        _row(la, value=total),
        _row(la, series="Served", value=served),
        _row(la, series="Unserved", value=total - served),
        _row(la, series="Served", measure="percent", value=pct),
        _row(la, series="Unserved", measure="percent", value=round(100 - pct, 2)),
        _row(la, sex="male", value=males),
        _row(la, sex="female", value=f),
        _row(la, sex="male", series="Served", value=sm),
        _row(la, sex="female", series="Served", value=sf),
    ]


def make_results():
    rows = []
    for la, _n, total, males, share in LAS:
        rows += _la_rows(la, total, males, int(total * share))
    return pd.DataFrame(rows, columns=COLS)


def make_census():
    return pd.DataFrame(
        [{"la": la, "nation": n, "census_pop": total} for la, n, total, _m, _s in LAS]
    )


def _set(df, la, mask_kwargs, value):
    """Overwrite Value of the single row matching the filter for one LA."""
    m = df["Local Authority"] == la
    for k, v in mask_kwargs.items():
        m &= df[k] == v
    assert m.sum() == 1
    df.loc[m, "Value"] = value


TOTAL = {"Sex": "", "Series": "", "Unit Measure": "individual"}


# ---------- good data passes ----------

def test_all_checks_pass_on_good_data():
    res = qa.run_checks(make_results(), make_census())
    assert all(v == [] for v in res.values()), res
    assert len(res) >= 6


# ---------- population vs census ----------

def test_population_mismatch_fails_per_la():
    r = make_results()
    _set(r, "LA03", TOTAL, 1300 * 1.02)  # +2% on LA03 only
    out = qa.check_population_totals(r, make_census())
    assert out and any("LA03" in m for m in out)


def test_population_within_tolerance_passes():
    r = make_results()
    _set(r, "LA03", TOTAL, 1300 + 3)  # 0.23%
    assert qa.check_population_totals(r, make_census()) == []


def test_population_tolerance_is_configurable():
    r = make_results()
    _set(r, "LA03", TOTAL, 1300 + 3)
    assert qa.check_population_totals(r, make_census(), tolerance=0.001) != []


def test_nation_total_mismatch_fails_even_if_each_la_within_tolerance():
    # every Welsh LA +0.4% (inside 0.5%) passes; push nation over via a tighter tolerance
    r = make_results()
    c = make_census()
    wales = c["nation"] == "Wales"
    r_w = r["Local Authority"].isin(c.loc[wales, "la"]) & (r["Sex"] == "") & (r["Series"] == "") & (
        r["Unit Measure"] == "individual"
    )
    r.loc[r_w, "Value"] = r.loc[r_w, "Value"] * 1.004
    assert qa.check_population_totals(r, c, tolerance=0.005) == []
    out = qa.check_population_totals(r, c, tolerance=0.003)
    assert any("Wales" in m for m in out)


def test_census_zero_does_not_crash():
    c = make_census()
    c.loc[0, "census_pop"] = 0
    assert isinstance(qa.check_population_totals(make_results(), c), list)


# ---------- proportions ----------

def test_proportion_above_100_fails():
    r = make_results()
    _set(r, "LA05", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, 120.0)
    out = qa.check_proportions(r)
    assert out and any("LA05" in m for m in out)


def test_proportion_negative_fails():
    r = make_results()
    _set(r, "LA05", {"Series": "Unserved", "Unit Measure": "percent", "Sex": ""}, -0.5)
    assert qa.check_proportions(r) != []


def test_proportion_nan_fails():
    r = make_results()
    r["Value"] = r["Value"].astype(float)
    _set(r, "LA05", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, float("nan"))
    assert qa.check_proportions(r) != []


def test_proportion_fraction_one_point_two_is_ok_scale_is_0_100():
    # 1.2 on the 0-100 scale is a valid 1.2 %, not an error
    r = make_results()
    _set(r, "LA05", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, 1.2)
    assert qa.check_proportions(r) == []


def test_proportion_boundaries_0_and_100_pass():
    r = make_results()
    _set(r, "LA05", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, 100.0)
    _set(r, "LA05", {"Series": "Unserved", "Unit Measure": "percent", "Sex": ""}, 0.0)
    assert qa.check_proportions(r) == []


# ---------- sex sum ----------

def test_sex_sum_mismatch_fails():
    r = make_results()
    _set(r, "LA04", {"Sex": "male", "Series": "", "Unit Measure": "individual"}, 9999)
    out = qa.check_sex_sum(r)
    assert out and any("LA04" in m for m in out)


def test_sex_sum_uses_blank_series_rows_not_served():
    # Served-by-sex rows deliberately do not sum to total; the check must ignore them
    assert qa.check_sex_sum(make_results()) == []


# ---------- missing LA ----------

def test_missing_la_fails():
    r = make_results()
    r = r[r["Local Authority"] != "LA07"]
    out = qa.check_missing_las(r, make_census())
    assert out and any("LA07" in m for m in out)


def test_missing_la_also_fails_population_check():
    r = make_results()
    r = r[r["Local Authority"] != "LA07"]
    assert qa.check_population_totals(r, make_census()) != []


def test_extra_la_not_in_census_is_not_missing():
    r = pd.concat([make_results(), pd.DataFrame(_la_rows("Extra", 100, 50, 50), columns=COLS)])
    assert qa.check_missing_las(r, make_census()) == []


# ---------- served + unserved, percent consistency ----------

def test_served_plus_unserved_mismatch_fails():
    r = make_results()
    _set(r, "LA02", {"Series": "Unserved", "Sex": "", "Unit Measure": "individual"}, 5)
    out = qa.check_served_unserved_sum(r)
    assert out and any("LA02" in m for m in out)


def test_percent_inconsistent_with_counts_fails():
    r = make_results()
    # LA06 has served share 0.5 -> 50.0 %; claim 60.0
    _set(r, "LA06", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, 60.0)
    out = qa.check_percent_consistency(r)
    assert out and any("LA06" in m for m in out)


def test_percent_rounding_within_tolerance_passes():
    r = make_results()
    m = (r["Series"] == "Served") & (r["Unit Measure"] == "percent") & (r["Local Authority"] == "LA06")
    r.loc[m, "Value"] = r.loc[m, "Value"] + 0.004
    assert qa.check_percent_consistency(r) == []


# ---------- top / bottom ----------

def test_extreme_las_returns_ten_highest_and_lowest_in_order():
    big = []
    for i in range(25):
        big += _la_rows(f"B{i:02d}", 1000, 500, i * 40)
    r = pd.DataFrame(big, columns=COLS)
    hi, lo = qa.extreme_las(r, n=10)
    assert list(hi["la"]) == [f"B{i:02d}" for i in range(24, 14, -1)]
    assert list(lo["la"]) == [f"B{i:02d}" for i in range(10)]
    assert hi["percent"].iloc[0] == pytest.approx(96.0)
    assert lo["percent"].iloc[0] == pytest.approx(0.0)


def test_extreme_las_fewer_than_n():
    hi, lo = qa.extreme_las(make_results(), n=50)
    assert len(hi) == 12 and len(lo) == 12


# ---------- report + main ----------

def _write(tmp_path, results, census):
    rp, cp = tmp_path / "res.csv", tmp_path / "census.csv"
    results.to_csv(rp, index=False)
    census.to_csv(cp, index=False)
    return rp, cp


def test_build_report_lists_extremes_and_status():
    text = qa.build_report(make_results(), make_census())
    assert isinstance(text, str) and text.lstrip().startswith("#")
    assert "LA11" in text and "LA00" in text  # highest / lowest
    assert "PASS" in text and "FAIL" not in text


def test_build_report_marks_failures():
    r = make_results()
    _set(r, "LA05", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, 120.0)
    text = qa.build_report(r, make_census())
    assert "FAIL" in text and "LA05" in text


def test_main_returns_0_and_writes_report_on_good_data(tmp_path):
    rp, cp = _write(tmp_path, make_results(), make_census())
    out = tmp_path / "docs" / "qa_report.md"
    out.parent.mkdir()
    code = qa.main(["--results", str(rp), "--census", str(cp), "--report", str(out)])
    assert code == 0
    assert out.exists() and "LA11" in out.read_text()


def test_main_returns_1_on_bad_data_but_still_writes_report(tmp_path):
    r = make_results()
    _set(r, "LA05", {"Series": "Served", "Unit Measure": "percent", "Sex": ""}, 120.0)
    rp, cp = _write(tmp_path, r, make_census())
    out = tmp_path / "qa_report.md"
    code = qa.main(["--results", str(rp), "--census", str(cp), "--report", str(out)])
    assert code == 1
    assert "FAIL" in out.read_text()


def test_main_roundtrip_through_csv_catches_missing_la(tmp_path):
    r = make_results()
    r = r[r["Local Authority"] != "LA07"]
    rp, cp = _write(tmp_path, r, make_census())
    out = tmp_path / "qa_report.md"
    assert qa.main(["--results", str(rp), "--census", str(cp), "--report", str(out)]) == 1
