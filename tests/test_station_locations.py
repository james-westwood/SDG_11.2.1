"""Tests for the station_locations.csv rebuild (TASK-07).

Finding: the train pipeline (src/time_table/SDG_train_timetable.py) reads
data/england_train_timetable/station_locations.csv with usecols station_code, latitude,
longitude and merges it LEFT onto the MSN stations with
``left_on='crs_code', right_on='station_code'``. So station_code is the 3-letter **CRS**,
NOT the TIPLOC (data_sources.md currently says TIPLOC: wrong). NaPTAN RLY rows carry only
TIPLOC (ATCOCode '9100'+TIPLOC; NaptanCode is empty), and Stops.feather has only
ATCOCode, NaptanCode, CommonName, Easting, Northing, StopType, Status (no lat/lon, no CRS).
The CRS comes from the NaPTAN XML for ATCO area 910 (rail), downloaded from
https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes=910&dataFormat=xml, where each
StopPoint has <AtcoCode> and, under StopClassification/OffStreet/Rail/AnnotatedRailRef,
<TiplocRef> and <CrsRef> (namespace http://www.naptan.org.uk/). Latitude/Longitude come from
the NaPTAN stops CSV (data/stops/stops_<date>.csv).

API under test
--------------
* ``station_locations.build_station_locations(stops_df, rail_refs_df) -> DataFrame``
  (module ``src/station_locations.py``). ``stops_df``: NaPTAN stops with ATCOCode, StopType,
  Status, Latitude, Longitude. ``rail_refs_df``: output of ``parse_rail_refs`` (AtcoCode, CrsCode).
* ``station_locations.parse_rail_refs(xml_path) -> DataFrame[AtcoCode, TiplocCode, CrsCode]``:
  streaming (iterparse, namespace-aware); one row per StopPoint that has an AnnotatedRailRef
  with a non-empty CrsRef (StopPoints without CrsRef or without a rail ref give no row);
  all text stripped; handles a UTF-8 BOM; row order = file order.
  Returns columns exactly [station_code, latitude, longitude], sorted by station_code,
  default RangeIndex. Rules: only StopType RLY (entrances RSE and platforms RPL ignored);
  per CRS prefer Status 'active' rows, but a CRS with only inactive RLY rows is still output
  (the indicator year is 2011, so stations closed since must keep coordinates); CRS stripped and upper-cased, blank CRS dropped; rows with missing
  or non-GB coordinates dropped (lat 49.8..60.9, lon -8.7..1.8); duplicates per CRS collapse
  to the row with the lowest ATCOCode among the active ones, else among the inactive ones
  (independent of input order).
  Raises ValueError if stops_df lacks Latitude/Longitude (Stops.feather would).
* ``fetch_data.fetch_stations(stops_csv, rail_xml, out) -> Path`` in scripts/fetch_data.py
  reads the stops CSV and the NaPTAN 910 XML (via parse_rail_refs), calls the builder and
  writes ``out`` (CSV, no index). The step downloads the URL above to
  data/stops/naptan_rail_910.xml first when absent. Step name
  ``stations`` is added to ``--only`` and the default step list.
"""
import importlib.util
import re
from pathlib import Path

import pandas as pd
import pytest

import station_locations as sl
from tests.fixtures import station_locations_fixture as fx

REPO = Path(__file__).resolve().parent.parent
COLS = ["station_code", "latitude", "longitude"]
XML_FIXTURE = REPO / "tests" / "fixtures" / "naptan_rail_910_fixture.xml"


def _load_fetch_data():
    spec = importlib.util.spec_from_file_location("fetch_data", REPO / "scripts" / "fetch_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def built():
    return sl.build_station_locations(fx.stops_df(), fx.rail_refs_df())


def test_output_has_exactly_the_three_columns(built):
    assert list(built.columns) == COLS


def test_output_matches_expected_stations_and_coordinates(built):
    assert built["station_code"].tolist() == sorted(fx.EXPECTED)
    got = built.set_index("station_code")
    for code, (lat, lon) in fx.EXPECTED.items():
        assert got.loc[code, "latitude"] == pytest.approx(lat)
        assert got.loc[code, "longitude"] == pytest.approx(lon)


def test_no_duplicate_station_code(built):
    assert not built["station_code"].duplicated().any()


def test_lat_lon_within_gb_bounds(built):
    assert built["latitude"].between(49.8, 60.9).all()
    assert built["longitude"].between(-8.7, 1.8).all()
    assert "OFF" not in set(built["station_code"])  # (0, 0) dropped


def test_station_code_is_crs_not_tiploc(built):
    assert all(re.fullmatch(r"[A-Z]{3}", c) for c in built["station_code"])
    assert "ABRGVNY" not in set(built["station_code"])


def test_entrances_and_platforms_ignored(built):
    # RSE entrance (CDF, 51.4760) must not replace the RLY row; RPL platform (TYA) absent
    assert built.set_index("station_code").loc["CDF", "latitude"] == pytest.approx(51.4757)
    assert "TYA" not in set(built["station_code"])


def test_station_with_only_entrance_row_is_not_output():
    stops = fx.stops_df()
    stops = stops[stops.ATCOCode != "9100CRDFCEN"]
    out = sl.build_station_locations(stops, fx.rail_refs_df())
    assert "CDF" not in set(out["station_code"])


def test_inactive_row_cannot_win_when_an_active_row_exists(built):
    # 9100KGXOLD (inactive) sorts before 9100KNGX (active) but must lose
    assert built.set_index("station_code").loc["KGX", "latitude"] == pytest.approx(51.5309)


def test_inactive_only_crs_is_still_output(built):
    got = built.set_index("station_code")
    assert got.loc["OLD", "latitude"] == pytest.approx(52.0)
    assert got.loc["OLD", "longitude"] == pytest.approx(-1.0)


def test_inactive_only_duplicates_collapse_to_lowest_atcocode(built):
    assert built.set_index("station_code").loc["CLS", "latitude"] == pytest.approx(52.1)


def test_duplicates_collapse_to_lowest_atcocode():
    out = sl.build_station_locations(fx.stops_df(), fx.rail_refs_df())
    assert out.set_index("station_code").loc["WAT", "latitude"] == pytest.approx(51.5033)


def test_result_independent_of_input_row_order(built):
    shuffled = sl.build_station_locations(
        fx.stops_df().sample(frac=1, random_state=3).reset_index(drop=True),
        fx.rail_refs_df().sample(frac=1, random_state=4).reset_index(drop=True))
    pd.testing.assert_frame_equal(built, shuffled)


def test_missing_coordinates_dropped(built):
    assert "NCD" not in set(built["station_code"])
    assert built[["latitude", "longitude"]].notna().all().all()


def test_stops_without_rail_reference_or_blank_crs_dropped(built):
    assert len(built) == len(fx.EXPECTED)  # NOREF and NOCRS contribute nothing


def test_crs_whitespace_and_case_normalised(built):
    assert "LWR" in set(built["station_code"])


def test_sorted_with_default_index(built):
    assert built.index.tolist() == list(range(len(built)))


def test_empty_input_gives_empty_frame_with_columns():
    out = sl.build_station_locations(fx.stops_df().iloc[0:0], fx.rail_refs_df())
    assert list(out.columns) == COLS and len(out) == 0


def test_stops_without_lat_lon_columns_raises():
    with pytest.raises(ValueError):
        sl.build_station_locations(fx.stops_df().drop(columns=["Latitude", "Longitude"]),
                                   fx.rail_refs_df())


# --- parse_rail_refs ---------------------------------------------------------------------

def test_parse_rail_refs_columns_and_rows():
    out = sl.parse_rail_refs(XML_FIXTURE)
    assert list(out.columns) == ["AtcoCode", "TiplocCode", "CrsCode"]
    assert out.values.tolist() == [["9100TSTAAA", "TSTAAA", "TAA"],
                                   ["9100TSTCCC", "TSTCCC", "TCC"]]


def test_parse_rail_refs_skips_stoppoint_without_crsref_and_platforms():
    out = sl.parse_rail_refs(XML_FIXTURE)
    assert "9100TSTBBB" not in set(out["AtcoCode"])  # RLY without CrsRef
    assert "9100ZZTSTP1" not in set(out["AtcoCode"])  # RPL, no rail ref


def test_parse_rail_refs_accepts_str_path_and_bom(tmp_path):
    p = tmp_path / "bom.xml"
    p.write_bytes(b"\xef\xbb\xbf" + XML_FIXTURE.read_bytes())
    assert len(sl.parse_rail_refs(str(p))) == 2


def test_parse_rail_refs_feeds_builder():
    refs = sl.parse_rail_refs(XML_FIXTURE)
    stops = pd.DataFrame({"ATCOCode": ["9100TSTAAA", "9100TSTCCC"], "StopType": "RLY",
                          "Status": "active", "Latitude": [51.715, 52.5],
                          "Longitude": [-3.443, -2.0]})
    out = sl.build_station_locations(stops, refs)
    assert out["station_code"].tolist() == ["TAA", "TCC"]


# --- agreement with what the train pipeline reads -------------------------------------

def _train_source() -> str:
    return (REPO / "src" / "time_table" / "SDG_train_timetable.py").read_text()


def test_pipeline_reads_the_same_three_columns():
    src = _train_source()
    m = re.search(r"usecols=\[(.*?)\]", src, re.S)
    assert m
    assert re.findall(r"'(\w+)'", m.group(1)) == COLS


def test_pipeline_joins_station_code_on_crs_code():
    # Behavioural: coordinates are matched on CRS (station_code), never on TIPLOC.
    import pandas as pd
    from time_table import time_table_utils as ttu
    msn = pd.DataFrame([("Alpha", "AAAA", "AAA"),     # CRS matches station_code: gets coordinates
                        ("Bravo", "BBBB", "BBB")],    # only its TIPLOC appears in the locations file
                       columns=["station_name", "tiploc_code", "crs_code"])
    locs = pd.DataFrame({"station_code": ["AAA", "BBBB"], "latitude": [51.5, 52.5],
                         "longitude": [-3.5, -2.5]})
    out = ttu.drop_stations_without_coordinates(msn, locs)
    assert list(out["crs_code"]) == ["AAA"]
    row = out.iloc[0]
    assert (row["latitude"], row["longitude"]) == (51.5, -3.5)


def test_pipeline_filename_matches_config():
    import yaml
    cfg = yaml.safe_load((REPO / "config.yaml").read_text())
    assert cfg["station_locations"] == "station_locations.csv"


def test_data_sources_documents_crs_not_tiploc():
    row = next(line for line in (REPO / "data_sources.md").read_text().splitlines()
               if "station_locations.csv" in line)
    assert "CRS" in row and "TIPLOC" not in row.replace("TIPLOC to", "")


# --- fetch_data step ---------------------------------------------------------------------

def test_fetch_stations_writes_csv_the_pipeline_can_read(tmp_path):
    fetch_data = _load_fetch_data()
    stops_csv, out = tmp_path / "stops.csv", tmp_path / "o" / "station_locations.csv"
    pd.DataFrame({"ATCOCode": ["9100TSTAAA", "9100TSTBBB", "9100TSTCCC", "9100ZZTSTP1"],
                  "StopType": ["RLY", "RLY", "RLY", "RPL"],
                  "Status": ["active", "inactive", "active", "active"],
                  "Latitude": [51.715, 51.645, 52.5, 52.50001],
                  "Longitude": [-3.443, -3.327, -2.0, -2.00001]}).to_csv(stops_csv, index=False)
    out.parent.mkdir()
    fetch_data.fetch_stations(stops_csv, XML_FIXTURE, out)
    df = pd.read_csv(out, usecols=COLS)  # exactly how SDG_train_timetable reads it
    assert df["station_code"].tolist() == ["TAA", "TCC"]
    assert df["latitude"].tolist() == pytest.approx([51.715, 52.5])


def test_fetch_data_registers_stations_step():
    src = (REPO / "scripts" / "fetch_data.py").read_text()
    assert "def fetch_stations" in src and "stations" in src.split("def main")[1]
    assert "atcoAreaCodes=910" in src and "naptan_rail_910.xml" in src
