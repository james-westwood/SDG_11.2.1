"""TASK-20: OA joins (pre-processing) and stops -> OA buffers (calculation) record coverage.

Seams (default None = old behaviour, thresholds not enforced):

    eng_wales_pre_process.build_ew_dataframe(data_dir="data", config=None, reports=None)
        appends reports named oa_to_population, oa_to_centroids, oa_to_ruc, oa_to_disability,
        oa_to_la_lookup. Left = the OA11CD of the centroid base, except oa_to_centroids whose
        left = the population OA11CD. Thresholds (config["join_coverage"]) are checked BEFORE the
        existing null-validation, so an OA missing from RUC raises JoinCoverageError (a ValueError)
        naming oa_to_ruc when the rate is below the minimum.
    eng_wales_pre_process.main(...) writes/updates <config data_output>/join_coverage.csv.
    SDG_eng_wales.calculate(ew_df, stops_df, config, las=None, bus_hss=None, train_hss=None,
                            reports=None)
        appends stops_to_oa_buffers: left = ATCOCode of the stops that reach buffering (after the
        existing status/type/coordinate filters), matched = stops whose buffer contains at least
        one OA centroid of ew_df.
    SDG_eng_wales.main(...) upserts stops_to_oa_buffers into <CONFIG data_output>/join_coverage.csv
        with timetable_date = CONFIG timetable_date and the ew-df/stops paths in input_files.
"""
import geopandas as gpd
import pandas as pd
import pytest
from shapely.geometry import Point

import join_coverage as jc
import pre_processing.eng_wales_pre_process as ew
import SDG_eng_wales as sdg
from tests.fixtures import ew_pre_process_fixture as fx
from tests.test_sdg_eng_wales import AGE_BINS

OA_NAMES = ["oa_to_population", "oa_to_centroids", "oa_to_ruc", "oa_to_disability",
            "oa_to_la_lookup"]


@pytest.fixture
def config():
    cfg = fx.load_config()
    cfg["join_coverage"] = {n: 0.0 for n in jc.JOIN_NAMES}
    cfg["use_highly_serviced"] = False
    return cfg


@pytest.fixture
def data_dir(tmp_path):
    return fx.write_inputs(tmp_path / "data")


def _by_name(reports):
    out = {r.name: r for r in reports}
    assert len(out) == len(reports)
    return out


# ---- OA joins ---------------------------------------------------------------------------------

def test_oa_joins_all_reported_fully_matched_on_clean_fixture(data_dir, config):
    reports = []
    df = ew.build_ew_dataframe(data_dir=data_dir, config=config, reports=reports)
    got = _by_name(reports)
    assert set(OA_NAMES) <= set(got)
    for name in OA_NAMES:
        r = got[name]
        assert (r.n_left, r.n_matched, r.n_dropped, r.match_rate) == (4, 4, 0, 1.0), name
    assert len(df) == 4


def test_oa_missing_from_ruc_is_reported_and_below_threshold_raises(data_dir, config):
    path = data_dir / "RUC11_OA11_EW.csv"
    d = pd.read_csv(path)
    d[d["OA11CD"] != "E00000002"].to_csv(path, index=False)
    config["join_coverage"]["oa_to_ruc"] = 0.9
    with pytest.raises(jc.JoinCoverageError, match="oa_to_ruc"):
        ew.build_ew_dataframe(data_dir=data_dir, config=config, reports=[])


def test_oa_missing_from_ruc_report_contents(data_dir, config):
    path = data_dir / "RUC11_OA11_EW.csv"
    d = pd.read_csv(path)
    d[d["OA11CD"] != "E00000002"].to_csv(path, index=False)
    reports = []
    config["join_coverage"]["oa_to_ruc"] = 0.0
    with pytest.raises(ValueError, match="E00000002"):    # existing null validation still runs
        ew.build_ew_dataframe(data_dir=data_dir, config=config, reports=reports)
    r = _by_name(reports)["oa_to_ruc"]
    assert (r.n_left, r.n_matched, r.n_dropped, r.examples) == (4, 3, 1, ["E00000002"])


def test_build_without_reports_unchanged(data_dir, config):
    config["join_coverage"]["oa_to_ruc"] = 1.0
    assert len(ew.build_ew_dataframe(data_dir=data_dir, config=config)) == 4


def test_pre_process_main_writes_join_coverage_csv(tmp_path, data_dir, config):
    out_dir = tmp_path / "data_output"
    config["data_output"] = str(out_dir)
    ew.main(config=config, data_dir=data_dir, output_dir=tmp_path / "pre", skip_stops=True)
    df = pd.read_csv(out_dir / "join_coverage.csv")
    assert set(OA_NAMES) <= set(df["join"])
    row = df[df["join"] == "oa_to_ruc"].iloc[0]
    assert row["n_left"] == 4 and row["n_dropped"] == 0
    assert str(row["timetable_date"]) == str(config["timetable_date"])
    assert "RUC11_OA11_EW.csv" in row["input_files"]
    assert pd.notna(row["timestamp"])


# ---- stops -> OA buffers ----------------------------------------------------------------------

def _tiny_ew():
    row = {"OA11CD": "A1", "LAD11CD": "E1", "LAD11NM": "Alpha", "pop_count": 10, "males_pop": 5,
           "fem_pop": 5, "disab_ltd_lot": 1, "disab_ltd_little": 1, "disab_not_ltd": 8,
           "urb_rur_class": "urban", "geometry": Point(100000, 200000)}
    row.update({b: 0 for b in AGE_BINS})
    row["25-29"] = 10
    return gpd.GeoDataFrame([row], geometry="geometry", crs="EPSG:27700")


def _tiny_stops():
    def stop(code, e):
        return {"ATCOCode": code, "NaptanCode": code, "CommonName": code, "Easting": e,
                "Northing": 200000.0, "StopType": "BCT", "Status": "active"}
    # bus buffer is 500 m: "near" 300 m away reaches the OA, "far" 50 km away does not
    return pd.DataFrame([stop("near", 100300.0), stop("far", 150000.0)])


def test_calculate_records_stops_to_oa_buffers(config):
    reports = []
    sdg.calculate(_tiny_ew(), _tiny_stops(), config, reports=reports)
    r = _by_name(reports)["stops_to_oa_buffers"]
    assert (r.n_left, r.n_matched, r.n_dropped, r.examples) == (2, 1, 1, ["far"])
    assert r.match_rate == 0.5


def test_calculate_below_threshold_raises_naming_join(config):
    config["join_coverage"]["stops_to_oa_buffers"] = 0.9
    with pytest.raises(jc.JoinCoverageError, match="stops_to_oa_buffers"):
        sdg.calculate(_tiny_ew(), _tiny_stops(), config, reports=[])


def test_calculate_without_reports_unchanged(config):
    config["join_coverage"]["stops_to_oa_buffers"] = 1.0
    res = sdg.calculate(_tiny_ew(), _tiny_stops(), config)
    assert len(res) > 0


def test_sdg_main_upserts_join_coverage_csv(tmp_path, config, monkeypatch):
    out_dir = tmp_path / "data_output"
    out_dir.mkdir()
    pd.DataFrame({"join": ["oa_to_ruc"], "n_left": [4]}).to_csv(out_dir / "join_coverage.csv",
                                                                index=False)
    for k in ("use_highly_serviced",):
        monkeypatch.setitem(sdg.CONFIG, k, False)
    monkeypatch.setitem(sdg.CONFIG, "data_output", str(out_dir))
    monkeypatch.setitem(sdg.CONFIG, "join_coverage", dict(config["join_coverage"]))
    ew_path, stops_path = tmp_path / "ew_df.geojson", tmp_path / "Stops.feather"
    _tiny_ew().to_file(ew_path, driver="GeoJSON")
    _tiny_stops().to_feather(stops_path)
    sdg.main(["--ew-df", str(ew_path), "--stops", str(stops_path),
              "--output", str(tmp_path / "res.csv")])
    df = pd.read_csv(out_dir / "join_coverage.csv")
    assert {"oa_to_ruc", "stops_to_oa_buffers"} <= set(df["join"])
    row = df[df["join"] == "stops_to_oa_buffers"].iloc[0]
    assert (row["n_left"], row["n_matched"], row["n_dropped"]) == (2, 1, 1)
    assert str(row["timetable_date"]) == str(sdg.CONFIG["timetable_date"])
    assert "ew_df.geojson" in row["input_files"]
