"""TASK-29: join coverage reporting for the 2011 builders, synthetic data only."""
import datetime as dt

import pytest

import join_coverage as jc
from nptdr.highly_serviced_2011 import build_bus_highly_serviced, build_rail_highly_serviced

from .cif_builders import hourly, qb
from .test_highly_serviced_2011 import rail_lines, stops_df, write_zip

WED = dt.date(2011, 10, 5)


def test_join_names_registered():
    assert "nptdr_bus_locations_to_stops" in jc.JOIN_NAMES
    assert "nptdr_rail_locations_to_qb" in jc.JOIN_NAMES


def test_bus_join_recorded_over_all_locations_with_departures(tmp_path):
    lines = hourly("0100BRP90001", range(6, 20)) + hourly("0100BRP90002", range(8, 10))
    z = write_zip(tmp_path / "bus.zip", lines)
    stops = stops_df([("0100BRP90001", "a", "A", 1, 2, "BCT", "active")])
    reports = []
    build_bus_highly_serviced(z, stops, WED, reports=reports, config={})
    (r,) = reports
    assert r.name == "nptdr_bus_locations_to_stops"
    assert (r.n_left, r.n_matched) == (2, 1)


def test_bus_join_minimum_enforced(tmp_path):
    z = write_zip(tmp_path / "bus.zip", hourly("0100BRP90002", range(6, 20)))
    stops = stops_df([("0100BRP90001", "a", "A", 1, 2, "BCT", "active")])
    reports = []
    with pytest.raises(jc.JoinCoverageError):
        build_bus_highly_serviced(z, stops, WED, reports=reports,
                                  config={"join_coverage": {"nptdr_bus_locations_to_stops": 0.999}})
    assert len(reports) == 1


def test_rail_join_recorded_and_enforced(tmp_path):
    lines = rail_lines("9100ABDARE") + rail_lines("9100NOQB") + [qb("9100ABDARE", "300400", "202800")]
    z = write_zip(tmp_path / "rail.zip", lines)
    reports = []
    build_rail_highly_serviced(z, WED, reports=reports, config={})
    (r,) = reports
    assert r.name == "nptdr_rail_locations_to_qb"
    assert (r.n_left, r.n_matched) == (2, 1)
    with pytest.raises(jc.JoinCoverageError):
        build_rail_highly_serviced(z, WED, reports=[], config={"join_coverage": {"nptdr_rail_locations_to_qb": 0.99}})
