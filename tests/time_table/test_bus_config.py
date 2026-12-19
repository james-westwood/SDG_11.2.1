"""The Great Britain bus step can use its own test date (BODS feeds only hold future services)."""
import datetime
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))
from time_table import SDG_bus_timetable as bus  # noqa: E402


def test_bus_date_overrides_timetable_date_and_day():
    cfg = {"timetable_date": "2026-12-16", "timetable_day": "wednesday",
           "bus_timetable_date": "2027-01-14"}
    out = bus._bus_config(cfg)
    assert out["timetable_date"] == "2027-01-14"
    assert out["timetable_day"] == "thursday"
    assert cfg["timetable_date"] == "2026-12-16"  # the input is not changed


def test_bus_date_accepts_a_date_object():
    out = bus._bus_config({"timetable_date": "2026-12-16", "bus_timetable_date": datetime.date(2027, 1, 13)})
    assert out["timetable_date"] == "2027-01-13"
    assert out["timetable_day"] == "wednesday"


@pytest.mark.parametrize("value", [None, "", 0])
def test_no_bus_date_leaves_config_alone(value):
    cfg = {"timetable_date": "2026-12-16", "timetable_day": "wednesday", "bus_timetable_date": value}
    assert bus._bus_config(cfg) is cfg


def test_real_config_bus_date_is_a_wednesday():
    import yaml
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    out = bus._bus_config(cfg)
    assert out["timetable_day"] == "wednesday"
