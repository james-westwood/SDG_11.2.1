"""Tests for FIX-13: round published counts to whole people (output stage only).

Assumed API (names/signatures the code-writer must provide):

    src/rounding.py
        largest_remainder(values, total=None) -> list[int]
            Floors each value, then gives +1 to the largest fractional
            remainders (ties: earlier index first) until the sum equals
            ``total`` (default round(sum(values))). Raises ValueError on a
            negative value or a negative/inconsistent total.
    src/uk_table.py
        round_published_counts(uk_df) -> DataFrame
            uk_df = combine_nations output. Returns the same shape/columns;
            'individual' Values are whole numbers, grouped so that Served +
            Unserved = Total per (Nation, Local Authority, breakdown), the
            category rows of Sex/Age/Urban-Rural sum to their total row, nation
            totals = sum of their LA rows, UK = sum of nations; percent rows
            recomputed (round(100*part/pop, 2)) from the rounded counts. NaN
            stays NaN. Input frame is not modified.
        main() writes the rounded table.
    sdg_format.to_sdg_format(round_published_counts(uk_df)) gives percentages
    from rounded counts.
"""
import numpy as np
import pandas as pd
import pytest

import rounding
import sdg_format
import uk_table


@pytest.fixture(autouse=True)
def _breakdowns_may_be_absent(monkeypatch):
    """FIX-12: these fixtures carry partial breakdowns on purpose, so list every nation as lacking
    every breakdown. The guard itself is tested in test_uk_table_guards.py."""
    monkeypatch.setattr(uk_table, "NATION_LACKS_BREAKDOWN",
                        {n: ["Sex", "Age", "Urban/Rural"] for n in uk_table.NATIONS})

COLS = ["Year", "Sex", "Age", "Disability Status", "Local Authority",
        "Urban/Rural", "Series", "Observation Status", "Unit Multiplier",
        "Unit Measure", "Value"]
EW, SC, NI = "England and Wales", "Scotland", "Northern Ireland"


def _rows(la, sex, age, pop, served):
    def r(series, measure, value):
        return ["2011", sex, age, "", la, "", series, "Undefined", "Units", measure, value]
    uns = pop - served
    return [r("", "individual", pop), r("Served", "individual", served),
            r("Unserved", "individual", uns),
            r("Served", "percent", round(100 * served / pop, 2)),
            r("Unserved", "percent", round(100 * uns / pop, 2))]


def _table(spec):
    rows = []
    for s in spec:
        rows += _rows(*s)
    return pd.DataFrame(rows, columns=COLS)


def _ew():
    return _table([
        ("A", "", "", 100.4, 90.5), ("A", "male", "", 50.2, 48.3), ("A", "female", "", 50.2, 42.2),
        ("B", "", "", 200.6, 100.3), ("B", "male", "", 100.3, 50.2), ("B", "female", "", 100.3, 50.1)])


@pytest.fixture
def tables():
    sc = _table([("C", "", "", 300.7, 270.1), ("C", "male", "", 140.3, 130.4),
                 ("C", "female", "", 160.4, 139.7)])
    ni = _table([("D", "", "", 100.5, 50.5), ("D", "male", "", 45.2, 20.3),
                 ("D", "female", "", 55.3, 30.2)])
    return {EW: _ew(), SC: sc, NI: ni}


@pytest.fixture
def raw(tables):
    return uk_table.combine_nations(tables)


@pytest.fixture
def rounded(raw):
    return uk_table.round_published_counts(raw)


def _counts(df):
    return df[df["Unit Measure"] == "individual"]


def _v(df, nation, la="", sex="", series="", measure="individual"):
    m = df[(df["Nation"] == nation) & (df["Local Authority"].fillna("") == la)
           & (df["Sex"].fillna("") == sex) & (df["Age"].fillna("") == "")
           & (df["Series"].fillna("") == series) & (df["Unit Measure"] == measure)]
    assert len(m) == 1
    return m["Value"].iloc[0]


# ---- the rounding function
def test_largest_remainder_sums_to_rounded_total():
    out = rounding.largest_remainder([1.4, 1.3, 1.3])  # total 4.0
    assert sum(out) == 4 and sorted(out) == [1, 1, 2]
    assert out[0] == 2  # largest remainder 0.4 gets the extra one


def test_largest_remainder_explicit_total():
    assert rounding.largest_remainder([0.5, 0.5], total=1) == [1, 0]  # tie: earlier index


def test_largest_remainder_exact_integers_unchanged():
    assert rounding.largest_remainder([3.0, 4.0]) == [3, 4]


def test_largest_remainder_zeros_and_empty():
    assert rounding.largest_remainder([0.0, 0.0]) == [0, 0]
    assert rounding.largest_remainder([]) == []


def test_largest_remainder_returns_ints():
    assert all(isinstance(x, int) for x in rounding.largest_remainder([0.6, 0.4]))


def test_largest_remainder_negative_value_rejected():
    with pytest.raises(ValueError):
        rounding.largest_remainder([1.5, -0.5])


def test_largest_remainder_negative_total_rejected():
    with pytest.raises(ValueError):
        rounding.largest_remainder([1.0], total=-1)


# ---- the published table
def test_every_individual_value_is_whole(rounded):
    v = _counts(rounded)["Value"].dropna()
    assert len(v) > 0 and (v == v.round()).all()


def test_input_not_modified_and_shape_kept(raw):
    before = raw.copy()
    out = uk_table.round_published_counts(raw)
    pd.testing.assert_frame_equal(raw, before)
    assert list(out.columns) == list(raw.columns) and len(out) == len(raw)


def test_served_plus_unserved_equals_total_every_group(rounded):
    keys = ["Nation", "Local Authority", "Sex", "Age", "Urban/Rural", "Year"]
    c = _counts(rounded).fillna({k: "" for k in keys})
    wide = c.pivot_table(index=keys, columns="Series", values="Value", aggfunc="sum")
    assert len(wide) > 0
    assert (wide["Served"] + wide["Unserved"] == wide[""]).all()


@pytest.mark.parametrize("nation,la", [(EW, "A"), (EW, "B"), (SC, "C"), (NI, "D"), (EW, ""), ("UK", "")])
def test_sex_categories_sum_to_total(rounded, nation, la):
    for series in ("", "Served", "Unserved"):
        total = _v(rounded, nation, la, series=series)
        parts = _v(rounded, nation, la, "male", series) + _v(rounded, nation, la, "female", series)
        assert parts == total


def test_nation_total_is_sum_of_local_authorities(rounded):
    assert _v(rounded, EW, "") == _v(rounded, EW, "A") + _v(rounded, EW, "B")
    assert _v(rounded, EW, "", series="Served") == (
        _v(rounded, EW, "A", series="Served") + _v(rounded, EW, "B", series="Served"))


@pytest.mark.parametrize("series", ["", "Served", "Unserved"])
@pytest.mark.parametrize("sex", ["", "male", "female"])
def test_nations_sum_to_uk_exactly(rounded, series, sex):
    nations = sum(_v(rounded, n, "", sex, series) for n in (EW, SC, NI))
    assert _v(rounded, "UK", "", sex, series) == nations


def test_percentages_recomputed_from_rounded_counts(rounded):
    for nation in (EW, SC, NI, "UK"):
        pop, served = _v(rounded, nation), _v(rounded, nation, series="Served")
        assert _v(rounded, nation, series="Served", measure="percent") == round(100 * served / pop, 2)


def test_headline_percentage_moves_less_than_0_001_points(raw, rounded):
    # large-count fixture would be realistic; here counts are ~600 so scale up
    big = {n: t.assign(Value=t["Value"].where(t["Unit Measure"] == "percent",
                                              t["Value"] * 1000.37))
           for n, t in {EW: _ew()}.items()}
    big[SC] = _table([("C", "", "", 3000000.7, 2700000.1)])
    big[NI] = _table([("D", "", "", 1000000.5, 500000.5)])
    r = uk_table.combine_nations(big)
    before = _v(r, "UK", series="Served", measure="percent")
    after = _v(uk_table.round_published_counts(r), "UK", series="Served", measure="percent")
    assert abs(after - before) < 0.001


def test_nan_uk_rows_stay_nan():
    t = {EW: _ew(), SC: _table([("C", "", "", 10.4, 5.2)]), NI: _table([("D", "", "", 9.5, 4.5)])}
    t[SC] = t[SC]  # no sex breakdown in SC/NI: UK male row is NaN
    out = uk_table.round_published_counts(uk_table.combine_nations(t))
    uk_male = out[(out["Nation"] == "UK") & (out["Sex"] == "male") & (out["Unit Measure"] == "individual")]
    assert len(uk_male) > 0 and uk_male["Value"].isna().all()


def test_main_writes_whole_people(tmp_path, tables):
    paths = {}
    for n, t in tables.items():
        paths[n] = tmp_path / f"{n[:2]}.csv"
        t.to_csv(paths[n], index=False)
    out = tmp_path / "uk.csv"
    uk_table.main(paths, out)
    df = pd.read_csv(out, dtype={"Local Authority": str})
    v = df[df["Unit Measure"] == "individual"]["Value"].dropna()
    assert len(v) > 0 and (v == v.round()).all()


def test_sdg_format_percentages_come_from_rounded_counts(rounded):
    sdg = sdg_format.to_sdg_format(rounded)
    head = sdg[(sdg["Country"] == "") & (sdg["Sex"] == "") & (sdg["Age"] == "")
               & (sdg["Urban or rural"] == "") & (sdg["Local authority"] == "")]
    assert len(head) == 1
    pop, served = _v(rounded, "UK"), _v(rounded, "UK", series="Served")
    assert head["Value"].iloc[0] == round(100 * served / pop, 2)
    assert (sdg["Value"] >= 0).all() and (sdg["Value"] <= 100).all()
