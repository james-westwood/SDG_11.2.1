"""Tests for the UK table (TASK-12).

Proposed API (src/uk_table.py, imported flat as ``import uk_table``):

    combine_nations(tables: dict[str, pd.DataFrame]) -> pd.DataFrame
        tables maps nation name ("England and Wales", "Scotland",
        "Northern Ireland") to a long-format result table with the existing
        output columns (Year, Sex, Age, Disability Status, Local Authority,
        Urban/Rural, Series, Observation Status, Unit Multiplier, Unit Measure,
        Value). Series blank = total population, Served, Unserved.
        Returns one table with columns ["Nation"] + those 11 columns, in that
        order, identical for every row, containing:
          1. every input row, with Nation = its nation;
          2. a nation-total row set per breakdown (Local Authority == ""),
             summed from LA counts, percentages recomputed from counts;
          3. UK rows (Nation == "UK", Local Authority == "") per breakdown,
             summed from counts across nations.
        Conventions:
          - percent = round(100 * served / pop, 2); Unserved percent =
            round(100 * unserved / pop, 2); never an average of proportions.
          - A breakdown (a Sex/Age/Disability Status/Urban/Rural combination)
            that any nation lacks gets a UK row set whose Value is NaN (not
            0, not omitted). Reason: a UK figure from a subset of nations
            would silently describe only part of the UK and be misleading;
            an explicit blank row documents the gap. A nation lacking a
            breakdown simply has no rows for it (nothing is invented).
    main(inputs: dict[str, str | Path], output: str | Path) -> None
        Reads each nation CSV, combines, writes CSV (index=False; NaN written
        as an empty field).
"""
import math

import numpy as np
import pandas as pd
import pytest

import uk_table

COLS = ["Year", "Sex", "Age", "Disability Status", "Local Authority",
        "Urban/Rural", "Series", "Observation Status", "Unit Multiplier",
        "Unit Measure", "Value"]
EW, SC, NI = "England and Wales", "Scotland", "Northern Ireland"


def _rows(la, sex, age, pop, served):
    """Long-format rows for one (LA, breakdown): pop, served/unserved counts, percents."""
    def r(series, measure, value):
        return ["2011", sex, age, "", la, "", series, "Undefined", "Units", measure, value]
    uns = pop - served
    return [
        r("", "individual", pop),
        r("Served", "individual", served),
        r("Unserved", "individual", uns),
        r("Served", "percent", round(100 * served / pop, 2)),
        r("Unserved", "percent", round(100 * uns / pop, 2)),
    ]


def _table(spec):
    rows = []
    for la, sex, age, pop, served in spec:
        rows += _rows(la, sex, age, pop, served)
    return pd.DataFrame(rows, columns=COLS)


@pytest.fixture
def tables():
    ew = _table([
        ("A", "", "", 100, 90), ("A", "male", "", 50, 48), ("A", "female", "", 50, 42),
        ("A", "", "0-4", 10, 9),
        ("B", "", "", 200, 100), ("B", "male", "", 100, 50), ("B", "female", "", 100, 50),
        ("B", "", "0-4", 20, 10),
    ])
    sc = _table([
        ("C", "", "", 300, 270), ("C", "male", "", 140, 130), ("C", "female", "", 160, 140),
        ("C", "", "0-4", 30, 27),
    ])
    ni = _table([  # no Age breakdown at all
        ("D", "", "", 100, 50), ("D", "male", "", 45, 20), ("D", "female", "", 55, 30),
    ])
    return {EW: ew, SC: sc, NI: ni}


def _get(df, nation, la="", sex="", age="", series="", measure="individual"):
    m = df[(df["Nation"] == nation) & (df["Local Authority"].fillna("") == la)
           & (df["Sex"].fillna("") == sex) & (df["Age"].fillna("") == age)
           & (df["Series"].fillna("") == series) & (df["Unit Measure"] == measure)]
    assert len(m) == 1, f"expected 1 row, got {len(m)} for {nation, la, sex, age, series, measure}"
    return m["Value"].iloc[0]


def test_columns_identical_and_nation_first(tables):
    out = uk_table.combine_nations(tables)
    assert list(out.columns) == ["Nation"] + COLS
    assert set(out["Nation"]) == {EW, SC, NI, "UK"}


def test_columns_aligned_when_nation_table_has_different_column_order(tables):
    tables[SC] = tables[SC][COLS[::-1]]
    out = uk_table.combine_nations(tables)
    assert list(out.columns) == ["Nation"] + COLS
    assert _get(out, SC, la="C") == 300


def test_input_rows_preserved_with_nation(tables):
    out = uk_table.combine_nations(tables)
    assert _get(out, EW, la="B", sex="male", series="Served") == 50
    assert _get(out, NI, la="D", series="Served", measure="percent") == 50.0


def test_nation_total_from_counts_not_average_of_las(tables):
    out = uk_table.combine_nations(tables)
    assert _get(out, EW) == 300
    assert _get(out, EW, series="Served") == 190
    assert _get(out, EW, series="Unserved") == 110
    # 190/300, not mean(90, 50) = 70
    assert _get(out, EW, series="Served", measure="percent") == 63.33
    assert _get(out, EW, series="Unserved", measure="percent") == 36.67


def test_nation_breakdown_row_from_counts(tables):
    out = uk_table.combine_nations(tables)
    assert _get(out, EW, sex="male") == 150
    assert _get(out, EW, sex="male", series="Served") == 98
    assert _get(out, EW, sex="male", series="Served", measure="percent") == 65.33


def test_uk_total_is_sum_served_over_sum_pop(tables):
    out = uk_table.combine_nations(tables)
    assert _get(out, "UK") == 700
    assert _get(out, "UK", series="Served") == 510
    assert _get(out, "UK", series="Unserved") == 190
    # 510/700 = 72.857; the mean of nation percentages would be 67.78
    assert _get(out, "UK", series="Served", measure="percent") == 72.86
    assert _get(out, "UK", series="Unserved", measure="percent") == 27.14


def test_uk_sex_breakdown_from_counts(tables):
    out = uk_table.combine_nations(tables)
    assert _get(out, "UK", sex="male") == 335
    assert _get(out, "UK", sex="male", series="Served") == 248
    assert _get(out, "UK", sex="male", series="Served", measure="percent") == 74.03
    assert _get(out, "UK", sex="female") == 365
    assert _get(out, "UK", sex="female", series="Served", measure="percent") == 71.78


def test_uk_percentages_in_range_and_two_dp(tables):
    out = uk_table.combine_nations(tables)
    pct = out[(out["Unit Measure"] == "percent")]["Value"].dropna().astype(float)
    assert len(pct) > 0
    assert ((pct >= 0) & (pct <= 100)).all()
    assert (pct.round(2) == pct).all()


def test_uk_served_plus_unserved_equals_pop(tables):
    out = uk_table.combine_nations(tables)
    for sex in ("", "male", "female"):
        pop = _get(out, "UK", sex=sex)
        assert _get(out, "UK", sex=sex, series="Served") + _get(out, "UK", sex=sex, series="Unserved") == pop


def test_breakdown_missing_in_one_nation_gives_nan_uk_row_not_zero(tables):
    """Age exists in E&W and Scotland but not NI -> UK Age 0-4 is NaN, not 40 / 0."""
    out = uk_table.combine_nations(tables)
    for series, measure in [("", "individual"), ("Served", "individual"),
                            ("Served", "percent"), ("Unserved", "percent")]:
        v = _get(out, "UK", age="0-4", series=series, measure=measure)
        assert v is not None and math.isnan(float(v)), (series, measure, v)
    # nations that do have it still report it
    assert _get(out, EW, age="0-4") == 30
    assert _get(out, SC, age="0-4", series="Served") == 27


def test_missing_breakdown_not_invented_for_lacking_nation(tables):
    out = uk_table.combine_nations(tables)
    ni_age = out[(out["Nation"] == NI) & (out["Age"].fillna("") != "")]
    assert ni_age.empty


def test_no_zero_values_introduced_for_missing(tables):
    out = uk_table.combine_nations(tables)
    uk_age = out[(out["Nation"] == "UK") & (out["Age"].fillna("") == "0-4")]
    assert uk_age["Value"].isna().all()


def test_main_writes_csv_with_blank_for_nan(tables, tmp_path):
    inputs = {}
    for name, df in tables.items():
        p = tmp_path / f"{name.replace(' ', '_')}.csv"
        df.to_csv(p, index=False)
        inputs[name] = p
    out_path = tmp_path / "SDG_11.2.1_UK_2011.csv"
    uk_table.main(inputs, out_path)
    got = pd.read_csv(out_path, dtype=str, keep_default_na=False)
    assert list(got.columns) == ["Nation"] + COLS
    uk_age = got[(got["Nation"] == "UK") & (got["Age"] == "0-4")]
    assert len(uk_age) > 0 and (uk_age["Value"] == "").all()
    uk_total = got[(got["Nation"] == "UK") & (got["Sex"] == "") & (got["Age"] == "")
                   & (got["Series"] == "Served") & (got["Unit Measure"] == "percent")]
    assert uk_total["Value"].tolist() == ["72.86"]


# ---------------------------------------------------------------- QA round 2
KEYS = ["Year", "Sex", "Age", "Disability Status", "Urban/Rural"]


def _spec_table(spec):
    """spec: (la, sex, age, urban, pop, served); NaN pop/served allowed."""
    rows = []
    for la, sex, age, urban, pop, served in spec:
        for series, measure, val in [
            ("", "individual", pop), ("Served", "individual", served),
            ("Unserved", "individual", pop - served),
            ("Served", "percent", 100 * served / pop if pop else np.nan),
            ("Unserved", "percent", 100 * (pop - served) / pop if pop else np.nan),
        ]:
            rows.append(["2011", sex, age, "", la, urban, series, "Undefined",
                         "Units", measure, val])
    return pd.DataFrame(rows, columns=COLS)


def _combos(df):
    return set(map(tuple, df[KEYS].fillna("").astype(str).values))


@pytest.fixture
def cross_tables():
    ew = _spec_table([
        ("A", "", "", "", 100, 90), ("A", "male", "", "", 50, 45),
        ("A", "", "0-4", "", 10, 9), ("A", "", "0-4", "Urban", 6, 6),
        ("B", "", "", "", 200, 100), ("B", "male", "", "", 100, 50),
        ("B", "", "0-4", "", 20, 10), ("B", "", "0-4", "Urban", 8, 4),
    ])
    sc = _table([("C", "", "", 300, 270), ("C", "male", "", 140, 130)])
    ni = _table([("D", "", "", 100, 50), ("D", "male", "", 45, 20)])
    return {EW: ew, SC: sc, NI: ni}


def test_nation_total_combos_equal_la_row_combos(cross_tables):
    out = uk_table.combine_nations(cross_tables)
    for nation in (EW, SC, NI):
        sub = out[out["Nation"] == nation]
        la_rows = sub[sub["Local Authority"].fillna("") != ""]
        tot_rows = sub[sub["Local Authority"].fillna("") == ""]
        assert _combos(tot_rows) == _combos(la_rows), nation


def test_no_cross_breakdown_invented(cross_tables):
    out = uk_table.combine_nations(cross_tables)
    assert ("2011", "male", "0-4", "", "") not in _combos(out)
    assert ("2011", "male", "", "", "Urban") not in _combos(out)


def test_uk_combos_are_union_of_nation_combos(cross_tables):
    out = uk_table.combine_nations(cross_tables)
    union = set()
    for n in (EW, SC, NI):
        union |= _combos(out[(out["Nation"] == n) & (out["Local Authority"].fillna("") != "")])
    assert _combos(out[out["Nation"] == "UK"]) == union


def test_uk_nan_for_combination_in_only_some_nations(cross_tables):
    out = uk_table.combine_nations(cross_tables)
    plain = out[(out["Nation"] == "UK") & (out["Age"].fillna("") == "0-4")
                & (out["Urban/Rural"].fillna("") == "")]
    assert len(plain) == 5 and plain["Value"].isna().all()
    uk = out[(out["Nation"] == "UK") & (out["Age"].fillna("") == "0-4")
             & (out["Urban/Rural"].fillna("") == "Urban")]
    assert len(uk) == 5 and uk["Value"].isna().all()
    # EW still has real values for the cross breakdown
    m = out[(out["Nation"] == EW) & (out["Local Authority"].fillna("") == "")
            & (out["Age"] == "0-4") & (out["Urban/Rural"] == "Urban")
            & (out["Series"] == "Served") & (out["Unit Measure"] == "individual")]
    assert m["Value"].tolist() == [10]
    # combination present in all three nations is a real sum
    assert _get(out, "UK", sex="male", series="Served") == 45 + 50 + 130 + 20


def test_all_nan_group_gives_nan_not_zero():
    ew = _spec_table([("A", "", "", "", np.nan, np.nan), ("B", "", "", "", np.nan, np.nan),
                      ("A", "male", "", "", 5, 4)])
    sc = _table([("C", "", "", 10, 5), ("C", "male", "", 5, 2)])
    out = uk_table.combine_nations({EW: ew, SC: sc})
    for series, measure in [("", "individual"), ("Served", "individual"),
                            ("Served", "percent")]:
        assert math.isnan(float(_get(out, EW, series=series, measure=measure)))
    # UK total would describe only part of the UK
    assert math.isnan(float(_get(out, "UK")))
    assert _get(out, EW, sex="male") == 5


def test_nation_table_missing_whole_column_is_accepted(tables):
    tables[NI] = tables[NI].drop(columns=["Urban/Rural"])
    out = uk_table.combine_nations(tables)
    assert list(out.columns) == ["Nation"] + COLS
    ni = out[out["Nation"] == NI]
    assert len(ni) > 0
    assert (ni["Urban/Rural"].fillna("") == "").all()
    assert _get(out, "UK", series="Served") == 510


def test_all_nations_nan_gives_all_uk_rows_nan():
    nan_tabs = {n: _spec_table([("X", "", "", "", np.nan, np.nan),
                                ("X", "male", "", "", np.nan, np.nan)])
                for n in (EW, SC, NI)}
    out = uk_table.combine_nations(nan_tabs)
    uk = out[out["Nation"] == "UK"]
    assert len(uk) > 0
    assert uk["Value"].isna().all()


def test_zero_population_percent_is_nan_not_zero_or_error():
    zero = {n: _spec_table([("X", "", "", "", 100, 50), ("X", "female", "", "", 0, 0)])
            for n in (EW, SC, NI)}
    out = uk_table.combine_nations(zero)
    for nation in (EW, "UK"):
        assert _get(out, nation, sex="female") == 0
        assert _get(out, nation, sex="female", series="Served") == 0
        for s in ("Served", "Unserved"):
            v = _get(out, nation, sex="female", series=s, measure="percent")
            assert math.isnan(float(v)), (nation, s, v)
    assert _get(out, "UK", series="Served", measure="percent") == 50.0
