"""FIX-11 (6): SDG_northern_ireland and data_ingest guards.

    data_ingest.read_ni_usual_pop raises ValueError when a count cell is not numeric (instead of
        coercing to NaN).
    SDG_northern_ireland.load_stops logs (logging, INFO or above, any logger) how many bus rows
        lose their coordinates, the message containing 'coordinate' and the count.
    SDG_northern_ireland.build_ni_df raises (AssertionError or ValueError) when any derived
        disab_not_ltd is negative; exactly zero is fine.
"""
import logging
import re

import pandas as pd
import pytest

import data_ingest as di
import SDG_northern_ireland as sdg
from tests.test_sdg_northern_ireland import _build_inputs, _write_stops


def _usual_csv(tmp_path, cell):
    p = tmp_path / "usual.csv"
    p.write_text("SA Code,All usual residents,Usual residents: Males,Usual residents: Females\n"
                 f"95AA01S1,100,55,45\n95AA01S2,{cell},20,20\n")
    return str(p)


def test_read_ni_usual_pop_numeric_cells_read_as_numbers(tmp_path):
    df = di.read_ni_usual_pop(_usual_csv(tmp_path, "40"))
    assert list(df["All usual residents"]) == [100, 40]


@pytest.mark.parametrize("cell", ["x", "n/a", "12a"])
def test_read_ni_usual_pop_non_numeric_cell_raises(tmp_path, cell):
    with pytest.raises(ValueError):
        di.read_ni_usual_pop(_usual_csv(tmp_path, cell))


def test_load_stops_logs_how_many_bus_rows_lose_coordinates(tmp_path, caplog):
    bus, train = _write_stops(tmp_path, bus_rows=[
        "1,A1,54.5970,-5.9301,1,1,J1,City Hall\n", "2,A2,,,5,5,J2,n\n", "3,A3,,,5,5,J3,n\n",
        "4,A4,,,5,5,J4,n\n", "5,A5,54.6,-5.9,1,1,J5,ok\n"], train_rows=[])
    with caplog.at_level(logging.INFO):
        sdg.load_stops(bus, train)
    hits = [r.getMessage() for r in caplog.records
            if "coordinate" in r.getMessage().lower() and re.search(r"\b3\b", r.getMessage())]
    assert hits, [r.getMessage() for r in caplog.records]


def _with_disability(lot, little):
    usual, ages, disab, lgd, cents, sape = _build_inputs(0)
    disab = disab.copy()
    disab.loc[disab["OA11CD"] == "95AA01S2", ["disab_ltd_lot", "disab_ltd_little"]] = [lot, little]
    return usual, ages, disab, lgd, cents, sape


def test_negative_disab_not_ltd_asserts():
    # S2 has 40 residents; 30 + 20 limited is 50, so the remainder is -10
    with pytest.raises((AssertionError, ValueError)):
        sdg.build_ni_df(*_with_disability(30, 20))


def test_disab_not_ltd_of_exactly_zero_is_allowed():
    out = sdg.build_ni_df(*_with_disability(30, 10)).set_index("OA11CD")
    assert out.loc["95AA01S2", "disab_not_ltd"] == 0
