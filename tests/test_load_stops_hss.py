"""Regression: load_stops with BOTH highly serviced feathers present (TASK-20).

Crash seen in the real pre-processing on 2026-12-12: KeyError ['station_code'] not in index.
The train feather (time_table_utils.train_highly_serviced_stops) has columns
tiploc_code, crs_code, Easting, Northing and no NaptanCode, so the train stops need
crs_code renamed to station_code. The bus feather has ATCOCode, NaptanCode, Easting, Northing.

Set EW_PRE_PROCESS_PY to a path to load a copy of eng_wales_pre_process.py from elsewhere
(used to check the test fails against the master version). Unset, the module is imported
from src/ as normal.
"""
import importlib.util
import os

import pandas as pd
import pytest

import pre_processing.eng_wales_pre_process as ew_src

EW_OVERRIDE = os.environ.get("EW_PRE_PROCESS_PY")


def _load_ew():
    if not EW_OVERRIDE:
        return ew_src
    spec = importlib.util.spec_from_file_location("ew_copy_under_test", EW_OVERRIDE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ew = _load_ew()

NAPTAN = pd.DataFrame({
    "StopType": ["PLT", "BCT"],
    "Status": ["active", "active"],
    "NaptanCode": ["9400ZZTRAM1", "6100SYN0001"],
    "Easting": [325000.0, 326000.0],
    "Northing": [400000.0, 401000.0],
})


@pytest.fixture
def stop_dirs(tmp_path):
    bus_dir = tmp_path / "bus"
    train_dir = tmp_path / "train"
    bus_dir.mkdir()
    train_dir.mkdir()
    pd.DataFrame({
        "ATCOCode": ["2800A001", "2800A002"],
        "NaptanCode": ["bstopA01", "bstopA02"],
        "Easting": [530100.0, 531200.0],
        "Northing": [180100.0, 181200.0],
    }).to_feather(bus_dir / "bus_highly_serviced_stops.feather")
    pd.DataFrame({
        "tiploc_code": ["LEEDS", "YORK"],
        "crs_code": ["LDS", "YRK"],
        "Easting": [429700.0, 460400.0],
        "Northing": [433100.0, 451900.0],
    }).to_feather(train_dir / "train_highly_serviced_stops.feather")
    return bus_dir, train_dir


@pytest.fixture
def config(stop_dirs, monkeypatch):
    bus_dir, train_dir = stop_dirs
    monkeypatch.setattr(ew.di, "get_stops_file",
                        lambda url, dir: NAPTAN.copy())
    return {
        "bus_in_dir": str(bus_dir),
        "train_in_dir": str(train_dir),
        "naptan_api": "http://naptan.invalid/unused",
        "default_crs": "EPSG:27700",
    }


def test_load_stops_with_both_feathers_does_not_raise(config):
    stops = ew.load_stops(config)
    assert stops is not None
    assert len(stops) == 5  # 2 bus + 2 train + 1 active tram (BCT excluded)


def test_load_stops_fills_station_code_from_naptan_for_bus_and_tram(config):
    stops = ew.load_stops(config)
    by_mode = {m: g for m, g in stops.groupby("transport_mode")}

    assert sorted(by_mode["bus"]["station_code"]) == ["bstopA01", "bstopA02"]
    assert sorted(by_mode["tram_metro"]["station_code"]) == ["9400ZZTRAM1"]


def test_load_stops_fills_station_code_from_crs_for_train(config):
    stops = ew.load_stops(config)
    train = stops[stops["transport_mode"] == "train"]

    assert sorted(train["station_code"]) == ["LDS", "YRK"]
    assert train["station_code"].notna().all()


def test_load_stops_keeps_coordinates_and_capacity_for_train_rows(config):
    stops = ew.load_stops(config).set_index("station_code")

    assert stops.loc["LDS", "capacity_type"] == "high"
    assert stops.loc["LDS", "easting"] == 429700.0
    assert stops.loc["LDS", "northing"] == 433100.0
    assert stops.loc["LDS", "geometry"].x == 429700.0
    assert stops.loc["LDS", "geometry"].y == 433100.0
    assert stops.loc["bstopA01", "capacity_type"] == "low"
