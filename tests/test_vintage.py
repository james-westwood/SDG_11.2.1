"""TASK-30: input_vintage switch (current | 2011). Synthetic only, no real data.

Interface: src/vintage.py with resolve_paths(config) -> dict and apply(config) -> dict.
"""
import copy
import importlib
import os
import sys
from pathlib import Path

import pandas as pd
import pytest
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import vintage  # noqa: E402

BASE = {
    "data_output": "./data/data_output",
    "eng_wales_preprocessed_output": "./data/eng_wales_preprocessed",
    "bus_in_dir": "data/england_bus_timetable/",
    "train_in_dir": "data/england_train_timetable/",
    "timetable_date": "2026-12-09",
    "ni_rail_timetable_date": "2026-12-09",
    "naptan_api": "http://example.invalid",
}


def cfg(v=None):
    c = copy.deepcopy(BASE)
    if v is not None:
        c["input_vintage"] = v
    return c


def P(x):
    return os.path.normpath(str(x))


def test_current_is_default_and_matches_todays_paths():
    for c in (cfg(), cfg("current")):
        r = vintage.resolve_paths(c)
        assert r["vintage_label"] == "current"
        assert P(r["stops"]) == P("data/stops/Stops.feather")
        assert P(r["bus_hss_dir"]) == P("data/england_bus_timetable")
        assert P(r["train_hss_dir"]) == P("data/england_train_timetable")
        assert P(r["bus_hss"]) == P("data/england_bus_timetable/bus_highly_serviced_stops.feather")
        assert P(r["train_hss"]) == P("data/england_train_timetable/train_highly_serviced_stops.feather")
        assert P(r["data_output"]) == P("data/data_output")
        assert P(r["ew_preprocessed_dir"]) == P("data/eng_wales_preprocessed")
        assert [P(p) for p in r["nation_results"]] == [
            P("data/data_output/SDG_11.2.1_results.csv"),
            P("data/data_output/SC_results.csv"),
            P("data/data_output/NI_results.csv")]
        assert P(r["uk_table"]) == P("data/data_output/SDG_11.2.1_UK_2011.csv")
        assert P(r["sdg_format"]) == P("data/data_output/sdg_format/indicator_11-2-1.csv")


def test_2011_paths():
    r = vintage.resolve_paths(cfg("2011"))
    assert r["vintage_label"] == "2011"
    assert P(r["stops"]) == P("data/nptdr_2011/stops/Stops.feather")
    assert P(r["bus_hss_dir"]) == P("data/nptdr_2011")
    assert P(r["train_hss_dir"]) == P("data/nptdr_2011")
    assert P(r["bus_hss"]) == P("data/nptdr_2011/bus_highly_serviced_stops.feather")
    assert P(r["train_hss"]) == P("data/nptdr_2011/train_highly_serviced_stops.feather")
    assert P(r["data_output"]) == P("data/data_output_2011")
    assert P(r["ew_preprocessed_dir"]) == P("data/eng_wales_preprocessed_2011")
    assert [P(p) for p in r["nation_results"]] == [
        P("data/data_output_2011/SDG_11.2.1_results.csv"),
        P("data/data_output_2011/SC_results.csv"),
        P("data/data_output/NI_results.csv")]
    assert P(r["uk_table"]) == P("data/data_output_2011/SDG_11.2.1_UK_2011.csv")
    assert P(r["sdg_format"]) == P("data/data_output_2011/sdg_format/indicator_11-2-1.csv")


@pytest.mark.parametrize("bad", ["2012", "", "CURRENT", None, 2011])
def test_invalid_vintage_raises(bad):
    c = cfg()
    c["input_vintage"] = bad
    with pytest.raises(ValueError):
        vintage.resolve_paths(c)


def test_2011_outputs_never_overwrite_current_outputs():
    cur, new = vintage.resolve_paths(cfg()), vintage.resolve_paths(cfg("2011"))
    for k in ("uk_table", "sdg_format", "data_output", "ew_preprocessed_dir"):
        assert P(cur[k]) != P(new[k])
    assert not set(map(P, cur["nation_results"][:2])) & set(map(P, new["nation_results"]))


def test_ni_result_stays_current_in_2011():
    assert P(vintage.resolve_paths(cfg("2011"))["nation_results"][2]) == P("data/data_output/NI_results.csv")


def test_apply_returns_copy_and_overrides_2011():
    c = cfg("2011")
    before = copy.deepcopy(c)
    out = vintage.apply(c)
    assert c == before and out is not c
    assert P(out["data_output"]) == P("data/data_output_2011")
    assert P(out["eng_wales_preprocessed_output"]) == P("data/eng_wales_preprocessed_2011")
    assert P(out["bus_in_dir"]) == P("data/nptdr_2011")
    assert P(out["train_in_dir"]) == P("data/nptdr_2011")


def test_apply_current_unchanged():
    c = cfg("current")
    out = vintage.apply(c)
    assert out == c and out is not c
    assert vintage.apply(cfg()) == cfg()


def _real_config():
    with open("config.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def test_config_default_vintage_is_current():
    assert _real_config().get("input_vintage", "current") == "current"


def _reload_with(monkeypatch, modname, v):
    real = yaml.load
    def fake(stream, Loader=None):
        d = real(stream, Loader=Loader)
        if isinstance(d, dict) and "data_output" in d:
            d["input_vintage"] = v
        return d
    monkeypatch.setattr(yaml, "load", fake)
    for n in ("SDG_eng_wales", "SDG_scotland"):
        # monkeypatch restores the original module objects at teardown, so no test later sees the 2011 versions
        monkeypatch.delitem(sys.modules, n, raising=False)
    return importlib.import_module(modname)


def test_current_module_defaults_unchanged(monkeypatch):
    ew = _reload_with(monkeypatch, "SDG_eng_wales", "current")
    sc = importlib.import_module("SDG_scotland")
    assert P(ew.DEFAULT_STOPS_PATH) == P("data/stops/Stops.feather")
    assert P(ew.BUS_HSS_PATH) == P("data/england_bus_timetable/bus_highly_serviced_stops.feather")
    assert P(ew.TRAIN_HSS_PATH) == P("data/england_train_timetable/train_highly_serviced_stops.feather")
    assert P(sc.DEFAULT_STOPS_PATH) == P(ew.DEFAULT_STOPS_PATH)


def test_2011_eng_wales_and_scotland_constants(monkeypatch):
    ew = _reload_with(monkeypatch, "SDG_eng_wales", "2011")
    sc = importlib.import_module("SDG_scotland")
    assert P(ew.DEFAULT_STOPS_PATH) == P("data/nptdr_2011/stops/Stops.feather")
    assert P(ew.BUS_HSS_PATH) == P("data/nptdr_2011/bus_highly_serviced_stops.feather")
    assert P(ew.TRAIN_HSS_PATH) == P("data/nptdr_2011/train_highly_serviced_stops.feather")
    assert P(sc.DEFAULT_STOPS_PATH) == P("data/nptdr_2011/stops/Stops.feather")
    assert P(sc.BUS_HSS_PATH) == P(ew.BUS_HSS_PATH)
    assert P(sc.TRAIN_HSS_PATH) == P(ew.TRAIN_HSS_PATH)


@pytest.mark.parametrize("modname,attr,expect_name", [
    ("SDG_eng_wales", "outfile", "SDG_11.2.1_results.csv"),
    ("SDG_scotland", "outfile_sc", "SC_results.csv"),
])
def test_2011_default_output_dir(monkeypatch, tmp_path, modname, attr, expect_name):
    """The argparse --output default must land in data_output_2011."""
    mod = _reload_with(monkeypatch, "SDG_eng_wales", "2011")
    mod = importlib.import_module(modname)
    seen = {}

    class Stop(Exception):
        pass

    def spy(*a, **k):
        seen["args"] = a
        raise Stop
    # Both mains read args.output first; stop at the first IO call.
    for name in ("load_highly_serviced", "get_stops_file", "read_file", "read_feather"):
        pass
    monkeypatch.setattr(pd, "read_feather", spy)
    monkeypatch.setattr(mod.di, "get_stops_file", spy, raising=False)
    import argparse
    parsed = {}
    orig = argparse.ArgumentParser.parse_args
    def grab(self, args=None, namespace=None):
        ns = orig(self, args, namespace)
        parsed["ns"] = ns
        return ns
    monkeypatch.setattr(argparse.ArgumentParser, "parse_args", grab)
    try:
        mod.main([])
    except BaseException:
        pass
    out = P(parsed["ns"].output)
    assert out == P(f"data/data_output_2011/{expect_name}")


def test_pre_process_2011_uses_vintage_stops_feather(monkeypatch, tmp_path):
    from pre_processing import eng_wales_pre_process as pp
    bus_dir = tmp_path / "data" / "nptdr_2011"
    bus_dir.mkdir(parents=True)
    for n in ("bus", "train"):
        (bus_dir / f"{n}_highly_serviced_stops.feather").write_bytes(b"")
    monkeypatch.chdir(tmp_path)
    seen = {}

    class Stop(Exception):
        pass

    def fake_feath(name, d):
        return pd.DataFrame()

    def fake_stops(*a, **k):
        seen["dir"] = k.get("dir", a[1] if len(a) > 1 else None)
        raise Stop

    monkeypatch.setattr(pp.di, "feath_to_df", fake_feath)
    monkeypatch.setattr(pp.di, "get_stops_file", fake_stops)
    c = vintage.apply(cfg("2011"))
    with pytest.raises(Stop):
        pp.load_stops(c)
    assert P(seen["dir"]) == P("data/nptdr_2011/stops")


def test_pre_process_current_uses_data_stops(monkeypatch, tmp_path):
    from pre_processing import eng_wales_pre_process as pp
    for d in ("england_bus_timetable", "england_train_timetable"):
        (tmp_path / "data" / d).mkdir(parents=True)
        (tmp_path / "data" / d / f"{d.split('_')[1]}_highly_serviced_stops.feather").write_bytes(b"")
    monkeypatch.chdir(tmp_path)
    seen = {}

    class Stop(Exception):
        pass

    def fake_stops(*a, **k):
        seen["dir"] = k.get("dir", a[1] if len(a) > 1 else None)
        raise Stop

    monkeypatch.setattr(pp.di, "feath_to_df", lambda n, d: pd.DataFrame())
    monkeypatch.setattr(pp.di, "get_stops_file", fake_stops)
    with pytest.raises(Stop):
        pp.load_stops(vintage.apply(cfg("current")))
    assert P(seen["dir"]) == P("data/stops")


def test_notes_2011_text():
    import data_vintage as dv
    notes = "\n".join(dv.vintage_notes(
        {**cfg("2011"), "timetable_date": "2011-10-05", "ni_rail_timetable_date": "2026-12-09"}, {}))
    assert "NPTDR" in notes
    assert "2011-10-05" in notes
    assert "Northern Ireland" in notes
    assert "December 2026 snapshot" not in notes
    assert dv.CAVEAT not in notes


def test_notes_current_unchanged():
    import data_vintage as dv
    notes = dv.vintage_notes(cfg("current"), {})
    assert notes[0] == dv.CAVEAT
    assert "December 2026 snapshot" in "\n".join(notes)
