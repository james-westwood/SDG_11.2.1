"""TASK-05: England and Wales calculation (src/SDG_eng_wales.py), synthetic fixture.

API these tests require:

    SDG_eng_wales.calculate(ew_df, stops_df, config, las=None) -> pd.DataFrame
        Pure, no file IO.
        ew_df    GeoDataFrame, one row per OA, EPSG:27700 centroid geometry, TASK-04 columns:
                 OA11CD, LAD11CD, LAD11NM, pop_count, males_pop, fem_pop, age bins "0-4".."90+",
                 disab_ltd_lot, disab_ltd_little, disab_not_ltd, urb_rur_class ("urban"/"rural").
        stops_df plain DataFrame in raw NaPTAN layout (ATCOCode, NaptanCode, CommonName, Easting,
                 Northing, StopType, Status). ALL stops are used (no highly-serviced filter yet).
                 Capacity comes from StopType: BCT/BCS bus = low (500 m), RLY/MET rail/metro =
                 high (1000 m).
        config   dict from config.yaml (low_cap_buffer, high_cap_buffer, calculation_year).
        las      optional list of LAD11CD; only those LAs are calculated and returned.
        Returns the final long-format results table with the columns of data_output.reorder_final_df
        (Year, Sex, Age, Disability Status, Local Authority, Urban/Rural, Series,
        Observation Status, Unit Multiplier, Unit Measure, Value). Local Authority is LAD11NM.
        Total rows have blank Sex/Age/Disability/Urban-Rural; Series "" is the group total,
        "Served"/"Unserved" with Unit Measure "individual" are counts, with "percent" are percentages.
        Sex values "male"/"female"; Disability Status "Disabled" (lot+little) / "Non-disabled"
        (not limited); Urban/Rural "Urban"/"Rural".

    SDG_eng_wales.main(argv=None)
        Options: --las E06...,E08... (comma-separated LAD11CD), plus path overrides
        --ew-df, --stops (Stops.feather), --output so tests never touch real data/outputs.
        Defaults come from config.yaml.

Boundary behaviour asserted: a centroid exactly on a buffer edge (500.0 m due north of a bus
stop, 1000.0 m due east of a rail stop) IS served (inclusive, "inside or on the buffer").

Fixture geometry (EPSG:27700, metres). Stops: bus1 BCT (100000,200000); bus2 BCS (100000,200200);
rail RLY (110000,200000); bus3 BCT (120000,200000).
LA A = E06000001 "Alpha", LA B = E06000002 "Beta" (the LA a stop "belongs" to is irrelevant to the
method: served if the centroid is in ANY stop's buffer).
"""
import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import Point

import SDG_eng_wales as sdg

AGE_BINS = ["0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39", "40-44",
            "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80-84", "85-89",
            "90+"]

# (OA, LAD, x, y, male, female, {age: n}, lot, little, not_ltd, urb_rur, served?)
_OAS = [
    # LA A. A1: 400 m from bus1 and 447 m from bus2 (two stops, must count once).
    ("A1", "A", 100400, 200000, 60, 40, {"0-4": 10, "25-29": 50, "65-69": 40}, 5, 15, 80, "urban"),
    # A2: 700 m from bus1, 728 m from bus2, far from rail: not served.
    ("A2", "A", 100700, 200000, 90, 110, {"5-9": 20, "25-29": 100, "85-89": 80}, 30, 20, 150, "rural"),
    # A3: 900 m from rail: served (high capacity 1000 m).
    ("A3", "A", 110900, 200000, 140, 160, {"0-4": 30, "40-44": 200, "90+": 70}, 10, 40, 250, "urban"),
    # A4: exactly 1000.0 m from rail: boundary, served.
    ("A4", "A", 111000, 200000, 25, 25, {"25-29": 50}, 0, 10, 40, "rural"),
    # A5: 1100 m from rail: not served.
    ("A5", "A", 110000, 201100, 30, 40, {"0-4": 20, "65-69": 50}, 7, 3, 60, "urban"),
    # LA B. B1: 300 m from bus3: served.
    ("B1", "B", 120300, 200000, 200, 200, {"0-4": 50, "25-29": 300, "65-69": 50}, 20, 30, 350, "urban"),
    # B2: exactly 500.0 m due north of bus3: boundary, served.
    ("B2", "B", 120000, 200500, 30, 50, {"5-9": 30, "25-29": 50}, 8, 2, 70, "rural"),
    # B3: sits in LA B but 316 m from bus1 (a stop in LA A's area): served by the other LA's stop.
    ("B3", "B", 100300, 199900, 70, 50, {"0-4": 20, "40-44": 100}, 12, 8, 100, "rural"),
    # B4: far from everything: not served.
    ("B4", "B", 130000, 210000, 250, 250, {"25-29": 500}, 50, 50, 400, "urban"),
]
_LA = {"A": ("E06000001", "Alpha"), "B": ("E06000002", "Beta")}


@pytest.fixture(scope="module")
def config():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    # These tests exercise the buffer maths on ALL stops; highly-serviced filtering has its own
    # tests at the end of this file.
    cfg["use_highly_serviced"] = False
    return cfg


def _ew_df():
    rows = []
    for oa, la, x, y, m, f, ages, lot, little, notl, ur in _OAS:
        row = {"OA11CD": oa, "LAD11CD": _LA[la][0], "LAD11NM": _LA[la][1],
               "pop_count": m + f, "males_pop": m, "fem_pop": f,
               "disab_ltd_lot": lot, "disab_ltd_little": little, "disab_not_ltd": notl,
               "urb_rur_class": ur, "geometry": Point(x, y)}
        row.update({b: ages.get(b, 0) for b in AGE_BINS})
        assert sum(ages.values()) == m + f == lot + little + notl  # fixture self-consistency
        rows.append(row)
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:27700")


def _stops_df():
    return pd.DataFrame({
        "ATCOCode": ["bus1", "bus2", "rail", "bus3"],
        "NaptanCode": ["b1", "b2", "r1", "b3"],
        "CommonName": ["Bus One", "Bus Two", "Rail", "Bus Three"],
        "Easting": [100000, 100000, 110000, 120000],
        "Northing": [200000, 200200, 200000, 200000],
        "StopType": ["BCT", "BCS", "RLY", "BCT"],
        "Status": ["active"] * 4,
    })


@pytest.fixture
def results(config):
    return sdg.calculate(_ew_df(), _stops_df(), config)


_BLANK = {"Sex": None, "Age": None, "Disability Status": None, "Urban/Rural": None}


def _get(res, la, series, measure, **dims):
    """Value for one cell; unspecified disaggregation columns must be blank."""
    want = {**_BLANK, **dims}
    mask = (res["Local Authority"] == la) & (res["Series"].fillna("") == series) \
        & (res["Unit Measure"] == measure)
    for col, v in want.items():
        blank = res[col].isna() | (res[col].astype(str) == "")
        mask &= blank if v is None else (res[col] == v)
    sel = res[mask]
    assert len(sel) == 1, f"expected exactly one row for {la} {series!r} {measure} {dims}, got {len(sel)}"
    return float(sel["Value"].iloc[0])


def _check(res, la, total, served, **dims):
    assert _get(res, la, "", "individual", **dims) == total
    assert _get(res, la, "Served", "individual", **dims) == served
    assert _get(res, la, "Unserved", "individual", **dims) == total - served
    assert _get(res, la, "Served", "percent", **dims) == pytest.approx(served / total * 100, abs=0.006)
    assert _get(res, la, "Unserved", "percent", **dims) == pytest.approx(
        (total - served) / total * 100, abs=0.006)


# ---- per-LA totals --------------------------------------------------------------------------

def test_la_totals_served_proportion(results):
    # A: A1 100 + A3 300 + A4 50 served of 720; B: B1 400 + B2 80 + B3 120 of 1100
    _check(results, "Alpha", 720, 450)
    _check(results, "Beta", 1100, 600)


def test_year_column_is_calculation_year(results):
    assert set(results["Year"].astype(str)) == {"2011"}


def test_output_columns_and_order(results):
    assert list(results.columns) == [
        "Year", "Sex", "Age", "Disability Status", "Local Authority", "Urban/Rural", "Series",
        "Observation Status", "Unit Multiplier", "Unit Measure", "Value"]


def test_only_the_two_las_appear(results):
    assert set(results["Local Authority"]) == {"Alpha", "Beta"}


# ---- buffers by capacity --------------------------------------------------------------------

def test_bus_400m_served_700m_not_rail_900m_served(results):
    # Isolated through the urban/rural split of A: urban = A1(400 m bus), A3(900 m rail),
    # A5(1100 m rail, unserved); rural = A2(700 m bus, unserved), A4(1000 m rail edge).
    _check(results, "Alpha", 470, 400, **{"Urban/Rural": "Urban"})
    _check(results, "Alpha", 250, 50, **{"Urban/Rural": "Rural"})


def test_bus_buffer_not_widened_to_rail_buffer(config):
    # Only a bus stop: A3 (900 m from where the rail stop would be) is not near it; and an OA
    # 900 m from a bus stop must NOT be served (low capacity is 500 m, not 1000 m).
    ew = _ew_df()
    ew = ew[ew.OA11CD.isin(["A1", "A2", "A3"])].copy()
    ew.loc[ew.OA11CD == "A3", "geometry"] = Point(100900, 200000)  # 900 m from bus1
    stops = _stops_df()[lambda d: d.ATCOCode == "bus1"]
    res = sdg.calculate(ew, stops, config)
    _check(res, "Alpha", 600, 100)  # only A1 (100); A3 (300) and A2 (200) unserved


def test_rail_stop_does_not_serve_beyond_1000m(config):
    ew = _ew_df()
    ew = ew[ew.OA11CD.isin(["A3", "A5"])].copy()
    ew.loc[ew.OA11CD == "A5", "geometry"] = Point(110000, 201000.5)  # 1000.5 m from rail
    res = sdg.calculate(ew, _stops_df()[lambda d: d.ATCOCode == "rail"], config)
    _check(res, "Alpha", 370, 300)


def test_metro_stop_type_is_low_capacity(config):
    # User decision 2026-12-19: trams and metro (TMU, MET, PLT) are low capacity (500 m), as the UN
    # metadata lists trams with buses. Before that this test asserted high capacity (1000 m).
    ew = _ew_df()
    ew = ew[ew.OA11CD == "A3"].copy()  # 900 m from (110000,200000)
    stops = _stops_df()[lambda d: d.ATCOCode == "rail"].assign(StopType="MET")
    res = sdg.calculate(ew, stops, config)
    _check(res, "Alpha", 300, 0)
    # the same stop as a rail station (RLY, high capacity) still serves it
    stops = stops.assign(StopType="RLY")
    _check(sdg.calculate(ew, stops, config), "Alpha", 300, 300)


def test_boundary_exactly_on_buffer_edge_is_served(results):
    # B2 is exactly 500.0 m from bus3 (the only stop within 1 km of it): inclusive.
    _check(results, "Beta", 200, 200, **{"Urban/Rural": "Rural"})  # B2 80 + B3 120
    # A4 is exactly 1000.0 m from rail: included in Alpha rural served = 50 (see above).


def test_stop_in_other_la_serves_centroid(results):
    # B3 (LA B) is served only by bus1/bus2 near LA A's OAs; method is "inside any buffer".
    # Beta served males: B1 200 + B2 30 + B3 70 = 300 (B3 contributes only via that stop).
    _check(results, "Beta", 550, 300, Sex="male")


def test_oa_near_two_stops_counted_once(config):
    ew = _ew_df()
    ew = ew[ew.OA11CD == "A1"].copy()  # within 500 m of bus1 AND bus2
    res = sdg.calculate(ew, _stops_df()[lambda d: d.ATCOCode.isin(["bus1", "bus2"])], config)
    _check(res, "Alpha", 100, 100)
    assert _get(res, "Alpha", "Served", "percent") <= 100.0


# ---- breakdowns -----------------------------------------------------------------------------

def test_sex_breakdown(results):
    _check(results, "Alpha", 345, 225, Sex="male")
    _check(results, "Alpha", 375, 225, Sex="female")
    _check(results, "Beta", 550, 300, Sex="male")
    _check(results, "Beta", 550, 300, Sex="female")


def test_age_breakdown(results):
    alpha = {"0-4": (60, 40), "5-9": (20, 0), "25-29": (200, 100), "40-44": (200, 200),
             "65-69": (90, 40), "85-89": (80, 0), "90+": (70, 70)}
    beta = {"0-4": (70, 70), "5-9": (30, 30), "25-29": (850, 350), "40-44": (100, 100),
            "65-69": (50, 50)}
    for age, (tot, srv) in alpha.items():
        _check(results, "Alpha", tot, srv, Age=age)
    for age, (tot, srv) in beta.items():
        _check(results, "Beta", tot, srv, Age=age)


def test_age_bins_sum_to_la_total_and_served(results):
    for la, tot, srv in [("Alpha", 720, 450), ("Beta", 1100, 600)]:
        sub = results[(results["Local Authority"] == la) & results["Age"].notna()
                      & (results["Unit Measure"] == "individual")]
        sub = sub.assign(Value=sub["Value"].astype(float))
        assert sub[sub.Series.fillna("") == ""]["Value"].sum() == tot
        assert sub[sub.Series == "Served"]["Value"].sum() == srv


def test_disability_breakdown(results):
    _check(results, "Alpha", 140, 80, **{"Disability Status": "Disabled"})
    _check(results, "Alpha", 580, 370, **{"Disability Status": "Non-disabled"})
    _check(results, "Beta", 180, 80, **{"Disability Status": "Disabled"})
    _check(results, "Beta", 920, 520, **{"Disability Status": "Non-disabled"})


def test_urban_rural_breakdown_beta(results):
    _check(results, "Beta", 900, 400, **{"Urban/Rural": "Urban"})
    _check(results, "Beta", 200, 200, **{"Urban/Rural": "Rural"})


def test_each_breakdown_sums_to_la_total(results):
    for la, tot in [("Alpha", 720), ("Beta", 1100)]:
        la_rows = results[(results["Local Authority"] == la) & (results["Unit Measure"] == "individual")]
        la_rows = la_rows.assign(Value=la_rows["Value"].astype(float))
        for col in ["Sex", "Disability Status", "Urban/Rural"]:
            grp = la_rows[la_rows[col].notna() & (la_rows[col].astype(str) != "")]
            assert grp[grp.Series.fillna("") == ""]["Value"].sum() == tot, col


def test_served_plus_unserved_equals_total_and_percent_in_range(results):
    ind = results[results["Unit Measure"] == "individual"].copy()
    ind["Value"] = ind["Value"].astype(float)
    key = ["Local Authority", "Sex", "Age", "Disability Status", "Urban/Rural"]
    grp = ind.fillna({c: "" for c in key}).groupby(key)
    for _, g in grp:
        tot = g[g.Series.fillna("") == ""]["Value"].iloc[0]
        srv = g[g.Series == "Served"]["Value"].iloc[0]
        uns = g[g.Series == "Unserved"]["Value"].iloc[0]
        assert srv + uns == tot
        assert 0 <= srv <= tot
    pct = results[results["Unit Measure"] == "percent"]["Value"].astype(float)
    assert len(pct) > 0
    assert ((pct >= 0) & (pct <= 100)).all()


# ---- disability base differs from pop_count (FIX-02, M2 review findings 2, 3, 13) -----------
#
# QS303 disability counts are 2011 census usual residents; every other column is the mid-2011
# estimate. So disab_ltd_lot + disab_ltd_little + disab_not_ltd != pop_count on real data
# (Hartlepool: 92,028 vs 92,088). The fixture below reproduces that mismatch on purpose.
# Disability rows and their percentages must use the disability columns as their own base.

_MIS_LA = ("E06000003", "Gamma")


def _mismatched_base_ew_df():
    """Two OAs in LA Gamma. Age bins and sex sum to pop_count; disability does not.

    G1: 400 m from bus1 (served). pop_count 100 (50 + 50), disability 10 + 10 + 70 = 90.
    G2: 700 m from bus1 (unserved). pop_count 200 (100 + 100), disability 30 + 20 + 130 = 180.
    Real totals: pop_count 300, served 100. Disability bases: Disabled 70 (served 20),
    Non-disabled 200 (served 70). Disabled + Non-disabled = 270, not 300.
    """
    spec = [
        # oa, x, male, female, age bins, lot, little, not_ltd
        ("G1", 100400, 50, 50, {"25-29": 100}, 10, 10, 70),
        ("G2", 100700, 100, 100, {"25-29": 200}, 30, 20, 130),
    ]
    rows = []
    for oa, x, m, f, ages, lot, little, notl in spec:
        row = {"OA11CD": oa, "LAD11CD": _MIS_LA[0], "LAD11NM": _MIS_LA[1],
               "pop_count": m + f, "males_pop": m, "fem_pop": f,
               "disab_ltd_lot": lot, "disab_ltd_little": little, "disab_not_ltd": notl,
               "urb_rur_class": "urban", "geometry": Point(x, 200000)}
        row.update({b: ages.get(b, 0) for b in AGE_BINS})
        assert sum(ages.values()) == m + f  # age and sex are on the same base as pop_count
        rows.append(row)
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:27700")


@pytest.fixture
def mismatch_results(config):
    ew = _mismatched_base_ew_df()
    # Fixture guard: the disability base really differs from pop_count, so these tests cannot
    # pass by accident on a tautological fixture (the flaw in finding 3).
    disab_total = (ew["disab_ltd_lot"] + ew["disab_ltd_little"] + ew["disab_not_ltd"]).sum()
    assert disab_total == 270 and ew["pop_count"].sum() == 300
    return sdg.calculate(ew, _stops_df(), config)


def test_mismatched_base_disabled_row_is_sum_of_disability_columns(mismatch_results):
    # Disabled = lot + little: 20 + 50 = 70 in total (10+10 and 30+20), 20 served (G1 only).
    _check(mismatch_results, "Gamma", 70, 20, **{"Disability Status": "Disabled"})


def test_mismatched_base_non_disabled_row_is_not_ltd_column(mismatch_results):
    # Non-disabled = not_ltd: 70 + 130 = 200 in total, 70 served (G1 only).
    _check(mismatch_results, "Gamma", 200, 70, **{"Disability Status": "Non-disabled"})


def test_mismatched_base_disability_rows_match_column_sums_over_oas(config):
    # Derived straight from the fixture columns, not from hand-typed numbers.
    ew = _mismatched_base_ew_df()
    served_oas = ew["OA11CD"] == "G1"  # the only OA within 500 m of bus1 in this fixture
    res = sdg.calculate(ew, _stops_df(), config)
    disabled = ew["disab_ltd_lot"] + ew["disab_ltd_little"]
    non_disabled = ew["disab_not_ltd"]
    _check(res, "Gamma", int(disabled.sum()), int(disabled[served_oas].sum()),
           **{"Disability Status": "Disabled"})
    _check(res, "Gamma", int(non_disabled.sum()), int(non_disabled[served_oas].sum()),
           **{"Disability Status": "Non-disabled"})


def test_mismatched_base_disability_percentages_use_own_denominator(mismatch_results):
    # Own base: Disabled 20/70 = 28.57 %, Non-disabled 70/200 = 35.00 %.
    # Dividing by pop_count (300) would give 6.67 % and 23.33 % instead.
    assert _get(mismatch_results, "Gamma", "Served", "percent",
                **{"Disability Status": "Disabled"}) == pytest.approx(28.57, abs=0.006)
    assert _get(mismatch_results, "Gamma", "Unserved", "percent",
                **{"Disability Status": "Disabled"}) == pytest.approx(71.43, abs=0.006)
    assert _get(mismatch_results, "Gamma", "Served", "percent",
                **{"Disability Status": "Non-disabled"}) == pytest.approx(35.00, abs=0.006)
    assert _get(mismatch_results, "Gamma", "Unserved", "percent",
                **{"Disability Status": "Non-disabled"}) == pytest.approx(65.00, abs=0.006)


def test_mismatched_base_la_total_row_still_uses_pop_count(mismatch_results):
    # The LA total is the population: 300 people, 100 served, 200 unserved (33.33 % served).
    _check(mismatch_results, "Gamma", 300, 100)
    assert _get(mismatch_results, "Gamma", "Served", "percent") == pytest.approx(33.33, abs=0.006)


def test_mismatched_base_sex_and_age_still_sum_to_pop_count(mismatch_results):
    _check(mismatch_results, "Gamma", 150, 50, Sex="male")
    _check(mismatch_results, "Gamma", 150, 50, Sex="female")
    assert _get(mismatch_results, "Gamma", "", "individual", Age="25-29") == 300


# ---- --las ----------------------------------------------------------------------------------

def test_las_limits_calculation_to_listed_las(config):
    res = sdg.calculate(_ew_df(), _stops_df(), config, las=["E06000001"])
    assert set(res["Local Authority"]) == {"Alpha"}
    _check(res, "Alpha", 720, 450)


def test_las_second_la_only(config):
    res = sdg.calculate(_ew_df(), _stops_df(), config, las=["E06000002"])
    assert set(res["Local Authority"]) == {"Beta"}
    # Beta's B3 is still served by stops outside the LA's own OAs
    _check(res, "Beta", 1100, 600)


def test_main_las_option_writes_only_listed_las(tmp_path, config, monkeypatch):
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    ew_path = tmp_path / "ew_df.geojson"
    stops_path = tmp_path / "Stops.feather"
    out = tmp_path / "out.csv"
    _ew_df().to_file(ew_path, driver="GeoJSON")
    _stops_df().to_feather(stops_path)
    sdg.main(["--las", "E06000002", "--ew-df", str(ew_path), "--stops", str(stops_path),
              "--output", str(out)])
    res = pd.read_csv(out)
    assert set(res["Local Authority"]) == {"Beta"}
    total = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
                & res["Urban/Rural"].isna() & res["Series"].isna()
                & (res["Unit Measure"] == "individual")]
    assert float(total["Value"].iloc[0]) == 1100


# ---- stop filtering (Status, StopType, coordinates) -------------------------------------------

def _one_oa_one_stop(config, **stop_overrides):
    """A1 (100 people) is 400 m from the single stop; returns (served, total) for Alpha."""
    ew = _ew_df()
    ew = ew[ew.OA11CD == "A1"].copy()
    stop = {"ATCOCode": "s1", "NaptanCode": "s1", "CommonName": "S", "Easting": 100000.0,
            "Northing": 200000.0, "StopType": "BCT", "Status": "active"}
    stop.update(stop_overrides)
    res = sdg.calculate(ew, pd.DataFrame([stop]), config)
    return (_get(res, "Alpha", "Served", "individual"), _get(res, "Alpha", "", "individual"))


@pytest.mark.parametrize("status", ["active", "pending", "new"])
def test_stop_with_keepable_status_serves(config, status):
    assert _one_oa_one_stop(config, Status=status) == (100, 100)


@pytest.mark.parametrize("status", ["inactive", "del"])
def test_stop_with_dead_status_does_not_serve(config, status):
    assert _one_oa_one_stop(config, Status=status) == (0, 100)


@pytest.mark.parametrize("status", [None, np.nan])
def test_stop_with_missing_status_is_kept(config, status):
    # docstring of time_table_utils.filter_stops: "active, pending, new and None" are kept.
    assert _one_oa_one_stop(config, Status=status) == (100, 100)


@pytest.mark.parametrize("stop_type", ["XXX", "FER"])
def test_unmapped_stop_type_is_dropped_without_error(config, stop_type):
    assert _one_oa_one_stop(config, StopType=stop_type) == (0, 100)


def test_unmapped_stop_type_row_does_not_affect_mapped_stops(config):
    stops = pd.concat([_stops_df(), _stops_df().iloc[[0]].assign(ATCOCode="x", StopType="XXX",
                                                                 Easting=120000, Northing=210000)])
    res = sdg.calculate(_ew_df(), stops, config)
    _check(res, "Alpha", 720, 450)
    _check(res, "Beta", 1100, 600)


@pytest.mark.parametrize("col", ["Easting", "Northing"])
def test_stop_with_nan_coordinate_is_dropped_without_error(config, col):
    stops = pd.concat([_stops_df(), _stops_df().iloc[[0]].assign(ATCOCode="nan")],
                      ignore_index=True)
    stops[col] = stops[col].astype(float)
    stops.loc[stops.ATCOCode == "nan", col] = np.nan
    res = sdg.calculate(_ew_df(), stops, config)
    _check(res, "Alpha", 720, 450)
    _check(res, "Beta", 1100, 600)


def test_only_nan_coordinate_stop_serves_nobody(config):
    assert _one_oa_one_stop(config, Easting=np.nan) == (0, 100)


# ---- main(): automatic NaPTAN download when the default stops file is absent -------------------

@pytest.fixture
def no_network(monkeypatch):
    import requests

    def _boom(*a, **k):
        raise AssertionError("real network call attempted")
    monkeypatch.setattr(requests, "get", _boom)
    monkeypatch.setattr(requests.Session, "request", _boom)


@pytest.fixture
def fake_get_stops(monkeypatch):
    calls = []

    def fake(*args, **kwargs):
        calls.append((args, kwargs))
        return _stops_df()
    monkeypatch.setattr(sdg.di, "get_stops_file", fake)
    return calls


def _write_ew(tmp_path):
    p = tmp_path / "ew_df.geojson"
    _ew_df().to_file(p, driver="GeoJSON")
    return p


def _call_arg(call, pos, name):
    args, kwargs = call
    return kwargs[name] if name in kwargs else args[pos]


def _total_individual(res, la):
    row = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
              & res["Urban/Rural"].isna() & res["Series"].isna()
              & (res["Unit Measure"] == "individual") & (res["Local Authority"] == la)]
    return float(row["Value"].iloc[0])


def test_main_downloads_stops_when_default_file_missing(tmp_path, monkeypatch, config,
                                                         no_network, fake_get_stops):
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    # data_ingest.persistent_exists does os.chdir, so redirect the default path itself
    default = tmp_path / "data" / "stops" / "Stops.feather"  # does not exist
    monkeypatch.setattr(sdg, "DEFAULT_STOPS_PATH", str(default))
    ew = _write_ew(tmp_path)
    out = tmp_path / "out.csv"
    sdg.main(["--ew-df", str(ew), "--output", str(out)])

    assert len(fake_get_stops) == 1
    call = fake_get_stops[0]
    assert _call_arg(call, 0, "url") == config["naptan_api"]
    assert str(_call_arg(call, 1, "dir")).replace("\\", "/").rstrip("/")== str(default.parent).replace("\\", "/").rstrip("/")
    res = pd.read_csv(out)
    # returned stops were used: expectations of the fixture (Alpha 450/720 served, Beta 600/1100)
    served = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
                 & res["Urban/Rural"].isna() & (res["Series"] == "Served")
                 & (res["Unit Measure"] == "individual")].set_index("Local Authority")["Value"]
    assert served["Alpha"] == 450 and served["Beta"] == 600
    assert _total_individual(res, "Alpha") == 720 and _total_individual(res, "Beta") == 1100


def test_main_does_not_download_when_explicit_stops_exists(tmp_path, no_network, fake_get_stops,
                                                            monkeypatch):
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", False)
    ew = _write_ew(tmp_path)
    stops_path = tmp_path / "Stops.feather"
    _stops_df().to_feather(stops_path)
    out = tmp_path / "out.csv"
    sdg.main(["--ew-df", str(ew), "--stops", str(stops_path), "--output", str(out)])
    assert fake_get_stops == []
    assert out.exists()


# ---- TASK-08: highly serviced stops --------------------------------------------------------------
#
# API: calculate(ew_df, stops_df, config, las=None, bus_hss=None, train_hss=None)
#   config["use_highly_serviced"] True: only stops listed in the two highly-serviced outputs count.
#     bus_hss    DataFrame (output of ttu.bus_highly_serviced_stops): a stop is kept if its
#                ATCOCode is in bus_hss["ATCOCode"].
#     train_hss  DataFrame (output of ttu.train_highly_serviced_stops): a RLY stop is kept if its
#                TIPLOC (the letters of ATCOCode after "9100") is in train_hss["tiploc_code"].
#     Every other stop (unlisted buses, coaches, trams, metro) is not used.
#     If the flag is true and bus_hss or train_hss is None: ValueError (never silently all stops).
#   config["use_highly_serviced"] False: all stops used, bus_hss/train_hss ignored.
# Capacity and buffers are unchanged (bus 500 m, rail 1000 m).
# config.yaml must default use_highly_serviced to true.

def _hss(bus_codes, rail_tiplocs):
    bus = pd.DataFrame({"ATCOCode": bus_codes, "NaptanCode": [c.lower() for c in bus_codes],
                        "Easting": 0.0, "Northing": 0.0})
    train = pd.DataFrame({"tiploc_code": rail_tiplocs, "crs_code": ["XXX"] * len(rail_tiplocs),
                          "Easting": 0.0, "Northing": 0.0})
    return bus, train


def _hss_stops_df():
    df = _stops_df()
    df["ATCOCode"] = ["BUSONE", "BUSTWO", "9100RAILA", "BUSTHREE"]
    return df


def _run(config, flag, bus_codes, rail_tiplocs, ew=None, stops=None):
    bus, train = _hss(bus_codes, rail_tiplocs)
    cfg = {**config, "use_highly_serviced": flag}
    return sdg.calculate(_ew_df() if ew is None else ew,
                         _hss_stops_df() if stops is None else stops, cfg,
                         bus_hss=bus, train_hss=train)


def test_config_default_is_use_highly_serviced_true():
    with open("config.yaml", encoding="utf-8") as fh:
        assert yaml.safe_load(fh)["use_highly_serviced"] is True


def test_highly_serviced_true_drops_centroids_near_only_dropped_stops(config):
    # bus3 (Beta) and bus2 are not highly serviced; bus1 and the rail stop are.
    res = _run(config, True, ["BUSONE"], ["RAILA"])
    _check(res, "Alpha", 720, 450)   # A1 (bus1), A3, A4 (rail) unchanged
    _check(res, "Beta", 1100, 120)   # only B3 (316 m from bus1); B1, B2 lost with bus3


def test_highly_serviced_false_uses_all_stops_even_with_hss_given(config):
    res = _run(config, False, ["BUSONE"], ["RAILA"])
    _check(res, "Alpha", 720, 450)
    _check(res, "Beta", 1100, 600)


def test_centroid_near_only_a_dropped_stop_is_served_only_with_flag_off(config):
    # A1 moved to 400 m from bus2 (100000,200200) and 600 m from bus1: bus2 is the only stop in range
    ew = _ew_df()
    ew = ew[ew.OA11CD == "A1"].copy()
    ew["geometry"] = Point(100000, 200600)
    on = _run(config, True, ["BUSONE"], [], ew=ew)
    off = _run(config, False, ["BUSONE"], [], ew=ew)
    _check(on, "Alpha", 100, 0)
    _check(off, "Alpha", 100, 100)


def test_highly_serviced_rail_stop_not_listed_does_not_serve(config):
    res = _run(config, True, ["BUSONE", "BUSTHREE"], [])   # rail dropped
    _check(res, "Alpha", 720, 100)   # A1 only; A3/A4 were served by rail
    _check(res, "Beta", 1100, 600)


def test_highly_serviced_matches_bus_by_atcocode_not_by_naptancode(config):
    stops = _hss_stops_df()
    stops["NaptanCode"] = ["same"] * 4        # NaptanCode is not unique/reliable
    res = _run(config, True, ["BUSONE"], ["RAILA"], stops=stops)
    _check(res, "Beta", 1100, 120)


def test_highly_serviced_true_without_hss_inputs_raises(config):
    with pytest.raises(ValueError):
        sdg.calculate(_ew_df(), _hss_stops_df(), {**config, "use_highly_serviced": True})


# Tram/metro/light-rail (TMU, MET, PLT: high capacity in time_table_utils) have no timetable in
# either highly-serviced output, so they are NOT filtered by the flag. Coach stops (BCQ) are.

def _oa_400m_from(stop_type, config, flag):
    ew = _ew_df()
    ew = ew[ew.OA11CD == "A1"].copy()           # 100 people
    ew["geometry"] = Point(100400, 200000)
    stop = pd.DataFrame([{"ATCOCode": "OTHER1", "NaptanCode": "o1", "CommonName": "S",
                          "Easting": 100000.0, "Northing": 200000.0, "StopType": stop_type,
                          "Status": "active"}])
    bus, train = _hss(["SOMEOTHERBUS"], ["SOMEOTHER"])   # lists nothing near the stop
    cfg = {**config, "use_highly_serviced": flag}
    res = sdg.calculate(ew, stop, cfg, bus_hss=bus, train_hss=train)
    return _get(res, "Alpha", "Served", "individual")


@pytest.mark.parametrize("stop_type", ["TMU", "MET", "PLT"])
def test_tram_metro_stop_still_serves_when_highly_serviced_flag_is_on(config, stop_type):
    assert _oa_400m_from(stop_type, config, True) == 100


def test_coach_stop_bcq_does_not_serve_when_flag_on(config):
    assert _oa_400m_from("BCQ", config, True) == 0


def test_coach_stop_bcq_serves_when_flag_off(config):
    assert _oa_400m_from("BCQ", config, False) == 100


# ---- main(): flag true and HSS files missing must raise, never fall back to all stops ------------

def _main_with_hss_files(tmp_path, monkeypatch, write_bus, write_train):
    monkeypatch.setitem(sdg.CONFIG, "use_highly_serviced", True)
    bus_path = tmp_path / "hss" / "bus_highly_serviced_stops.feather"
    train_path = tmp_path / "hss" / "train_highly_serviced_stops.feather"
    bus_path.parent.mkdir()
    monkeypatch.setattr(sdg, "BUS_HSS_PATH", str(bus_path))
    monkeypatch.setattr(sdg, "TRAIN_HSS_PATH", str(train_path))
    bus, train = _hss(["BUSONE"], ["RAILA"])
    if write_bus:
        bus.to_feather(bus_path)
    if write_train:
        train.to_feather(train_path)
    stops_path = tmp_path / "Stops.feather"
    _hss_stops_df().to_feather(stops_path)
    out = tmp_path / "out.csv"
    sdg.main(["--ew-df", str(_write_ew(tmp_path)), "--stops", str(stops_path),
              "--output", str(out)])
    return out


@pytest.mark.parametrize("write_bus, write_train, missing", [
    (False, False, "bus_highly_serviced_stops"),
    (True, False, "train_highly_serviced_stops"),
    (False, True, "bus_highly_serviced_stops"),
])
def test_main_flag_true_with_missing_hss_files_raises_naming_the_file(
        tmp_path, monkeypatch, write_bus, write_train, missing):
    with pytest.raises((FileNotFoundError, ValueError), match=missing):
        _main_with_hss_files(tmp_path, monkeypatch, write_bus, write_train)
    assert not (tmp_path / "out.csv").exists()   # no all-stops results were written


def test_main_flag_true_with_both_hss_files_present_filters_stops(tmp_path, monkeypatch):
    out = _main_with_hss_files(tmp_path, monkeypatch, True, True)
    res = pd.read_csv(out)
    assert _total_individual(res, "Beta") == 1100
    served = res[res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
                 & res["Urban/Rural"].isna() & (res["Series"] == "Served")
                 & (res["Unit Measure"] == "individual")].set_index("Local Authority")["Value"]
    assert served["Alpha"] == 450 and served["Beta"] == 120   # bus3 not highly serviced
