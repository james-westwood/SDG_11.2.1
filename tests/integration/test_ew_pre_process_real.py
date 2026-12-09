"""Real-data check for England and Wales pre-processing (TASK-04). Run with `pytest -m data`
under a memory cap (see CLAUDE.md rule 5). Skips when any input is absent. Writes to tmp."""
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.data

EW_OA_COUNT = 181_408
EW_LAD_COUNT = 348
EW_PERSONS_2011 = 56_170_927  # TASK-03 real 2011 total

INPUTS = [
    "data/LA_shp/2011/LAD_Dec_2011_EW_BGC.shp",
    "data/Output_Areas__December_2011__Boundaries_EW_BGC.csv",
    "data/population_estimates/2011/pop_estimate_2011.xlsx",
    "data/pop_weighted_centroids/2011",
    "data/disability_status/nomis_QS303.csv",
    "data/RUC11_OA11_EW.csv",
]


@pytest.fixture(scope="module")
def result(tmp_path_factory):
    missing = [p for p in INPUTS if not (REPO_ROOT / p).exists()]
    if missing or not list((REPO_ROOT / "data/oa_la_mapping/2011").glob("*.csv")):
        pytest.skip(f"inputs absent: {missing}")
    import pre_processing.eng_wales_pre_process as ew
    out = tmp_path_factory.mktemp("ew")
    ew.main(data_dir=REPO_ROOT / "data", output_dir=out, skip_stops=True)
    import geopandas as gpd
    return gpd.read_file(out / "ew_df.geojson")


def test_row_per_oa(result):
    assert len(result) == EW_OA_COUNT
    assert result["OA11CD"].is_unique


def test_covers_348_lads_no_null_lad_code(result):
    assert result["LAD11CD"].notna().all()
    assert result["LAD11CD"].nunique() == EW_LAD_COUNT


def test_population_total_neither_lost_nor_duplicated(result):
    assert result["pop_count"].sum() == EW_PERSONS_2011
    assert (result["males_pop"] + result["fem_pop"] == result["pop_count"]).all()


def test_no_null_joined_values_and_crs(result):
    assert not result[["pop_count", "urb_rur_class", "disab_ltd_lot", "LAD11NM"]].isna().any().any()
    assert result.geometry.notna().all()
