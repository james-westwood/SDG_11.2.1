"""FIX-12 (UK table): guard rails in src/uk_table.py, on tiny synthetic frames.

API ASSUMED (all ValueError, messages name the nation and the offending value):

    combine_nations(tables)
        - every nation table must have the same single Year: a nation with two Years, or nations
          with different Years, raises ValueError naming the Years.
        - Series must be within {"", "Served", "Unserved"} (case-sensitive; "served" raises).
        - the breakdown sum check no longer skips a missing breakdown: a nation must carry the full
          category set for each of Sex (male, female), Age (19 bins) and Urban/Rural (Urban, Rural)
          unless it is listed in the module constant NATION_LACKS_BREAKDOWN, assumed to be
          {NI: ["Urban/Rural"]} (dict nation -> list of breakdown columns). Error names the nation
          and the breakdown. A present-but-partial set (e.g. only "male") also raises.
    check_uk_equals_nations(df)    NEW public helper, called by round_published_counts on its result
        and by main. Raises ValueError when, for any breakdown and Series of a count row set, the UK
        Value differs from the sum of the three nation Values (NaN UK rows are skipped).
        Returns None when consistent.
NOTE: the older fixtures in test_uk_table.py (partial breakdowns, no Urban/Rural for E&W) will need
completing once the missing-breakdown guard exists.
"""
import re

import pandas as pd
import pytest

import uk_table
from tests.test_uk_table import COLS, EW, SC, NI, AGE_BINS, _cat_table, _names


def _full_spec(la="X", pop=190, served=100, urban_rural=True):
    spec = [(la, "", "", "", "", pop, served),
            (la, "male", "", "", "", 90, 50), (la, "female", "", "", "", 100, 50)]
    spec += [(la, "", a, "", "", 10, 5) for a in AGE_BINS]
    if urban_rural:
        spec += [(la, "", "", "", "Urban", 120, 60), (la, "", "", "", "Rural", 70, 40)]
    return spec


def _full(**kw):
    return _cat_table(_full_spec(**kw))


@pytest.fixture
def full_tables():
    return {EW: _full(la="A"), SC: _full(la="C"), NI: _full(la="D", urban_rural=False)}


def test_complete_tables_are_accepted(full_tables):
    out = uk_table.combine_nations(full_tables)
    assert set(out["Nation"]) == {EW, SC, NI, "UK"}


# ---- Year ---------------------------------------------------------------------------------------
def test_nations_with_different_years_raise(full_tables):
    full_tables[SC] = full_tables[SC].assign(Year="2021")
    with pytest.raises(ValueError, match=_names("Year", "2011", "2021")):
        uk_table.combine_nations(full_tables)


def test_one_nation_with_two_years_raises_naming_it(full_tables):
    extra = full_tables[EW].assign(Year="2021")
    full_tables[EW] = pd.concat([full_tables[EW], extra], ignore_index=True)
    with pytest.raises(ValueError, match=_names(EW, "Year")):
        uk_table.combine_nations(full_tables)


def test_single_shared_year_is_accepted(full_tables):
    for n in full_tables:
        full_tables[n] = full_tables[n].assign(Year="2021")
    uk_table.combine_nations(full_tables)


# ---- Series -------------------------------------------------------------------------------------
@pytest.mark.parametrize("bad", ["served", "SERVED", "Total", "Unserved "])
def test_series_outside_blank_served_unserved_raises_naming_value(full_tables, bad):
    full_tables[SC].loc[1, "Series"] = bad
    with pytest.raises(ValueError, match=_names(SC, "Series", re.escape(bad.strip()))):
        uk_table.combine_nations(full_tables)


# ---- missing breakdown --------------------------------------------------------------------------
def test_nation_without_urban_rural_raises_unless_it_never_has_one(full_tables):
    full_tables[EW] = _full(la="A", urban_rural=False)
    with pytest.raises(ValueError, match=_names(EW, "Urban/Rural")):
        uk_table.combine_nations(full_tables)


def test_ni_without_urban_rural_is_allowed_and_listed_explicitly(full_tables):
    assert "Urban/Rural" in uk_table.NATION_LACKS_BREAKDOWN[NI]
    uk_table.combine_nations(full_tables)  # NI has no Urban/Rural in full_tables


def test_nation_without_age_breakdown_raises(full_tables):
    spec = [r for r in _full_spec(la="C") if r[2] == ""]
    full_tables[SC] = _cat_table(spec)
    with pytest.raises(ValueError, match=_names(SC, "Age")):
        uk_table.combine_nations(full_tables)


def test_nation_with_only_one_sex_raises(full_tables):
    spec = [r for r in _full_spec(la="A") if r[1] != "female"]
    full_tables[EW] = _cat_table(spec)
    with pytest.raises(ValueError, match=_names(EW, "Sex")):
        uk_table.combine_nations(full_tables)


def test_ni_missing_sex_still_raises(full_tables):
    spec = [r for r in _full_spec(la="D", urban_rural=False) if r[1] == ""]
    full_tables[NI] = _cat_table(spec)
    with pytest.raises(ValueError, match=_names(NI, "Sex")):
        uk_table.combine_nations(full_tables)


# ---- UK total equals sum of nations after rounding ----------------------------------------------
def _published(full_tables):
    return uk_table.round_published_counts(uk_table.combine_nations(full_tables))


def test_published_uk_counts_equal_sum_of_nations(full_tables):
    out = _published(full_tables)
    assert uk_table.check_uk_equals_nations(out) is None
    c = out[(out["Unit Measure"] == "individual") & (out["Local Authority"] == "")
            & (out["Sex"] == "") & (out["Age"] == "") & (out["Urban/Rural"] == "")
            & (out["Disability Status"] == "") & (out["Series"] == "")]
    assert c.loc[c["Nation"] == "UK", "Value"].iloc[0] == c.loc[c["Nation"] != "UK", "Value"].sum()


def test_uk_row_differing_from_nation_sum_raises(full_tables):
    out = _published(full_tables)
    is_uk_total = ((out["Nation"] == "UK") & (out["Unit Measure"] == "individual")
                   & (out["Series"] == "") & (out["Sex"] == "") & (out["Age"] == "")
                   & (out["Urban/Rural"] == ""))
    out.loc[is_uk_total, "Value"] += 1
    with pytest.raises(ValueError, match="UK"):
        uk_table.check_uk_equals_nations(out)
