"""Tests for the SDG data team output format (TASK-15).

Proposed API (src/sdg_format.py, imported flat as ``import sdg_format``):

    SDG_COLUMNS = ["Year", "Series", "Units", "Country", "Local authority", "Sex",
                   "Age", "Disability status", "Urban or rural",
                   "Observation status", "Value"]
    to_sdg_format(uk_df) -> DataFrame
        uk_df is the uk_table output (Nation + 11 columns). Result has exactly
        SDG_COLUMNS in that order, one row per (Year, Country, Local authority,
        Sex, Age, Disability status, Urban or rural) combination.
    main(input, outdir) -> None
        input = UK table CSV path; writes outdir/indicator_11-2-1.csv and
        outdir/indicator_11-2-1.xlsx (sheet 1, same content), creating outdir.

Format verified against ONSdigital/sdg-data indicator_11-1-1.csv: header
Year,Series,Units,<breakdowns...>,Observation status,GeoCode,Value; Units
"Percentage (%)"; Series like "Dwellings (%)"; Observation status "Normal
value"; headline row = all breakdowns blank. 11.2.1 has no data on the platform.
GeoCode is deliberately NOT a column: the results carry no LA codes.
Decisions encoded here:
  - Only "Served" percent rows (the indicator) go out; counts and Unserved do not.
  - NaN Values are DROPPED (open-sdg omits missing; a UK row for an incomplete
    breakdown must not appear as a figure).
  - UK headline: Country blank. Nation rows: Country = nation, LA blank.
    LA rows: Country = nation, Local authority = name.
  - Series is one constant non-empty string ending "(%)"; Units "Percentage (%)";
    Observation status "Normal value" on every row.
"""
import numpy as np
import pandas as pd
import pytest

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
EXPECTED = ["Year", "Series", "Units", "Country", "Local authority", "Sex", "Age",
            "Disability status", "Urban or rural", "Observation status", "Value"]
BREAKDOWN = ["Year", "Country", "Local authority", "Sex", "Age",
             "Disability status", "Urban or rural"]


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


@pytest.fixture
def uk_df():
    ew = _table([("A", "", "", 100, 90), ("A", "male", "", 50, 48),
                 ("A", "female", "", 50, 42), ("A", "", "0-4", 10, 9),
                 ("B", "", "", 200, 100), ("B", "male", "", 100, 50),
                 ("B", "female", "", 100, 50), ("B", "", "0-4", 20, 10)])
    sc = _table([("C", "", "", 300, 270), ("C", "male", "", 140, 130),
                 ("C", "female", "", 160, 140), ("C", "", "0-4", 30, 27)])
    ni = _table([("D", "", "", 100, 50), ("D", "male", "", 45, 20),
                 ("D", "female", "", 55, 30)])  # no Age breakdown: UK 0-4 is NaN
    return uk_table.combine_nations({EW: ew, SC: sc, NI: ni})


@pytest.fixture
def out(uk_df):
    return sdg_format.to_sdg_format(uk_df)


def _blank(s):
    return s.isna() | (s.astype(str).str.strip() == "")


def _sel(df, **kw):
    m = pd.Series(True, index=df.index)
    for k, v in kw.items():
        col = k.replace("_", " ").capitalize() if k != "la" else "Local authority"
        m &= _blank(df[col]) if v == "" else (df[col].astype(str) == v)
    return df[m]


def test_exact_column_order(out):
    assert list(out.columns) == EXPECTED
    assert list(sdg_format.SDG_COLUMNS) == EXPECTED


def test_only_served_percentage_rows(out, uk_df):
    assert (out["Units"] == "Percentage (%)").all()
    assert out["Series"].nunique() == 1 and out["Series"].iloc[0].endswith("(%)")
    assert (out["Observation status"] == "Normal value").all()
    assert "GeoCode" not in out.columns
    assert pd.to_numeric(out["Value"]).max() <= 100  # no counts (pops are 100+)
    served_pct = uk_df[(uk_df["Series"] == "Served") & (uk_df["Unit Measure"] == "percent")
                       & uk_df["Value"].notna()]
    assert len(out) == len(served_pct)


def test_unserved_percent_not_present(out):
    # Unserved % for headline UK would be 100 - served; the row set must hold served only.
    head = _sel(out, country="", la="", sex="", age="", disability_status="", urban_or_rural="")
    assert len(head) == 1
    assert head["Value"].iloc[0] == pytest.approx(round(100 * (90 + 100 + 270 + 50) / 700, 2))


def test_values_are_percentages_0_to_100(out):
    v = pd.to_numeric(out["Value"])
    assert v.notna().all()
    assert ((v >= 0) & (v <= 100)).all()
    assert (v > 1).any()  # not fractions 0-1


def test_headline_row_all_breakdowns_blank(out):
    head = out[_blank(out["Country"]) & _blank(out["Local authority"])
               & _blank(out["Sex"]) & _blank(out["Age"])
               & _blank(out["Disability status"]) & _blank(out["Urban or rural"])]
    assert len(head) == 1
    assert str(head["Year"].iloc[0]) in ("2011", "2011.0")
    # blank, never "Total"/"UK"
    for c in BREAKDOWN[1:]:
        assert not out[c].astype(str).str.contains("Total|^UK$", regex=True).any()


def test_nation_total_rows(out):
    for nation, exp in [(EW, round(100 * 190 / 300, 2)), (SC, 90.0), (NI, 50.0)]:
        r = _sel(out, country=nation, la="", sex="", age="")
        assert len(r) == 1, nation
        assert r["Value"].iloc[0] == pytest.approx(exp)


def test_local_authority_rows(out):
    r = _sel(out, country=EW, la="A", sex="", age="")
    assert len(r) == 1 and r["Value"].iloc[0] == pytest.approx(90.0)


def test_sex_breakdown_row_uk(out):
    r = _sel(out, country="", la="", sex="male", age="")
    assert len(r) == 1
    assert r["Value"].iloc[0] == pytest.approx(round(100 * (48 + 50 + 130 + 20) / 335, 2))


def test_nan_values_dropped_uk_age_breakdown_absent(out):
    # NI lacks Age, so the UK 0-4 value is NaN in the UK table and must have no row.
    assert len(_sel(out, country="", la="", age="0-4")) == 0
    assert out["Value"].notna().all()
    # but nations that have 0-4 keep theirs
    assert len(_sel(out, country=SC, la="", age="0-4")) == 1


def test_one_row_per_breakdown_combination(out):
    key = out[BREAKDOWN].fillna("").astype(str)
    assert not key.duplicated().any()


def test_blank_cells_not_nan_strings(out):
    for c in BREAKDOWN[1:]:
        assert not out[c].astype(str).isin(["nan", "None"]).any()


def test_main_writes_csv_and_xlsx_with_same_content(uk_df, tmp_path):
    src = tmp_path / "uk.csv"
    uk_df.to_csv(src, index=False)
    outdir = tmp_path / "sdg_format"
    sdg_format.main(src, outdir)
    csv_p = outdir / "indicator_11-2-1.csv"
    xlsx_p = outdir / "indicator_11-2-1.xlsx"
    assert csv_p.exists() and xlsx_p.exists()
    csv = pd.read_csv(csv_p, dtype=str, keep_default_na=False)
    assert list(csv.columns) == EXPECTED
    xl = pd.read_excel(xlsx_p, dtype=str, keep_default_na=False, engine="openpyxl")
    assert list(xl.columns) == EXPECTED
    assert len(csv) == len(xl) > 0
    c = csv.drop(columns="Value").reset_index(drop=True)
    x = xl.drop(columns="Value").reset_index(drop=True)
    pd.testing.assert_frame_equal(c, x)
    np.testing.assert_allclose(pd.to_numeric(csv["Value"]), pd.to_numeric(xl["Value"]))
    # file content equals the in-memory conversion
    mem = sdg_format.to_sdg_format(uk_df)
    assert len(mem) == len(csv)
