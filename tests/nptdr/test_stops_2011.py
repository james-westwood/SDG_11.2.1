"""TASK-28: 2011 stop list from the NPTDR NaPTAN CSV zip (TDD red step).

API assumed (src/nptdr/stops_2011.py, imported flat as `from nptdr import stops_2011`; src/nptdr
is a namespace package so no __init__.py is needed):

    build_stops_2011(zip_path) -> DataFrame [ATCOCode, NaptanCode, CommonName, Easting, Northing,
        StopType, Status] with the dtypes of data/stops/Stops.feather.
    build_stops_2011.last_report -> dict set by each successful call, keys 'rows_read',
        'dropped_missing_coordinates', 'rows_kept'. A WARNING with the dropped count is logged.
    write_stops_2011(zip_path, out_path) -> DataFrame, writes the feather, creates the folder.
    scripts/build_nptdr_stops_2011.py main(argv=None) with --zip and --out.
ValueError: member Stops.csv missing; zero rows after filtering; non-numeric coordinates in more
than 0.5 % of rows; duplicate ATCOCode after filtering.
"""
from __future__ import annotations

import importlib.util
import io
import logging
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from nptdr import stops_2011
import time_table.time_table_utils as ttu

REPO_ROOT = Path(__file__).resolve().parents[2]

COLUMNS = ["ATCOCode", "GridType", "Easting", "Northing", "Lon", "Lat", "CommonName", "Identifier",
           "Direction", "Street", "Landmark", "NatGazID", "NatGazLocality", "ParentLocality",
           "GrandParentLocality", "Town", "Suburb", "StopType", "BusStopType",
           "BusRegistrationStatus", "RecordStatus", "Notes", "LocalityCentre", "SMSNumber",
           "LastChanged"]
OUT_COLUMNS = ["ATCOCode", "NaptanCode", "CommonName", "Easting", "Northing", "StopType", "Status"]
ALL_TYPES = ["AIR", "BCE", "BCQ", "BCS", "BCT", "BST", "FBT", "FER", "FTD", "GAT", "MET", "PLT",
             "RLY", "RPL", "RSE", "STR", "TMU", "TXR", "GBM", "GPBS", "RSD", "LCB", "LPL", "LSE"]


def _kept_types() -> set[str]:
    """Types the 2026 build keeps: whatever time_table_utils.filter_stops lets through."""
    df = pd.DataFrame({"StopType": ALL_TYPES, "Status": "active"})
    kept = set(ttu.filter_stops(df)["StopType"])
    assert kept, "filter_stops kept nothing"
    return kept


def _row(atco, stype="BCT", status="ACT", e="451000", n="233000", sms="12345678", name="Main St"):
    r = dict.fromkeys(COLUMNS, "")
    r.update(ATCOCode=atco, Easting=e, Northing=n, CommonName=name, StopType=stype,
             RecordStatus=status, SMSNumber=sms, GridType="U")
    return r


def _zip(path: Path, rows, member="Stops.csv") -> Path:
    buf = io.StringIO()
    pd.DataFrame(rows, columns=COLUMNS).to_csv(buf, index=False)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(member, buf.getvalue())
    return path


def test_output_columns_and_dtypes_match_2026_schema(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("0100BRP90310"), _row("9100BRST", "RLY")])
    df = stops_2011.build_stops_2011(z)
    assert list(df.columns) == OUT_COLUMNS
    text = pd.Series([], dtype=str).dtype
    for c in ["ATCOCode", "NaptanCode", "CommonName"]:
        assert df[c].dtype == text, c
    assert df["Easting"].dtype == "int32" and df["Northing"].dtype == "int32"
    assert isinstance(df["StopType"].dtype, pd.CategoricalDtype)
    assert isinstance(df["Status"].dtype, pd.CategoricalDtype)


def test_leading_zeros_in_atcocode_and_naptancode_kept(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("0100BRP90310", sms="00123456")])
    df = stops_2011.build_stops_2011(z)
    assert df["ATCOCode"].tolist() == ["0100BRP90310"]
    assert df["NaptanCode"].tolist() == ["00123456"]


def test_values_carried_over_and_ints(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("0100A", e="451234", n="233567", name="High St", sms="bristol1")])
    df = stops_2011.build_stops_2011(z)
    r = df.iloc[0]
    assert (r["Easting"], r["Northing"], r["CommonName"], r["NaptanCode"]) == (451234, 233567, "High St", "bristol1")


def test_status_mapping(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("A1", status="ACT"), _row("A2", status="DEL"),
                                  _row("A3", status="PEN")])
    df = stops_2011.build_stops_2011(z).set_index("ATCOCode")
    assert df.loc["A1", "Status"] == "active"
    assert df.loc["A2", "Status"] == "inactive"
    assert df.loc["A3", "Status"] == "pending"
    assert set(df["Status"].astype(str)) <= {"active", "inactive", "pending"}


def test_type_filter_matches_2026_build(tmp_path):
    kept = _kept_types()
    assert {"BCT", "RLY", "PLT", "TMU", "MET"} <= kept
    assert not kept & {"AIR", "FER", "FBT", "FTD"}
    rows = [_row(f"X{i:03d}", t) for i, t in enumerate(ALL_TYPES)]
    df = stops_2011.build_stops_2011(_zip(tmp_path / "n.zip", rows))
    assert set(df["StopType"].astype(str)) == kept
    assert len(df) == len(kept)


def test_inactive_stops_are_kept_in_the_frame(tmp_path):
    # the status filter happens later (filter_stops); the build keeps DEL rows as 'inactive'
    z = _zip(tmp_path / "n.zip", [_row("A1", status="DEL")])
    assert stops_2011.build_stops_2011(z)["Status"].tolist() == ["inactive"]


def test_rows_without_coordinates_dropped_counted_and_warned(tmp_path, caplog):
    rows = [_row(f"S{i:04d}") for i in range(300)]
    rows[5]["Easting"] = ""
    rows[6]["Northing"] = ""
    z = _zip(tmp_path / "n.zip", rows)
    with caplog.at_level(logging.WARNING):
        df = stops_2011.build_stops_2011(z)
    assert len(df) == 298
    assert "S0005" not in set(df["ATCOCode"]) and "S0006" not in set(df["ATCOCode"])
    rep = stops_2011.build_stops_2011.last_report
    assert rep["rows_read"] == 300
    assert rep["dropped_missing_coordinates"] == 2
    assert rep["rows_kept"] == 298
    assert any(r.levelno >= logging.WARNING and "2" in r.getMessage() for r in caplog.records)


def test_few_non_numeric_coordinates_are_dropped_not_fatal(tmp_path):
    rows = [_row(f"S{i:04d}") for i in range(300)]
    rows[0]["Easting"] = "abc"  # 1/300 = 0.33 % < 0.5 %
    df = stops_2011.build_stops_2011(_zip(tmp_path / "n.zip", rows))
    assert len(df) == 299
    assert stops_2011.build_stops_2011.last_report["dropped_missing_coordinates"] == 1


def test_non_numeric_coordinates_over_half_a_percent_raise(tmp_path):
    rows = [_row(f"S{i:04d}") for i in range(300)]
    for i in (0, 1):  # 2/300 = 0.67 % > 0.5 %
        rows[i]["Northing"] = "n/a"
    with pytest.raises(ValueError, match="(?i)numeric|coordinate"):
        stops_2011.build_stops_2011(_zip(tmp_path / "n.zip", rows))


def test_missing_member_raises(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("A1")], member="Other.csv")
    with pytest.raises(ValueError, match="Stops.csv"):
        stops_2011.build_stops_2011(z)


def test_zero_rows_after_filtering_raises(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("A1", "AIR"), _row("A2", "FER")])
    with pytest.raises(ValueError, match="(?i)no rows|zero|empty"):
        stops_2011.build_stops_2011(z)


def test_duplicate_atcocode_raises_and_names_it(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("DUP1"), _row("DUP1", e="451001"), _row("OK")])
    with pytest.raises(ValueError, match="DUP1"):
        stops_2011.build_stops_2011(z)


def test_duplicate_only_among_filtered_out_types_is_fine(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("DUP1", "AIR"), _row("DUP1", "AIR"), _row("OK")])
    assert stops_2011.build_stops_2011(z)["ATCOCode"].tolist() == ["OK"]


def test_write_stops_2011_writes_feather_and_creates_folder(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("0100A"), _row("9100B", "RLY", "PEN")])
    out = tmp_path / "new" / "dir" / "Stops.feather"
    df = stops_2011.write_stops_2011(z, out)
    back = pd.read_feather(out)
    pd.testing.assert_frame_equal(back.reset_index(drop=True), df.reset_index(drop=True))
    assert list(back.columns) == OUT_COLUMNS
    assert back["Easting"].dtype == "int32"


def _script():
    spec = importlib.util.spec_from_file_location(
        "build_nptdr_stops_2011", REPO_ROOT / "scripts" / "build_nptdr_stops_2011.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_script_main_builds_feather(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("0100A"), _row("9100B", "RLY")])
    out = tmp_path / "o" / "Stops.feather"
    _script().main(["--zip", str(z), "--out", str(out)])
    assert pd.read_feather(out)["ATCOCode"].tolist() == ["0100A", "9100B"]


def test_script_main_propagates_guard_errors(tmp_path):
    z = _zip(tmp_path / "n.zip", [_row("A1")], member="Other.csv")
    with pytest.raises(ValueError):
        _script().main(["--zip", str(z), "--out", str(tmp_path / "o.feather")])
    assert not (tmp_path / "o.feather").exists()


def test_script_defaults():
    src = (REPO_ROOT / "scripts" / "build_nptdr_stops_2011.py").read_text()
    assert "data/nptdr_2011/extracted/October-2011/Single Zips/NaPTANcsv.zip" in src.replace("\\", "/") \
        or "NaPTANcsv.zip" in src
    assert "Stops.feather" in src
