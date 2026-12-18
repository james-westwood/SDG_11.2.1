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
  All LA-level checks above ignore rows with a blank Local Authority (nation and UK rows
  of the UK table), so those rows are only judged by check_nation_uk_sums.
  check_nation_uk_sums(results) -> list[str]   (FIX-05)
      Only meaningful when results has a Nation column (the UK table from
      src/uk_table.combine_nations). Nation rows (Nation set, LA blank) and UK rows
      (Nation "UK", LA blank) are compared with the LA rows they sum: each nation's count
      rows equal the sum of its LA rows, and each UK count row equals the sum of the nation
      rows, per breakdown (Sex, Age, Disability, Urban/Rural) and Series. Every nation or UK
      percent row (Served / Unserved) equals 100*served/pop of its counts within 0.01.
      A NaN nation or UK row (that nation absent from the UK table) is not a failure.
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



# ---------- UK table: Nation column (FIX-05) ----------
#
# The UK fixtures are built with src/uk_table.combine_nations from tiny per-nation tables
# with complete breakdowns (Served and Unserved for each sex), so every nation-total, UK and
# percent row is the real shape of the UK table. make_results() is not used here: it has no
# Unserved-by-sex rows, which makes combine_nations emit NaN percent rows for the sex breakdowns.

_uk_spec = importlib.util.spec_from_file_location("uk_table_under_test", REPO_ROOT / "src" / "uk_table.py")
uk = importlib.util.module_from_spec(_uk_spec)
_uk_spec.loader.exec_module(uk)


@pytest.fixture(autouse=True)
def _breakdowns_may_be_absent(monkeypatch):
    """FIX-12: the tiny UK fixtures here have partial breakdowns, so list every nation as lacking
    every breakdown. The guard itself is tested in test_uk_table_guards.py."""
    monkeypatch.setattr(uk, "NATION_LACKS_BREAKDOWN", {n: ["Sex", "Age", "Urban/Rural"] for n in uk.NATIONS})

EW_LAS = [(f"EW{i:02d}", 1000 + 100 * i, 480 + 50 * i, 0.40 + 0.02 * i) for i in range(8)]
SCOT_LAS = [(f"SC{i:02d}", 1500 + 100 * i, 730 + 40 * i, 0.40 + 0.02 * i) for i in range(4)]
NI_LAS = [(f"NI{i:02d}", 900 + 100 * i, 440 + 40 * i, 0.45 + 0.02 * i) for i in range(3)]

# check names from the E&W-only run (no Nation column); the UK run adds one more
BASE_CHECKS = list(qa.run_checks(make_results(), make_census()).keys())


def _nation_table(las):
    """Long-format nation table: per LA, the _la_rows shape plus Unserved by sex."""
    rows = []
    for la, total, males, share in las:
        served = round(total * share)
        sm = round(males * 0.5)
        sf = served - sm
        rows += _la_rows(la, total, males, served)
        rows.append(_row(la, sex="male", series="Unserved", value=males - sm))
        rows.append(_row(la, sex="female", series="Unserved", value=(total - males) - sf))
    return pd.DataFrame(rows, columns=COLS)


def make_uk_results():
    """UK table with E&W, Scotland and NI all present."""
    return uk.combine_nations({
        uk.EW: _nation_table(EW_LAS),
        uk.SCOTLAND: _nation_table(SCOT_LAS),
        uk.NI: _nation_table(NI_LAS),
    })


def make_uk_results_no_ni():
    """UK table with Northern Ireland absent, so its UK rows are NaN by design."""
    return uk.combine_nations({uk.EW: _nation_table(EW_LAS), uk.SCOTLAND: _nation_table(SCOT_LAS)})


def make_uk_census(with_ni=True):
    rows = [{"la": la, "nation": uk.EW, "census_pop": t} for la, t, _m, _s in EW_LAS]
    rows += [{"la": la, "nation": uk.SCOTLAND, "census_pop": t} for la, t, _m, _s in SCOT_LAS]
    if with_ni:
        rows += [{"la": la, "nation": uk.NI, "census_pop": t} for la, t, _m, _s in NI_LAS]
    return pd.DataFrame(rows)


def _uk_mask(df, nation, la="", series="", sex="", measure="individual", year="2011"):
    """Mask for exactly one row: a nation (or "UK") row when la is blank, else an LA row."""
    m = (
        (df["Year"].astype(str) == year)
        & (df["Nation"] == nation)
        & (df["Local Authority"] == la)
        & (df["Series"] == series)
        & (df["Sex"] == sex)
        & (df["Unit Measure"] == measure)
    )
    assert m.sum() == 1, f"{nation!r} la={la!r} series={series!r} sex={sex!r} {measure} {year}: {m.sum()} rows"
    return m


def _uk_bump(df, nation, delta, **kw):
    m = _uk_mask(df, nation, **kw)
    df.loc[m, "Value"] = df.loc[m, "Value"].astype(float) + delta
    return df


def _nation_check(results):
    fn = getattr(qa, "check_nation_uk_sums", None)
    if fn is None:
        pytest.fail("scripts/qa_checks.py has no check_nation_uk_sums() yet (FIX-05)")
    return fn(results)


def _extra_failures(res):
    """Results of the checks that exist only when a Nation column is present."""
    return {k: v for k, v in res.items() if k not in BASE_CHECKS}


# ----- fixture sanity: hand-computed totals, so the fixture itself is checked -----

def test_uk_fixture_has_nation_uk_and_la_rows_with_hand_totals():
    t = make_uk_results()
    assert "Nation" in t.columns
    assert set(t["Nation"]) == {uk.EW, uk.SCOTLAND, uk.NI, uk.UK}
    ew = sum(total for _la, total, _m, _s in EW_LAS)
    sc = sum(total for _la, total, _m, _s in SCOT_LAS)
    ni = sum(total for _la, total, _m, _s in NI_LAS)
    assert float(t.loc[_uk_mask(t, uk.EW), "Value"].iloc[0]) == ew
    assert float(t.loc[_uk_mask(t, uk.SCOTLAND), "Value"].iloc[0]) == sc
    assert float(t.loc[_uk_mask(t, uk.NI), "Value"].iloc[0]) == ni
    assert float(t.loc[_uk_mask(t, uk.UK), "Value"].iloc[0]) == ew + sc + ni


# ----- good data passes -----

def test_uk_good_data_passes_nation_uk_check():
    assert _nation_check(make_uk_results()) == []


def test_uk_good_data_passes_all_checks():
    res = qa.run_checks(make_uk_results(), make_uk_census())
    assert all(v == [] for v in res.values()), res
    assert len(res) == len(BASE_CHECKS) + 1


def test_uk_table_csv_roundtrip_passes(tmp_path):
    p = tmp_path / "uk.csv"
    make_uk_results().to_csv(p, index=False)  # blank LA and Sex become empty cells
    back = qa.load_results(p)
    assert _nation_check(back) == []
    assert all(v == [] for v in qa.run_checks(back, make_uk_census()).values())


def test_eandw_only_combined_table_passes_nation_check():
    t = uk.combine_nations({uk.EW: _nation_table(EW_LAS)})
    assert _nation_check(t) == []


# ----- wrong nation total, wrong UK total, wrong breakdown -----

def test_wrong_nation_total_fails_nation_check():
    t = _uk_bump(make_uk_results(), uk.EW, 50)  # England and Wales persons, blank LA
    out = _nation_check(t)
    assert out and any(uk.EW in m for m in out)


def test_wrong_uk_total_fails_nation_check():
    t = _uk_bump(make_uk_results(), uk.UK, 50)  # UK persons (series blank), year 2011
    out = _nation_check(t)
    assert out
    # the message must name the UK row and its breakdown/series ("total" = blank Series)
    named = [m for m in out if "UK" in m and "total" in m.lower()]
    assert named, out


def test_wrong_nation_breakdown_row_fails_nation_check():
    # Scotland, male, Served: a breakdown row, not the persons total
    t = _uk_bump(make_uk_results(), uk.SCOTLAND, 10, series="Served", sex="male")
    out = _nation_check(t)
    assert out and any(uk.SCOTLAND in m for m in out)


def test_wrong_nation_total_reported_by_run_checks():
    t = _uk_bump(make_uk_results(), uk.EW, 50)
    failing = {k: v for k, v in _extra_failures(qa.run_checks(t, make_uk_census())).items() if v}
    assert len(failing) == 1, failing


def test_wrong_uk_total_reported_by_run_checks():
    t = _uk_bump(make_uk_results(), uk.UK, 50)
    failing = {k: v for k, v in _extra_failures(qa.run_checks(t, make_uk_census())).items() if v}
    assert len(failing) == 1, failing


# ----- percent rows of nation and UK -----

def test_wrong_nation_percent_fails_nation_check():
    t = _uk_bump(make_uk_results(), uk.SCOTLAND, 5.0, series="Served", measure="percent")
    out = _nation_check(t)
    assert out and any(uk.SCOTLAND in m for m in out)


def test_wrong_uk_percent_fails_nation_check():
    t = _uk_bump(make_uk_results(), uk.UK, 5.0, series="Unserved", measure="percent")
    out = _nation_check(t)
    assert out and any("UK" in m for m in out)


def test_nation_percent_within_rounding_passes():
    t = _uk_bump(make_uk_results(), uk.SCOTLAND, 0.004, series="Served", measure="percent")
    assert _nation_check(t) == []


# ----- NaN UK rows when a nation is absent -----

def test_uk_rows_nan_when_ni_absent_fixture_precondition():
    t = make_uk_results_no_ni()
    assert pd.isna(t.loc[_uk_mask(t, uk.UK), "Value"]).all()
    assert pd.isna(t.loc[_uk_mask(t, uk.UK, series="Served", measure="percent"), "Value"]).all()


def test_uk_nan_rows_for_absent_nation_are_not_failures():
    assert _nation_check(make_uk_results_no_ni()) == []


def test_uk_nan_rows_are_not_failures_in_run_checks():
    res = qa.run_checks(make_uk_results_no_ni(), make_uk_census(with_ni=False))
    assert all(v == [] for v in res.values()), res


def test_nan_uk_rows_do_not_hide_wrong_present_nation_total():
    t = _uk_bump(make_uk_results_no_ni(), uk.EW, 50)
    out = _nation_check(t)
    assert out and any(uk.EW in m for m in out)


# ----- blank-LA rows are ignored by LA-level checks -----

def test_blank_la_rows_do_not_fail_la_checks_on_uk_table():
    t, c = make_uk_results(), make_uk_census()
    assert qa.check_population_totals(t, c) == []
    assert qa.check_proportions(t) == []
    assert qa.check_sex_sum(t) == []
    assert qa.check_missing_las(t, c) == []
    assert qa.check_served_unserved_sum(t) == []
    assert qa.check_percent_consistency(t) == []


def test_wrong_nation_total_is_not_reported_by_la_checks():
    t = _uk_bump(make_uk_results(), uk.EW, 50)
    c = make_uk_census()
    assert qa.check_population_totals(t, c) == []
    assert qa.check_sex_sum(t) == []
    assert qa.check_served_unserved_sum(t) == []
    assert qa.check_percent_consistency(t) == []


def test_extreme_las_ignores_blank_la_rows():
    t = make_uk_results()
    hi, lo = qa.extreme_las(t, n=100)
    n_las = len(EW_LAS) + len(SCOT_LAS) + len(NI_LAS)
    for frame in (hi, lo):
        names = list(frame["la"])
        assert len(names) == n_las, names
        assert "" not in names
        assert not {uk.EW, uk.SCOTLAND, uk.NI, uk.UK} & set(names)


def test_blank_la_row_folded_into_la_fails():
    # the England and Wales persons total (blank LA) is relabelled as EW03,
    # so EW03 gets a second total row and the nation total goes missing
    t = make_uk_results()
    t.loc[_uk_mask(t, uk.EW), "Local Authority"] = "EW03"
    out = qa.check_population_totals(t, make_uk_census())
    assert out and any("EW03" in m for m in out)
    assert _nation_check(t) != []


def test_run_checks_adds_one_nation_check_only_when_nation_column_present():
    plain = qa.run_checks(make_results(), make_census())
    assert len(plain) == 6
    assert all(v == [] for v in plain.values())
    with_nation = qa.run_checks(make_uk_results(), make_uk_census())
    assert len(_extra_failures(with_nation)) == 1


def test_eandw_only_input_without_nation_column_keeps_six_checks_passing():
    res = qa.run_checks(make_results(), make_census())
    assert list(res) == BASE_CHECKS
    assert all(v == [] for v in res.values()), res


# ----- complete three-nation table: blanked values (FIX-05 rule) -----
#
# A NaN UK or nation value is only acceptable when a nation is absent (or lacks that
# breakdown). On a complete table with all three nations, every blanked value must fail.

def test_complete_table_blanked_uk_persons_value_fails():
    t = make_uk_results()
    t.loc[_uk_mask(t, uk.UK), "Value"] = float("nan")
    out = _nation_check(t)
    assert out and any("UK" in m for m in out), out


def test_complete_table_missing_uk_rows_fails():
    t = make_uk_results()
    t = t[t["Nation"] != uk.UK].reset_index(drop=True)
    out = _nation_check(t)
    assert out and any("UK" in m for m in out), out


def test_complete_table_blanked_scotland_persons_total_fails():
    # Scotland's LA rows all have values, so a NaN nation total is a failure
    t = make_uk_results()
    t.loc[_uk_mask(t, uk.SCOTLAND), "Value"] = float("nan")
    out = _nation_check(t)
    assert out and any(uk.SCOTLAND in m for m in out), out


def test_complete_table_blanked_nation_percent_row_fails():
    # Scotland's Served percent is blank while its counts exist
    t = make_uk_results()
    t.loc[_uk_mask(t, uk.SCOTLAND, series="Served", measure="percent"), "Value"] = float("nan")
    out = _nation_check(t)
    assert out and any(uk.SCOTLAND in m for m in out), out


# ----- multi-year: Year is part of the grouping key -----

def _two_year_uk(delta_2012=0.0):
    """UK table with the same nation tables for 2011 and 2012 (each year internally correct),
    then optionally 2012 England and Wales persons total moved by delta_2012."""
    def years(df):
        parts = []
        for y in (2011, 2012):
            c = df.copy()
            c["Year"] = y
            parts.append(c)
        return pd.concat(parts, ignore_index=True)

    from unittest import mock
    # FIX-12 makes combine_nations reject two years; qa_checks must still group by Year, so
    # bypass only that guard to build the multi-year input.
    with mock.patch.object(uk, "_check_years", lambda cleaned: None):
        t = uk.combine_nations({
            uk.EW: years(_nation_table(EW_LAS)),
            uk.SCOTLAND: years(_nation_table(SCOT_LAS)),
            uk.NI: years(_nation_table(NI_LAS)),
        })
    if delta_2012:
        t = _uk_bump(t, uk.EW, delta_2012, year="2012")
    return t


def test_two_years_each_internally_correct_passes():
    t = _two_year_uk()
    assert set(t["Year"].astype(str)) == {"2011", "2012"}
    assert _nation_check(t) == []


def test_two_years_wrong_2012_total_fails():
    t = _two_year_uk(delta_2012=1)  # England and Wales persons 2012 off by 1
    assert _nation_check(t) != []


def test_two_years_errors_that_cancel_across_years_still_fail():
    # 2011 EW persons -1 and 2012 EW persons +1: totals over both years agree, so only
    # a check whose grouping key includes Year can see the error
    t = _two_year_uk()
    t = _uk_bump(t, uk.EW, -1, year="2011")
    t = _uk_bump(t, uk.EW, 1, year="2012")
    assert _nation_check(t) != []
