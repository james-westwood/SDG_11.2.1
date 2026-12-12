"""TASK-11: Northern Ireland calculation (src/SDG_northern_ireland.py), synthetic fixtures.

API these tests ASSUME (src/SDG_northern_ireland.py, imported flat as ``import SDG_northern_ireland``).
Module import must not read data or run the pipeline (as SDG_eng_wales); it exposes CONFIG (the
loaded config.yaml), BUS_STOPS_PATH / TRAIN_STOPS_PATH (data/stops/NI/*.csv) and:

    read_sa_centroids(path) -> GeoDataFrame
        path = the NISRA SA2011 shapefile. One row per small area: column SA2011 and a Point
        geometry in EPSG:27700. The point is the shapefile's X_COORD / Y_COORD attribute pair
        (geographically weighted centroid, TM65 Irish Grid EPSG:29900) transformed to 27700. The
        polygon geometry is NOT used.

    build_ni_df(usual_pop, age_df, disability_df, sa_to_lgd, centroids, sape) -> GeoDataFrame
        Pure. Inputs are the outputs of the data_ingest readers:
          usual_pop     read_ni_usual_pop: "SA Code", "All usual residents", "Males", "Females"
          age_df        read_ni_age_df: index "SA Code", integer count columns "0".."100"
          disability_df read_disability_ni: OA11CD (an SA code), disab_ltd_lot, disab_ltd_little,
                        disab_not_ltd
          sa_to_lgd     read_ni_sa_to_lgd: SA2011, LGD2014, LGD2014NAME
          centroids     read_sa_centroids output
          sape          read_ni_population_estimates(path, 2011): columns "Area_Code" and "2011"
                        (NISRA SAPE mid-2011 small-area estimate; the existing reader)
        Returns one row per row of usual_pop, joined BY CODE (never by position), with columns
        OA11CD (the SA code), LGD2014, LGD2014NAME, pop_count, males_pop, fem_pop, the 19 age
        bins "0-4".."90+" (census ages 90..100 -> "90+"), disab_ltd_lot, disab_ltd_little,
        disab_not_ltd and geometry (EPSG:27700).
        POPULATION BASE (user decision 2026-12-12): pop_count = the SAPE mid-2011 estimate of the
        SA, NOT the census count. Census KS101/QS103/QS303 supply only breakdown SHARES: for each
        SA, factor = SAPE / census "All usual residents", and males_pop, fem_pop, every age bin,
        disab_ltd_lot and disab_ltd_little are the census counts MULTIPLIED by that factor
        (floats allowed). disab_not_ltd is DERIVED as pop_count - scaled lot - scaled little (the
        table's own not-limited column is ignored). So each breakdown sums to pop_count (float
        tolerance). A SA with census 0 and SAPE 0 gives 0 in every count, never NaN or an
        exception. A census SA with no centroid, no LGD, or no SAPE row raises ValueError naming
        the code (no silent loss of population). (Census 0 but SAPE > 0 is unspecified: the
        factor is undefined; see the report. Not tested.)

    load_ni_df(config) -> GeoDataFrame
        Reads through data_ingest.input_spec keys ni_usual_pop, ni_age, ni_disability,
        ni_sa_to_lgd, ni_population_estimates (existing key, SAPE20-SA-Totals.xlsx sheet Flat;
        read with data_ingest.read_ni_population_estimates(path, 2011, **opts), Year 2011 fixed,
        NOT config calculation_year) plus ni_sa_shapefile (the SA2011 .shp; key added to
        config.yaml inputs by TASK-11) and the data_ingest readers, then build_ni_df. No NI
        urban/rural input is read.

    load_stops(bus_path, train_path) -> DataFrame
        Real Translink headers, no index column. Bus CSV: Latitude / Longitude (WGS84; its
        Easting / Northing columns are Irish Grid and are ignored). Train CSV: quoted "Station",
        "ID", "Type", "Type~Def", "Easting", "Northing" (Irish Grid TM65, no lat/lon), only
        Type == "R" kept. Returns Easting, Northing (EPSG:27700 metres) and capacity_type: "low"
        for bus (500 m), "high" for rail (1000 m). Rows without coordinates are dropped.

    calculate(ni_df, stops_df, config, las=None, bus_hss=None, train_hss=None) -> DataFrame
        Pure, no file IO. Same pattern as SDG_eng_wales.calculate.
        stops_df has Easting, Northing, capacity_type (as load_stops returns). las = optional list
        of LGD2014 codes.
        config["use_highly_serviced"] false: ALL stops of stops_df are used; bus_hss/train_hss
          are ignored (may be None).
        config["use_highly_serviced"] true (user decision 2026-12-12: NI gets the hourly test):
          stops_df is NOT used. The stops are exactly the rows of the NI highly serviced feathers
          (TASK-22 output, columns ATCOCode, Easting, Northing in EPSG:27700), given as DataFrames:
          bus_hss -> low capacity (500 m), train_hss -> high capacity (1000 m). A stop that is in
          stops_df but not in the feathers serves nobody. bus_hss or train_hss None raises
          ValueError (as E&W).
        Returns the long-format table in data_output.reorder_final_df column order
        (Local Authority = LGD2014NAME). Sex "male"/"female", Disability Status
        "Disabled"/"Non-disabled", Age bins; there are no Urban/Rural rows (column blank).
        Percent rows of a zero population are left out (as E&W), nothing divides by zero.

    main(argv=None)
        Options --las N09000001,N09000003 and --output. Calls load_ni_df(CONFIG) and
        load_stops(BUS_STOPS_PATH, TRAIN_STOPS_PATH) (tests patch both) then calculate.
        When CONFIG["use_highly_serviced"] is true it reads the two feathers from the paths in
        CONFIG["inputs"]["ni_bus_highly_serviced"] / ["ni_train_highly_serviced"] (keys added to
        config.yaml by TASK-11; default data/ni_timetable/ni_{bus,train}_highly_serviced_stops
        .feather; resolved through data_ingest.input_spec) and passes them to calculate. A
        missing feather raises FileNotFoundError whose message contains the path, BEFORE any
        output is written. When false the feathers are not read (they may not exist).
"""
import copy

import geopandas as gpd
import numpy as np
import pandas as pd
import pytest
import yaml
from shapely.geometry import Point, Polygon

import SDG_northern_ireland as sdg

AGE_BINS = ["0-4", "5-9", "10-14", "15-19", "20-24", "25-29", "30-34", "35-39", "40-44",
            "45-49", "50-54", "55-59", "60-64", "65-69", "70-74", "75-79", "80-84", "85-89",
            "90+"]
BELFAST = ("N09000003", "Belfast")
ANTRIM = ("N09000001", "Antrim and Newtownabbey")

# (SA, LGD, x, y, male, female, {age bin: n}, lot, little)
# Geometry in EPSG:27700 metres. Stops (see _stops_df): bus1 (100000,200000) low,
# rail (110000,200000) high, bus2 (120000,200000) low.
_SAS = [
    # Belfast. S1: 400 m from bus1: served.
    ("95AA01S1", BELFAST, 100400, 200000, 60, 40, {"0-4": 10, "25-29": 50, "65-69": 40}, 5, 15),
    # S2: 700 m from bus1, far from rail: not served.
    ("95AA01S2", BELFAST, 100700, 200000, 90, 110, {"5-9": 20, "25-29": 100, "85-89": 80}, 30, 20),
    # S3: 900 m from rail: served (high capacity 1000 m).
    ("95AA01S3", BELFAST, 110900, 200000, 140, 160, {"0-4": 30, "40-44": 200, "90+": 70}, 10, 40),
    # S4: exactly 1000.0 m from rail: on the edge, served.
    ("95AA01S4", BELFAST, 111000, 200000, 25, 25, {"25-29": 50}, 0, 10),
    # S5: 1100 m from rail: not served.
    ("95AA01S5", BELFAST, 110000, 201100, 30, 40, {"0-4": 20, "65-69": 50}, 7, 3),
    # S6: nobody lives here (zero population) next to a stop.
    ("95AA01S6", BELFAST, 100100, 200000, 0, 0, {}, 0, 0),
    # Antrim. T1: 300 m from bus2: served.
    ("95BB01S1", ANTRIM, 120300, 200000, 200, 200, {"0-4": 50, "25-29": 300, "65-69": 50}, 20, 30),
    # T2: exactly 500.0 m due north of bus2: on the edge, served.
    ("95BB01S2", ANTRIM, 120000, 200500, 30, 50, {"5-9": 30, "25-29": 50}, 8, 2),
    # T3: far from everything: not served.
    ("95BB01S3", ANTRIM, 130000, 210000, 250, 250, {"25-29": 500}, 50, 50),
    # T4: in Antrim but 316 m from bus1, a stop in Belfast's area: served by another LGD's stop.
    ("95BB01S4", ANTRIM, 100300, 199900, 70, 50, {"0-4": 20, "40-44": 100}, 12, 8),
]


@pytest.fixture(scope="module")
def config():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    # buffer maths on ALL stops; the highly serviced switch has its own tests below
    cfg["use_highly_serviced"] = False
    return cfg


def _ni_df():
    rows = []
    for sa, (lgd, name), x, y, m, f, ages, lot, little in _SAS:
        row = {"OA11CD": sa, "LGD2014": lgd, "LGD2014NAME": name, "pop_count": m + f,
               "males_pop": m, "fem_pop": f, "disab_ltd_lot": lot, "disab_ltd_little": little,
               "disab_not_ltd": m + f - lot - little, "geometry": Point(x, y)}
        row.update({b: ages.get(b, 0) for b in AGE_BINS})
        assert sum(ages.values()) == m + f  # fixture self-consistency
        rows.append(row)
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:27700")


def _stops_df():
    return pd.DataFrame({"Easting": [100000.0, 110000.0, 120000.0],
                         "Northing": [200000.0, 200000.0, 200000.0],
                         "capacity_type": ["low", "high", "low"]})


@pytest.fixture
def results(config):
    return sdg.calculate(_ni_df(), _stops_df(), config)


_BLANK = {"Sex": None, "Age": None, "Disability Status": None}


def _get(res, la, series, measure, **dims):
    """Value of one cell; unspecified disaggregation columns must be blank."""
    want = {**_BLANK, **dims}
    mask = (res["Local Authority"] == la) & (res["Series"].fillna("") == series) \
        & (res["Unit Measure"] == measure)
    for col, v in want.items():
        blank = res[col].isna() | (res[col].astype(str) == "")
        mask &= blank if v is None else (res[col] == v)
    sel = res[mask]
    assert len(sel) == 1, f"expected one row for {la} {series!r} {measure} {dims}, got {len(sel)}"
    return float(sel["Value"].iloc[0])


def _check(res, la, total, served, **dims):
    assert _get(res, la, "", "individual", **dims) == total
    assert _get(res, la, "Served", "individual", **dims) == served
    assert _get(res, la, "Unserved", "individual", **dims) == total - served
    assert _get(res, la, "Served", "percent", **dims) == pytest.approx(served / total * 100, abs=0.006)
    assert _get(res, la, "Unserved", "percent", **dims) == pytest.approx(
        (total - served) / total * 100, abs=0.006)


# ---- served / not served, LGD (2014) aggregation --------------------------------------------

def test_lgd_totals_aggregate_their_small_areas(results):
    # Belfast: S1 100 + S3 300 + S4 50 served of 720 (S6 has nobody); Antrim: 400 + 80 + 120 of 1100
    _check(results, "Belfast", 720, 450)
    _check(results, "Antrim and Newtownabbey", 1100, 600)


def test_only_the_two_lgds_appear_by_name(results):
    assert set(results["Local Authority"]) == {"Belfast", "Antrim and Newtownabbey"}


def test_bus_400m_served_700m_not(config):
    ni = _ni_df()
    ni = ni[ni.OA11CD.isin(["95AA01S1", "95AA01S2"])]
    res = sdg.calculate(ni, _stops_df()[lambda d: d.capacity_type == "low"].iloc[:1], config)
    _check(res, "Belfast", 300, 100)


def test_bus_buffer_is_500_not_widened_to_rail_1000(config):
    ni = _ni_df()
    ni = ni[ni.OA11CD == "95AA01S3"].copy()
    ni["geometry"] = [Point(100900, 200000)]  # 900 m from the bus stop
    res = sdg.calculate(ni, _stops_df().iloc[:1], config)
    _check(res, "Belfast", 300, 0)


def test_rail_900m_served_and_not_beyond_1000m(config):
    ni = _ni_df()
    ni = ni[ni.OA11CD.isin(["95AA01S3", "95AA01S5"])].copy()
    ni.loc[ni.OA11CD == "95AA01S5", "geometry"] = Point(110000, 201000.5)  # 1000.5 m
    res = sdg.calculate(ni, _stops_df().iloc[1:2], config)
    _check(res, "Belfast", 370, 300)


def test_centroid_exactly_on_buffer_edge_is_served(results, config):
    # S4 is exactly 1000.0 m from rail and T2 exactly 500.0 m from bus2 (inclusive)
    ni = _ni_df()
    res = sdg.calculate(ni[ni.OA11CD == "95AA01S4"], _stops_df().iloc[1:2], config)
    _check(res, "Belfast", 50, 50)
    res = sdg.calculate(ni[ni.OA11CD == "95BB01S2"], _stops_df().iloc[2:3], config)
    _check(res, "Antrim and Newtownabbey", 80, 80)


def test_stop_in_other_lgd_serves_centroid(results):
    # T4 (Antrim) is served only by bus1 in Belfast's area: Antrim males 200 + 30 + 70 = 300
    _check(results, "Antrim and Newtownabbey", 550, 300, Sex="male")


def test_sa_near_two_stops_counted_once(config):
    ni = _ni_df()
    ni = ni[ni.OA11CD == "95AA01S1"]
    stops = pd.DataFrame({"Easting": [100000.0, 100000.0], "Northing": [200000.0, 200200.0],
                          "capacity_type": ["low", "low"]})  # 400 m and 447 m away
    res = sdg.calculate(ni, stops, config)
    _check(res, "Belfast", 100, 100)


def test_no_stops_means_nobody_served(config):
    stops = pd.DataFrame({"Easting": [], "Northing": [], "capacity_type": []})
    res = sdg.calculate(_ni_df(), stops, config)
    assert _get(res, "Belfast", "Served", "individual") == 0
    assert _get(res, "Belfast", "Unserved", "individual") == 720


# ---- breakdowns ------------------------------------------------------------------------------

def test_sex_breakdown(results):
    _check(results, "Belfast", 345, 225, Sex="male")
    _check(results, "Belfast", 375, 225, Sex="female")
    _check(results, "Antrim and Newtownabbey", 550, 300, Sex="male")
    _check(results, "Antrim and Newtownabbey", 550, 300, Sex="female")


def test_age_breakdown(results):
    belfast = {"0-4": (60, 40), "5-9": (20, 0), "25-29": (200, 100), "40-44": (200, 200),
               "65-69": (90, 40), "85-89": (80, 0), "90+": (70, 70)}
    antrim = {"0-4": (70, 70), "5-9": (30, 30), "25-29": (850, 350), "40-44": (100, 100),
              "65-69": (50, 50)}
    for age, (tot, srv) in belfast.items():
        _check(results, "Belfast", tot, srv, Age=age)
    for age, (tot, srv) in antrim.items():
        _check(results, "Antrim and Newtownabbey", tot, srv, Age=age)


def test_empty_age_bin_has_counts_but_no_percent_row(results):
    # 10-14 has nobody anywhere: counts are 0, percentage of nothing is left out
    assert _get(results, "Belfast", "", "individual", Age="10-14") == 0
    sel = results[(results["Local Authority"] == "Belfast") & (results["Age"] == "10-14")
                  & (results["Unit Measure"] == "percent")]
    assert sel.empty


def test_disability_breakdown(results):
    _check(results, "Belfast", 140, 80, **{"Disability Status": "Disabled"})
    _check(results, "Belfast", 580, 370, **{"Disability Status": "Non-disabled"})
    _check(results, "Antrim and Newtownabbey", 180, 80, **{"Disability Status": "Disabled"})
    _check(results, "Antrim and Newtownabbey", 920, 520, **{"Disability Status": "Non-disabled"})


def test_each_breakdown_sums_to_lgd_total_and_served(results):
    for la, tot, srv in [("Belfast", 720, 450), ("Antrim and Newtownabbey", 1100, 600)]:
        ind = results[(results["Local Authority"] == la) & (results["Unit Measure"] == "individual")]
        ind = ind.assign(Value=ind["Value"].astype(float))
        for col in ["Sex", "Age", "Disability Status"]:
            grp = ind[ind[col].notna() & (ind[col].astype(str) != "")]
            assert grp[grp.Series.fillna("") == ""]["Value"].sum() == tot, col
            assert grp[grp.Series == "Served"]["Value"].sum() == srv, col


def test_served_plus_unserved_equals_total_and_percent_in_range(results):
    ind = results[results["Unit Measure"] == "individual"].copy()
    ind["Value"] = ind["Value"].astype(float)
    key = ["Local Authority", "Sex", "Age", "Disability Status"]
    for _, g in ind.fillna({c: "" for c in key}).groupby(key):
        tot = g[g.Series.fillna("") == ""]["Value"].iloc[0]
        srv = g[g.Series == "Served"]["Value"].iloc[0]
        uns = g[g.Series == "Unserved"]["Value"].iloc[0]
        assert srv + uns == tot
        assert 0 <= srv <= tot
    pct = results[results["Unit Measure"] == "percent"]["Value"].astype(float)
    assert len(pct) > 0 and ((pct >= 0) & (pct <= 100)).all()


def test_no_urban_rural_rows(results):
    if "Urban/Rural" in results.columns:
        col = results["Urban/Rural"]
        assert (col.isna() | (col.astype(str) == "")).all()


# ---- zero population -------------------------------------------------------------------------

def test_zero_population_sa_does_not_change_totals(config):
    ni = _ni_df()
    with_zero = sdg.calculate(ni, _stops_df(), config)
    without = sdg.calculate(ni[ni.OA11CD != "95AA01S6"], _stops_df(), config)
    pd.testing.assert_frame_equal(with_zero.reset_index(drop=True), without.reset_index(drop=True))


def test_lgd_with_only_a_zero_population_sa_does_not_crash(config):
    ni = _ni_df()
    ni = ni[ni.OA11CD.isin(["95AA01S6", "95BB01S1"])]
    res = sdg.calculate(ni, _stops_df(), config)
    assert _get(res, "Belfast", "", "individual") == 0
    assert _get(res, "Belfast", "Served", "individual") == 0
    pct = res[(res["Local Authority"] == "Belfast") & (res["Unit Measure"] == "percent")]
    assert pct.empty  # undefined, so no row (and no inf/NaN)
    _check(res, "Antrim and Newtownabbey", 400, 400)


# ---- SDG output format -----------------------------------------------------------------------

def test_output_columns_order_year_and_units(results):
    assert list(results.columns) == [
        "Year", "Sex", "Age", "Disability Status", "Local Authority", "Urban/Rural", "Series",
        "Observation Status", "Unit Multiplier", "Unit Measure", "Value"]
    assert set(results["Year"].astype(str)) == {"2011"}
    assert set(results["Unit Measure"]) == {"individual", "percent"}
    assert set(results["Series"].fillna("")) == {"", "Served", "Unserved"}


def test_output_values_are_numeric_and_finite(results):
    vals = pd.to_numeric(results["Value"], errors="raise")
    assert np.isfinite(vals).all()


def test_ni_results_combine_into_uk_table(results):
    import uk_table
    uk = uk_table.combine_nations({"Northern Ireland": results})
    ni = uk[(uk["Local Authority"] == "Belfast")]
    assert not ni.empty


# ---- las filter ------------------------------------------------------------------------------

def test_las_limits_to_listed_lgd_codes(config):
    res = sdg.calculate(_ni_df(), _stops_df(), config, las=["N09000001"])
    assert set(res["Local Authority"]) == {"Antrim and Newtownabbey"}
    _check(res, "Antrim and Newtownabbey", 1100, 600)


def test_unknown_lgd_code_raises(config):
    with pytest.raises(ValueError, match="N09999999"):
        sdg.calculate(_ni_df(), _stops_df(), config, las=["N09999999"])


# ---- NI hourly highly serviced test (user decision 2026-12-12) --------------------------------

def _hss(*coords):
    """A highly serviced feather as TASK-22 writes it: ATCOCode, Easting, Northing (EPSG:27700)."""
    return pd.DataFrame({"ATCOCode": [f"HSS{i}" for i in range(len(coords))],
                         "Easting": [float(c[0]) for c in coords],
                         "Northing": [float(c[1]) for c in coords]},
                        columns=["ATCOCode", "Easting", "Northing"])


@pytest.fixture
def hss_config(config):
    cfg = copy.deepcopy(config)
    cfg["use_highly_serviced"] = True
    return cfg


BUS1, RAIL, BUS2 = (100000, 200000), (110000, 200000), (120000, 200000)


def test_hss_stop_absent_from_feather_does_not_serve_an_area(hss_config):
    # stops_df still lists bus1, rail and bus2, but only bus2 is highly serviced
    res = sdg.calculate(_ni_df(), _stops_df(), hss_config, bus_hss=_hss(BUS2), train_hss=_hss())
    _check(res, "Belfast", 720, 0)  # S1 (400 m from bus1) and S3 (900 m from rail) lose service
    _check(res, "Antrim and Newtownabbey", 1100, 480)  # T1 400 + T2 80 near bus2; T4 loses bus1


def test_hss_stop_present_in_feather_serves_an_area(hss_config):
    res = sdg.calculate(_ni_df(), _stops_df(), hss_config, bus_hss=_hss(BUS1), train_hss=_hss())
    _check(res, "Belfast", 720, 100)  # only S1 (400 m); S2 is 700 m away
    _check(res, "Antrim and Newtownabbey", 1100, 120)  # T4, 316 m from bus1


def test_hss_uses_the_feather_not_stops_df_for_the_stop_position(hss_config):
    stops = pd.DataFrame({"Easting": [999999.0], "Northing": [999999.0], "capacity_type": ["low"]})
    res = sdg.calculate(_ni_df(), stops, hss_config, bus_hss=_hss(BUS1), train_hss=_hss())
    _check(res, "Belfast", 720, 100)


def test_hss_bus_feather_is_500m_train_feather_is_1000m(hss_config):
    ni = _ni_df()
    ni = ni[ni.OA11CD == "95AA01S3"]  # 900 m from (110000, 200000)
    as_bus = sdg.calculate(ni, _stops_df(), hss_config, bus_hss=_hss(RAIL), train_hss=_hss())
    _check(as_bus, "Belfast", 300, 0)
    as_train = sdg.calculate(ni, _stops_df(), hss_config, bus_hss=_hss(), train_hss=_hss(RAIL))
    _check(as_train, "Belfast", 300, 300)
    just_over = ni.copy()
    just_over["geometry"] = [Point(111000.5, 200000)]
    over = sdg.calculate(just_over, _stops_df(), hss_config, bus_hss=_hss(), train_hss=_hss(RAIL))
    _check(over, "Belfast", 300, 0)


def test_hss_empty_feathers_serve_nobody(hss_config):
    res = sdg.calculate(_ni_df(), _stops_df(), hss_config, bus_hss=_hss(), train_hss=_hss())
    _check(res, "Belfast", 720, 0)
    _check(res, "Antrim and Newtownabbey", 1100, 0)


def test_hss_feather_with_every_stop_matches_all_stops_result(hss_config, results):
    res = sdg.calculate(_ni_df(), _stops_df(), hss_config,
                        bus_hss=_hss(BUS1, BUS2), train_hss=_hss(RAIL))
    pd.testing.assert_frame_equal(res.reset_index(drop=True), results.reset_index(drop=True))


@pytest.mark.parametrize("missing", ["bus_hss", "train_hss", "both"])
def test_hss_true_without_feather_frames_raises_value_error(hss_config, missing):
    kwargs = {"bus_hss": _hss(BUS1), "train_hss": _hss(RAIL)}
    for k in (["bus_hss", "train_hss"] if missing == "both" else [missing]):
        kwargs[k] = None
    with pytest.raises(ValueError):
        sdg.calculate(_ni_df(), _stops_df(), hss_config, **kwargs)


def test_hss_switch_off_ignores_the_feathers(config, results):
    assert config["use_highly_serviced"] is False
    res = sdg.calculate(_ni_df(), _stops_df(), config, bus_hss=_hss(BUS2), train_hss=_hss())
    pd.testing.assert_frame_equal(res.reset_index(drop=True), results.reset_index(drop=True))
    assert sdg.calculate(_ni_df(), _stops_df(), config).equals(res)


def test_config_declares_the_ni_feather_inputs():
    import data_ingest as di
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    for key, name in (("ni_bus_highly_serviced", "ni_bus_highly_serviced_stops.feather"),
                      ("ni_train_highly_serviced", "ni_train_highly_serviced_stops.feather")):
        path, opts = di.input_spec(cfg, key)
        assert path.replace("\\", "/").endswith("data/ni_timetable/" + name)


# ---- centroids: SA2011 shapefile X_COORD/Y_COORD, TM65 -> EPSG:27700 -------------------------
#
# Expected values come from an INDEPENDENT hand implementation, not pyproj: the OS "Guide to
# coordinate systems in Great Britain" Annexe C Transverse Mercator formulae (inverse on Airy 1830
# Modified, scale 1.000035, origin 53.5N 8W, 200000/250000 for the Irish Grid; forward on Airy 1830
# for BNG), with a Helmert TM65 -> WGS84 (EPSG:1641: 482.5, -130.6, 564.6 m; -1.042, -0.214,
# -0.631 arcsec; -8.15 ppm) and WGS84 -> OSGB36 (OS: -446.448, 125.157, -542.06 m; -0.1502,
# -0.247, -0.8421 arcsec; +20.4894 ppm). Check: the first pair is Belfast City Hall, whose
# intermediate WGS84 position came out as 54.59700 N, 5.93010 W, matching the published
# 54 deg 35' 49" N 5 deg 55' 48" W and Irish Grid J 338 740 (TM65 about 333800, 374000).
# The grid-less datum shift is good to a metre or two, so the tolerance is 2 m (the two routes
# agreed to 0.4 m when this was written). Pairs: (TM65 E, N) -> (BNG E, N).
_CITY_HALL_TM65 = (333829.3, 374054.1)
_CITY_HALL_BNG = (146239.6, 529526.8)
_SECOND_TM65 = (300000.0, 350000.0)
_SECOND_BNG = (110472.2, 508435.1)


def _write_sa_shapefile(path, rows):
    """rows: (SA2011, x_coord, y_coord). Polygons are deliberately far from the coordinates."""
    gdf = gpd.GeoDataFrame(
        {"SA2011": [r[0] for r in rows], "SOA2011": ["95AA01"] * len(rows),
         "X_COORD": [r[1] for r in rows], "Y_COORD": [r[2] for r in rows]},
        geometry=[Polygon([(0, 0), (0, 10), (10, 10), (10, 0)])] * len(rows), crs="EPSG:29900")
    gdf.to_file(path)


def test_read_sa_centroids_uses_xy_attributes_transformed_to_27700(tmp_path):
    shp = tmp_path / "SA2011.shp"
    _write_sa_shapefile(shp, [("95AA01S1", *_CITY_HALL_TM65), ("95AA01S2", *_SECOND_TM65)])
    cents = sdg.read_sa_centroids(str(shp))
    assert cents.crs.to_epsg() == 27700
    assert list(cents.columns).count("SA2011") == 1
    p = cents.set_index("SA2011").geometry["95AA01S1"]
    assert p.x == pytest.approx(_CITY_HALL_BNG[0], abs=2)
    assert p.y == pytest.approx(_CITY_HALL_BNG[1], abs=2)
    q = cents.set_index("SA2011").geometry["95AA01S2"]
    assert q.x == pytest.approx(_SECOND_BNG[0], abs=2)
    assert q.y == pytest.approx(_SECOND_BNG[1], abs=2)
    assert len(cents) == 2


def test_read_sa_centroids_one_row_per_sa_in_any_order(tmp_path):
    shp = tmp_path / "SA2011.shp"
    rows = [("95AA01S3", 310000.0, 360000.0), ("95AA01S1", *_CITY_HALL_TM65),
            ("95AA01S2", 300000.0, 350000.0)]
    _write_sa_shapefile(shp, rows)
    cents = sdg.read_sa_centroids(str(shp))
    assert sorted(cents["SA2011"]) == ["95AA01S1", "95AA01S2", "95AA01S3"]
    # the point of S3 is east and north of S2, as its TM65 coordinates are
    pts = cents.set_index("SA2011").geometry
    assert pts["95AA01S3"].x > pts["95AA01S2"].x and pts["95AA01S3"].y > pts["95AA01S2"].y


# ---- build_ni_df: joins by code, shuffled order, disability ----------------------------------

_BUILD = [  # SA, LGD, name, pop, males, females, {age col: n}, lot, little, stale not-limited
    ("95AA01S1", "N09000003", "Belfast", 100, 55, 45, {"3": 10, "4": 5, "27": 50, "92": 20, "100": 15}, 10, 20, 9999),
    ("95AA01S2", "N09000003", "Belfast", 40, 20, 20, {"89": 25, "90": 15}, 4, 6, 9999),
    ("95AA01S3", "N09000001", "Antrim and Newtownabbey", 0, 0, 0, {}, 0, 0, 9999),
    ("95AA01S4", "N09000001", "Antrim and Newtownabbey", 60, 30, 30, {"0": 60}, 6, 9, 9999),
]


def _sape(factors=None):
    """SAPE frame as read_ni_population_estimates returns it. Default: equal to the census
    counts (factor 1); factors maps SA -> SAPE/census. Extra SAs not in the census are included
    (the real file covers all of NI) and a shuffled order is applied by the caller."""
    factors = factors or {}
    pops = {r[0]: r[3] * factors.get(r[0], 1) for r in _BUILD}
    pops["95ZZ99S9"] = 12345  # an SA that is not in the census table: must be ignored
    return pd.DataFrame({"Area_Code": list(pops), "2011": list(pops.values())})


def _build_inputs(shuffle_seed, factors=None):
    rng = np.random.default_rng(shuffle_seed)

    def shuffled(df):
        return df.iloc[rng.permutation(len(df))].reset_index(drop=True)

    usual = pd.DataFrame({"SA Code": [r[0] for r in _BUILD],
                          "All usual residents": [r[3] for r in _BUILD],
                          "Males": [r[4] for r in _BUILD], "Females": [r[5] for r in _BUILD]})
    ages = pd.DataFrame({str(a): [r[6].get(str(a), 0) for r in _BUILD] for a in range(101)},
                        index=pd.Index([r[0] for r in _BUILD], name="SA Code"))
    disab = pd.DataFrame({"OA11CD": [r[0] for r in _BUILD],
                          "disab_ltd_lot": [r[7] for r in _BUILD],
                          "disab_ltd_little": [r[8] for r in _BUILD],
                          "disab_not_ltd": [r[9] for r in _BUILD]})
    lgd = pd.DataFrame({"SA2011": [r[0] for r in _BUILD], "LGD2014": [r[1] for r in _BUILD],
                        "LGD2014NAME": [r[2] for r in _BUILD]})
    cents = gpd.GeoDataFrame({"SA2011": [r[0] for r in _BUILD]},
                             geometry=[Point(100000 + 1000 * i, 200000 + 10 * i) for i in range(4)],
                             crs="EPSG:27700")
    # every input in a different order, so a positional join gets the wrong rows
    return (shuffled(usual), ages.iloc[rng.permutation(4)], shuffled(disab), shuffled(lgd),
            shuffled(cents), shuffled(_sape(factors)))


@pytest.mark.parametrize("seed", [0, 1, 2, 3])
def test_build_joins_by_code_not_position(seed):
    out = sdg.build_ni_df(*_build_inputs(seed)).set_index("OA11CD")
    assert sorted(out.index) == ["95AA01S1", "95AA01S2", "95AA01S3", "95AA01S4"]
    s1, s2, s3, s4 = (out.loc[f"95AA01S{i}"] for i in (1, 2, 3, 4))
    assert (s1.pop_count, s1.males_pop, s1.fem_pop) == (100, 55, 45)
    assert (s2.pop_count, s2.males_pop, s2.fem_pop) == (40, 20, 20)
    assert (s4.pop_count, s4.males_pop, s4.fem_pop) == (60, 30, 30)
    assert (s1.LGD2014, s1.LGD2014NAME) == ("N09000003", "Belfast")
    assert (s3.LGD2014, s3.LGD2014NAME) == ("N09000001", "Antrim and Newtownabbey")
    assert (s1.disab_ltd_lot, s1.disab_ltd_little) == (10, 20)
    assert (s4.disab_ltd_lot, s4.disab_ltd_little) == (6, 9)
    assert (s1.geometry.x, s1.geometry.y) == (100000, 200000)
    assert (s4.geometry.x, s4.geometry.y) == (103000, 200030)
    assert out.crs.to_epsg() == 27700


def test_build_age_bins():
    out = sdg.build_ni_df(*_build_inputs(0)).set_index("OA11CD")
    s1, s2, s4 = out.loc["95AA01S1"], out.loc["95AA01S2"], out.loc["95AA01S4"]
    assert (s1["0-4"], s1["25-29"], s1["90+"]) == (15, 50, 35)  # ages 3+4; 27; 92 + 100
    assert (s2["85-89"], s2["90+"]) == (25, 15)  # 89 is 85-89, 90 is 90+
    assert s4["0-4"] == 60
    for sa in out.index:
        assert out.loc[sa, AGE_BINS].sum() == out.loc[sa, "pop_count"]
    assert [c for c in AGE_BINS if c not in out.columns] == []


def test_build_non_disabled_is_census_total_minus_disabled_not_the_table_column():
    out = sdg.build_ni_df(*_build_inputs(1)).set_index("OA11CD")
    assert out.loc["95AA01S1", "disab_not_ltd"] == 70  # 100 - 10 - 20, not the stale 9999
    assert out.loc["95AA01S2", "disab_not_ltd"] == 30
    assert out.loc["95AA01S4", "disab_not_ltd"] == 45
    for sa in out.index:
        assert (out.loc[sa, ["disab_ltd_lot", "disab_ltd_little", "disab_not_ltd"]].sum()
                == out.loc[sa, "pop_count"])


def test_build_zero_population_sa_is_zero_not_nan():
    out = sdg.build_ni_df(*_build_inputs(2)).set_index("OA11CD")
    row = out.loc["95AA01S3"]
    cols = ["pop_count", "males_pop", "fem_pop", "disab_ltd_lot", "disab_ltd_little",
            "disab_not_ltd"] + AGE_BINS
    assert (row[cols] == 0).all()
    assert not out[cols].isna().any().any()


def test_build_keeps_total_population():
    out = sdg.build_ni_df(*_build_inputs(3))
    assert out["pop_count"].sum() == 200
    assert len(out) == 4


def test_build_missing_centroid_raises_naming_the_sa():
    usual, ages, disab, lgd, cents, sape = _build_inputs(0)
    cents = cents[cents["SA2011"] != "95AA01S2"]
    with pytest.raises(ValueError, match="95AA01S2"):
        sdg.build_ni_df(usual, ages, disab, lgd, cents, sape)


def test_build_missing_lgd_raises_naming_the_sa():
    usual, ages, disab, lgd, cents, sape = _build_inputs(0)
    lgd = lgd[lgd["SA2011"] != "95AA01S4"]
    with pytest.raises(ValueError, match="95AA01S4"):
        sdg.build_ni_df(usual, ages, disab, lgd, cents, sape)


# ---- population base: SAPE mid-2011, census only for shares ----------------------------------

def _scaled(factors, seed=0):
    return sdg.build_ni_df(*_build_inputs(seed, factors)).set_index("OA11CD")


def test_build_pop_count_is_the_sape_estimate_not_the_census_count():
    out = _scaled({"95AA01S1": 1.1, "95AA01S2": 0.5, "95AA01S4": 2.0})
    assert out.loc["95AA01S1", "pop_count"] == pytest.approx(110)
    assert out.loc["95AA01S2", "pop_count"] == pytest.approx(20)
    assert out.loc["95AA01S4", "pop_count"] == pytest.approx(120)
    assert out.loc["95AA01S3", "pop_count"] == 0
    assert out["pop_count"].sum() == pytest.approx(250)  # 110 + 20 + 0 + 120, not census 200
    assert "95ZZ99S9" not in out.index and len(out) == 4  # SAPE-only SAs are not added


def test_build_sex_is_scaled_by_sape_over_census_per_sa():
    out = _scaled({"95AA01S1": 1.1, "95AA01S2": 0.5, "95AA01S4": 2.0})
    # census S1 55/45 -> x1.1 = 60.5/49.5 ; S2 20/20 -> x0.5 = 10/10 ; S4 30/30 -> x2 = 60/60
    assert (out.loc["95AA01S1", "males_pop"], out.loc["95AA01S1", "fem_pop"]) == pytest.approx((60.5, 49.5))
    assert (out.loc["95AA01S2", "males_pop"], out.loc["95AA01S2", "fem_pop"]) == pytest.approx((10, 10))
    assert (out.loc["95AA01S4", "males_pop"], out.loc["95AA01S4", "fem_pop"]) == pytest.approx((60, 60))


def test_build_each_age_bin_is_scaled_by_the_sa_factor():
    out = _scaled({"95AA01S1": 1.1, "95AA01S2": 0.5, "95AA01S4": 2.0})
    s1 = out.loc["95AA01S1"]  # census: 0-4 = 15, 25-29 = 50, 90+ = 35
    assert (s1["0-4"], s1["25-29"], s1["90+"]) == pytest.approx((16.5, 55.0, 38.5))
    s2 = out.loc["95AA01S2"]  # census: 85-89 = 25, 90+ = 15
    assert (s2["85-89"], s2["90+"]) == pytest.approx((12.5, 7.5))
    assert out.loc["95AA01S4", "0-4"] == pytest.approx(120)


def test_build_disability_counts_are_scaled_and_non_disabled_is_the_remainder():
    out = _scaled({"95AA01S1": 1.1, "95AA01S2": 0.5, "95AA01S4": 2.0})
    s1, s2 = out.loc["95AA01S1"], out.loc["95AA01S2"]
    assert (s1.disab_ltd_lot, s1.disab_ltd_little) == pytest.approx((11, 22))  # census 10, 20
    assert s1.disab_not_ltd == pytest.approx(110 - 11 - 22)
    assert (s2.disab_ltd_lot, s2.disab_ltd_little) == pytest.approx((2, 3))  # census 4, 6
    assert s2.disab_not_ltd == pytest.approx(20 - 2 - 3)
    assert out.loc["95AA01S4", "disab_not_ltd"] == pytest.approx(120 - 12 - 18)


@pytest.mark.parametrize("seed", [0, 3])
def test_build_every_breakdown_still_sums_to_pop_count_after_scaling(seed):
    out = _scaled({"95AA01S1": 1.1, "95AA01S2": 0.5, "95AA01S4": 2.0}, seed)
    for sa, row in out.iterrows():
        n = row["pop_count"]
        assert row["males_pop"] + row["fem_pop"] == pytest.approx(n), sa
        assert row[AGE_BINS].sum() == pytest.approx(n), sa
        assert (row["disab_ltd_lot"] + row["disab_ltd_little"] + row["disab_not_ltd"]
                == pytest.approx(n)), sa


def test_build_sape_equal_to_census_leaves_census_counts_unchanged():
    out = _scaled(None)
    assert out.loc["95AA01S1", "males_pop"] == pytest.approx(55)
    assert out.loc["95AA01S1", "25-29"] == pytest.approx(50)


def test_build_sape_zero_for_a_populated_census_sa_gives_zero_not_nan():
    out = _scaled({"95AA01S4": 0})
    row = out.loc["95AA01S4"]
    assert row["pop_count"] == 0 and row["0-4"] == 0 and row["males_pop"] == 0
    assert not row[["disab_ltd_lot", "disab_ltd_little", "disab_not_ltd"]].isna().any()


def test_build_sa_missing_from_sape_raises_naming_the_sa():
    usual, ages, disab, lgd, cents, sape = _build_inputs(0)
    sape = sape[sape["Area_Code"] != "95AA01S2"]
    with pytest.raises(ValueError, match="95AA01S2"):
        sdg.build_ni_df(usual, ages, disab, lgd, cents, sape)


def test_build_sape_value_is_used_by_code_not_row_position():
    # SAPE rows come in a different order from the census rows in every seed.
    # S3 gets a non-zero census total here (1 usual resident, male, age 0) so it is scalable:
    # census 0 with SAPE > 0 is a ValueError (see the test below). _BUILD itself is unchanged,
    # since other tests rely on S3 being an empty census area.
    sizes = {"95AA01S1": 7.0, "95AA01S2": 3.0, "95AA01S3": 1.0, "95AA01S4": 5.0}
    for seed in range(4):
        usual, ages, disab, lgd, cents, _ = _build_inputs(seed)
        usual.loc[usual["SA Code"] == "95AA01S3", ["All usual residents", "Males"]] = [1, 1]
        ages.loc["95AA01S3", "0"] = 1
        sape = pd.DataFrame({"Area_Code": list(sizes), "2011": [100 * v for v in sizes.values()]})
        sape = sape.iloc[np.random.default_rng(seed + 10).permutation(4)]
        out = sdg.build_ni_df(usual, ages, disab, lgd, cents, sape).set_index("OA11CD")
        for sa, v in sizes.items():
            assert out.loc[sa, "pop_count"] == pytest.approx(100 * v), (seed, sa)


def test_build_census_zero_with_sape_above_zero_raises_naming_the_sa():
    # S3 is an empty census area (total 0) but SAPE says 100 people: no breakdown to scale
    usual, ages, disab, lgd, cents, _ = _build_inputs(0)
    sape = pd.DataFrame({"Area_Code": ["95AA01S1", "95AA01S2", "95AA01S3", "95AA01S4"],
                         "2011": [100.0, 40.0, 100.0, 60.0]})
    with pytest.raises(ValueError, match="95AA01S3"):
        sdg.build_ni_df(usual, ages, disab, lgd, cents, sape)


# ---- load_ni_df reads through input_spec -----------------------------------------------------

def test_load_ni_df_reads_inputs_via_input_spec_and_no_urban_rural(monkeypatch, config):
    import data_ingest as di
    usual, ages, disab, lgd, cents, sape = _build_inputs(0)
    asked = []

    def fake_spec(cfg, key):
        asked.append(key)
        return f"/nowhere/{key}", {}

    monkeypatch.setattr(di, "input_spec", fake_spec)
    monkeypatch.setattr(di, "read_ni_usual_pop", lambda p, **k: usual)
    monkeypatch.setattr(di, "read_ni_age_df", lambda p, **k: ages)
    monkeypatch.setattr(di, "read_disability_ni", lambda p, **k: disab)
    monkeypatch.setattr(di, "read_ni_sa_to_lgd", lambda p, **k: lgd)
    monkeypatch.setattr(sdg, "read_sa_centroids", lambda p, *a, **k: cents)
    years = []

    def fake_sape(p, year, **k):
        years.append(int(year))
        return sape

    monkeypatch.setattr(di, "read_ni_population_estimates", fake_sape)
    out = sdg.load_ni_df(config)
    assert out["pop_count"].sum() == 200
    assert years == [2011]  # mid-2011 is fixed, whatever calculation_year says
    for key in ["ni_usual_pop", "ni_age", "ni_disability", "ni_sa_to_lgd",
                "ni_population_estimates"]:
        assert key in asked, key
    assert not any("urban" in k or "urb_rur" in k for k in asked)


# ---- load_stops ------------------------------------------------------------------------------

def _write_stops(tmp_path, bus_rows=None, train_rows=None):
    """Real Translink headers. Bus: WGS84 Latitude/Longitude plus Irish Grid Easting/Northing
    (deliberately wrong here, so the test shows Latitude/Longitude are what is used). Train: quoted
    headers, Irish Grid Easting/Northing only, Type R = rail."""
    bus = tmp_path / "bus.csv"
    train = tmp_path / "train.csv"
    bus.write_text("LocationID,PTI_REF_GIS,Latitude,Longitude,Easting,Northing,IG_Code,Stop_Name\n"
                   + "".join(bus_rows if bus_rows is not None else
                             ["1,A1,54.5970,-5.9301,1,1,J1,City Hall\n"]))
    train.write_text('"Station","ID","Type","Type~Def","Easting","Northing"\n'
                     + "".join(train_rows if train_rows is not None else
                               ['"Central","R1","R","Rail",333829.3,374054.1\n']))
    return str(bus), str(train)


def test_load_stops_bus_from_lat_lon_train_from_irish_grid_both_to_bng(tmp_path):
    bus, train = _write_stops(tmp_path)
    stops = sdg.load_stops(bus, train)
    assert len(stops) == 2
    assert sorted(stops["capacity_type"]) == ["high", "low"]
    # the same physical point reached from WGS84 (bus) and from TM65 (train): see centroid test
    for _, s in stops.iterrows():
        assert s["Easting"] == pytest.approx(_CITY_HALL_BNG[0], abs=2)
        assert s["Northing"] == pytest.approx(_CITY_HALL_BNG[1], abs=2)
    assert stops.set_index("capacity_type").index.is_unique


def test_load_stops_keeps_only_type_r_train_rows(tmp_path):
    bus, train = _write_stops(tmp_path, bus_rows=[], train_rows=[
        '"Central","R1","R","Rail",333829.3,374054.1\n',
        '"Great Victoria St","B1","B","Bus",333900.0,374100.0\n',
        '"Odd","X1","X","Other",334000.0,374200.0\n'])
    stops = sdg.load_stops(bus, train)
    assert len(stops) == 1
    assert stops["capacity_type"].iloc[0] == "high"
    assert stops["Easting"].iloc[0] == pytest.approx(_CITY_HALL_BNG[0], abs=2)


def test_load_stops_drops_bus_rows_without_coordinates(tmp_path):
    bus, train = _write_stops(tmp_path, bus_rows=[
        "1,A1,54.5970,-5.9301,1,1,J1,City Hall\n", "2,A2,,,5,5,J2,No position\n"],
        train_rows=[])
    stops = sdg.load_stops(bus, train)
    assert len(stops) == 1 and stops["capacity_type"].iloc[0] == "low"


def test_load_stops_bus_ignores_its_irish_grid_columns(tmp_path):
    bus, train = _write_stops(tmp_path, train_rows=[])
    stops = sdg.load_stops(bus, train)
    assert stops["Easting"].iloc[0] > 100000  # not the 1 in the file's Easting column


def test_stops_and_centroids_agree_on_the_same_physical_point(tmp_path):
    """A bus stop in WGS84, a rail station in TM65 and a centroid in TM65 for one spot coincide."""
    bus, train = _write_stops(tmp_path)
    shp = tmp_path / "SA2011.shp"
    _write_sa_shapefile(shp, [("95AA01S1", *_CITY_HALL_TM65)])
    cents = sdg.read_sa_centroids(str(shp))
    stops = sdg.load_stops(bus, train)
    for _, s in stops.iterrows():
        d = np.hypot(s["Easting"] - cents.geometry.iloc[0].x, s["Northing"] - cents.geometry.iloc[0].y)
        assert d < 10


# ---- main ------------------------------------------------------------------------------------

@pytest.fixture
def patched(monkeypatch, config):
    cfg = copy.deepcopy(config)
    monkeypatch.setattr(sdg, "CONFIG", cfg)
    monkeypatch.setattr(sdg, "load_ni_df", lambda c: _ni_df())
    monkeypatch.setattr(sdg, "load_stops", lambda *a, **k: _stops_df())
    return cfg


def test_main_writes_results_csv(tmp_path, patched):
    out = tmp_path / "ni.csv"
    sdg.main(["--output", str(out)])
    res = pd.read_csv(out)
    assert set(res["Local Authority"]) == {"Belfast", "Antrim and Newtownabbey"}
    assert "Value" in res.columns


def test_main_las_option_writes_only_listed_lgds(tmp_path, patched):
    out = tmp_path / "ni.csv"
    sdg.main(["--las", "N09000003", "--output", str(out)])
    assert set(pd.read_csv(out)["Local Authority"]) == {"Belfast"}


def _write_feathers(tmp_path, patched, bus=None, train=None):
    """Write the two NI feathers and point the config inputs at them."""
    paths = {}
    for key, name, df in (("ni_bus_highly_serviced", "ni_bus_highly_serviced_stops.feather", bus),
                          ("ni_train_highly_serviced", "ni_train_highly_serviced_stops.feather", train)):
        path = tmp_path / name
        if df is not None:
            df.reset_index(drop=True).to_feather(path)
        patched.setdefault("inputs", {})[key] = {"path": str(path)}
        paths[key] = str(path)
    return paths


def _csv_value(res, la, series, measure="individual"):
    blank = res["Sex"].isna() & res["Age"].isna() & res["Disability Status"].isna()
    sel = res[blank & (res["Local Authority"] == la) & (res["Series"].fillna("") == series)
              & (res["Unit Measure"] == measure)]
    assert len(sel) == 1
    return float(sel["Value"].iloc[0])


def test_main_highly_serviced_true_uses_only_stops_in_the_feathers(tmp_path, patched):
    patched["use_highly_serviced"] = True
    _write_feathers(tmp_path, patched, bus=_hss(BUS2), train=_hss())
    out = tmp_path / "ni.csv"
    sdg.main(["--output", str(out)])
    res = pd.read_csv(out)
    assert _csv_value(res, "Belfast", "Served") == 0
    assert _csv_value(res, "Antrim and Newtownabbey", "Served") == 480


def test_main_highly_serviced_true_rail_feather_gives_1000m_buffer(tmp_path, patched):
    patched["use_highly_serviced"] = True
    _write_feathers(tmp_path, patched, bus=_hss(), train=_hss(RAIL))
    out = tmp_path / "ni.csv"
    sdg.main(["--output", str(out)])
    res = pd.read_csv(out)
    assert _csv_value(res, "Belfast", "Served") == 350  # S3 300 + S4 50
    assert _csv_value(res, "Antrim and Newtownabbey", "Served") == 0


@pytest.mark.parametrize("missing", ["bus", "train"])
def test_main_missing_feather_raises_file_not_found_naming_the_path(tmp_path, patched, missing):
    patched["use_highly_serviced"] = True
    paths = _write_feathers(tmp_path, patched,
                            bus=None if missing == "bus" else _hss(BUS1),
                            train=None if missing == "train" else _hss(RAIL))
    out = tmp_path / "ni.csv"
    with pytest.raises(FileNotFoundError) as err:
        sdg.main(["--output", str(out)])
    assert paths[f"ni_{missing}_highly_serviced"] in str(err.value)
    assert not out.exists()


def test_main_highly_serviced_false_does_not_need_the_feathers(tmp_path, patched):
    patched["use_highly_serviced"] = False
    _write_feathers(tmp_path, patched)  # paths set, files absent
    out = tmp_path / "ni.csv"
    sdg.main(["--output", str(out)])
    res = pd.read_csv(out)
    assert _csv_value(res, "Belfast", "Served") == 450  # all stops


def test_main_no_longer_errors_that_ni_has_no_timetable(tmp_path, patched):
    patched["use_highly_serviced"] = True
    patched.pop("ni_highly_serviced", None)
    _write_feathers(tmp_path, patched, bus=_hss(BUS1, BUS2), train=_hss(RAIL))
    out = tmp_path / "ni.csv"
    sdg.main(["--output", str(out)])
    assert out.exists()


# ---- real data -------------------------------------------------------------------------------

@pytest.mark.data
def test_total_population_within_half_percent_of_census_2011():
    import os
    for path in (sdg.BUS_STOPS_PATH, sdg.TRAIN_STOPS_PATH):
        if not os.path.exists(path):
            pytest.skip(f"{path} not present")
    cfg = copy.deepcopy(sdg.CONFIG)
    cfg["use_highly_serviced"] = False
    ni = sdg.load_ni_df(cfg)
    sape_total = 1_814_297  # NISRA SAPE mid-2011, all 4,537 small areas
    census = sape_total
    assert abs(ni["pop_count"].sum() - sape_total) / sape_total <= 0.005
    assert abs(ni["pop_count"].sum() - 1_810_863) / 1_810_863 <= 0.01  # and near the census
    # breakdowns follow the estimate, not the census
    assert abs(ni["males_pop"].sum() + ni["fem_pop"].sum() - sape_total) / sape_total <= 0.005
    assert abs(ni[AGE_BINS].sum().sum() - sape_total) / sape_total <= 0.005
    res = sdg.calculate(ni, sdg.load_stops(sdg.BUS_STOPS_PATH, sdg.TRAIN_STOPS_PATH), cfg)
    blank = lambda col: res[col].fillna("").astype(str) == ""  # noqa: E731
    tot = res[(res["Unit Measure"] == "individual") & blank("Series") & blank("Sex")
              & blank("Age") & blank("Disability Status")]
    assert abs(tot["Value"].astype(float).sum() - census) / census <= 0.005
