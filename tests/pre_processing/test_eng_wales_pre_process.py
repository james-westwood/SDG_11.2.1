"""Tests for src/pre_processing/eng_wales_pre_process.py (TASK-04).

Public API targeted (module imported as ``ew``); the module must import with no side effects
(no config-driven file access, downloads or writes at import):

* ``ew.build_ew_dataframe(data_dir="data", config=None) -> geopandas.GeoDataFrame``
  Pure joins step. Reads the inputs below ``data_dir`` (same layout as ``data/``; the
  oa_la_mapping CSV is the first *.csv in its folder; population from
  ``population_estimates/<population_year>/pop_estimate_<year>.xlsx``, sheets
  ``Mid-<y> Persons/Males/Females``, header on Excel row 5) and returns one row per output
  area, with no stop data and no I/O besides reading. ``config`` is a dict like config.yaml
  (None = load ./config.yaml). Output columns include:
    OA11CD, LAD11CD, LAD11NM (the local-authority shapefile's spelling),
    pop_count (persons), males_pop, fem_pop (the sheets' "All Ages"),
    persons 5-year age bins "0-4" ... "85-89" and "90+" (as dt.bin_pop_ages makes them),
    disab_ltd_lot, disab_ltd_little, disab_not_ltd, urb_rur_class ("urban"/"rural"),
    and the population weighted centroid as the active geometry in EPSG:27700.
  LADs with no OAs (e.g. Scottish ones, or any E/W LAD absent from the lookup) must not
  add rows. The calculation method (binning, urban codes) is unchanged.
* ``ew.main(config=None, data_dir="data", output_dir=None, skip_stops=False)`` runs the whole
  step and writes ``ew_df.geojson`` (the result of build_ew_dataframe) and the other
  existing outputs into ``output_dir`` (None = config eng_wales_preprocessed_output).
  ``skip_stops=True`` skips the NaPTAN / highly-serviced-stop processing (needs data/stops
  and the timetable feathers) so tests can run without them.
"""
import pandas as pd
import pytest
import yaml

import pre_processing.eng_wales_pre_process as ew  # noqa: E402
from tests.fixtures import ew_pre_process_fixture as fx

BINS = [(f"{s}-{s + 4}", [str(a) for a in range(s, s + 5)]) for s in range(0, 90, 5)] \
    + [("90+", ["90+"])]


@pytest.fixture
def data_dir(tmp_path):
    return fx.write_inputs(tmp_path / "data")


@pytest.fixture
def config():
    return fx.load_config()


@pytest.fixture
def df(data_dir, config):
    return ew.build_ew_dataframe(data_dir=data_dir, config=config)


def row(df, oa):
    r = df[df["OA11CD"] == oa]
    assert len(r) == 1
    return r.iloc[0]


def test_module_imports_without_running_the_pipeline():
    assert callable(ew.main) and callable(ew.build_ew_dataframe)


def test_one_row_per_oa_none_dropped(df):
    assert len(df) == 4
    assert df["OA11CD"].is_unique
    assert set(df["OA11CD"]) == {o["oa"] for o in fx.OAS}


def test_scottish_lad_without_oas_adds_no_row(df):
    assert not df["LAD11CD"].astype(str).str.startswith("S").any()
    assert df["LAD11CD"].notna().all()


def test_lad_code_and_canonical_name_per_oa(df):
    for o in fx.OAS:
        r = row(df, o["oa"])
        assert r["LAD11CD"] == o["lad"]
        assert r["LAD11NM"] == o["lad_nm"]
    assert df["LAD11CD"].nunique() == 3


def test_lad_name_differing_only_by_case_and_whitespace_does_not_drop_oa(df):
    # lookup CSV says " MIDDLESBROUGH ", the shapefile says "Middlesbrough"
    r = row(df, "E00000003")
    assert r["LAD11CD"] == "E06000002"
    assert r["LAD11NM"] == "Middlesbrough"
    assert r["pop_count"] == sum(fx.person(2, a) for a in fx.AGES)


def test_population_totals_by_sex(df):
    for i, o in enumerate(fx.OAS):
        r = row(df, o["oa"])
        assert r["males_pop"] == sum(fx.male(i, a) for a in fx.AGES)
        assert r["fem_pop"] == sum(fx.female(i, a) for a in fx.AGES)
        assert r["pop_count"] == sum(fx.person(i, a) for a in fx.AGES)
        assert r["males_pop"] + r["fem_pop"] == r["pop_count"]


def test_population_age_bins_match_inputs(df):
    for i, o in enumerate(fx.OAS):
        r = row(df, o["oa"])
        for label, ages in BINS:
            assert r[label] == sum(fx.person(i, a) for a in ages), (o["oa"], label)
        assert sum(r[label] for label, _ in BINS) == r["pop_count"]


def test_disability_counts_copied_per_oa(df):
    for o in fx.OAS:
        r = row(df, o["oa"])
        lot, little, none = o["dis"]
        assert (r["disab_ltd_lot"], r["disab_ltd_little"], r["disab_not_ltd"]) == (lot, little, none)


def test_urban_rural_flag_per_oa(df):
    for o in fx.OAS:
        assert row(df, o["oa"])["urb_rur_class"] == o["urb"]


def test_centroid_geometry_in_epsg27700_with_fixture_coordinates(df):
    assert df.geometry.name in df.columns
    assert df.crs is not None and df.crs.to_epsg() == 27700
    assert df.geometry.notna().all()
    for o in fx.OAS:
        g = row(df, o["oa"]).geometry
        assert g.geom_type == "Point"
        assert (g.x, g.y) == o["xy"]


def test_no_null_values_in_joined_columns(df):
    cols = ["OA11CD", "LAD11CD", "LAD11NM", "pop_count", "males_pop", "fem_pop",
            "disab_ltd_lot", "disab_ltd_little", "disab_not_ltd", "urb_rur_class"]
    assert not df[cols].isna().any().any()


def test_main_writes_ew_df_geojson_to_output_dir(data_dir, config, tmp_path):
    import geopandas as gpd
    out = tmp_path / "out"
    ew.main(config=config, data_dir=data_dir, output_dir=out, skip_stops=True)
    g = gpd.read_file(out / "ew_df.geojson")
    assert len(g) == 4 and g["OA11CD"].is_unique
    assert set(g["LAD11CD"]) == {"E06000001", "E06000002", "W06000001"}
    assert g["pop_count"].sum() == sum(fx.person(i, a) for i in range(4) for a in fx.AGES)


def test_main_is_importable_via_runpy_guard():
    # importing must not execute the pipeline; running as __main__ is main.py's job
    import inspect
    src = inspect.getsource(ew)
    assert "__name__ == '__main__'" in src or '__name__ == "__main__"' in src
