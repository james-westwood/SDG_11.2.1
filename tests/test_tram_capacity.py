"""Trams, metro and light rail (TMU, MET, PLT) are low capacity: 500 m, as the UN metadata lists trams
with buses (user decision, 2026-12-19). Rail (RLY, RSE, RPL) stays high capacity: 1000 m."""
import pandas as pd
import pytest

import SDG_eng_wales as sdg
from time_table import time_table_utils as ttu

CONFIG = {"low_cap_buffer": 500, "high_cap_buffer": 1000}


def _stop(stop_type):
    return pd.DataFrame([{"ATCOCode": "X1", "NaptanCode": "x", "CommonName": "S", "Easting": 1000.0,
                          "Northing": 1000.0, "StopType": stop_type, "Status": "active"}])


@pytest.mark.parametrize("stop_type", ["TMU", "MET", "PLT"])
def test_tram_metro_light_rail_are_low_capacity(stop_type):
    assert ttu.add_stop_capacity_type(_stop(stop_type))["capacity_type"].tolist() == ["low"]


@pytest.mark.parametrize("stop_type", ["RLY", "RSE", "RPL"])
def test_rail_stays_high_capacity(stop_type):
    assert ttu.add_stop_capacity_type(_stop(stop_type))["capacity_type"].tolist() == ["high"]


@pytest.mark.parametrize("stop_type,metres", [("TMU", 500.0), ("MET", 500.0), ("PLT", 500.0),
                                              ("RLY", 1000.0), ("BCT", 500.0)])
def test_buffer_distance_follows_capacity(stop_type, metres):
    _, distance = sdg._stop_points(_stop(stop_type), CONFIG)
    assert distance.tolist() == [metres]
