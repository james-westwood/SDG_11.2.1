"""TASK-30: main() under input_vintage 2011 (synthetic, runs in tmp_path)."""
import importlib.util
import runpy
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src"


def _load_main():
    spec = importlib.util.spec_from_file_location("main_vintage_under_test", SRC / "main.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _setup(monkeypatch, tmp_path, vintage_value, make_files):
    monkeypatch.setattr(runpy, "run_module", lambda *a, **k: pytest.fail("runpy used"))
    mod = _load_main()
    calls = []
    cfg = {"countries": ["eng_wales"], "run_timetables": True, "input_vintage": vintage_value,
           "data_output": "./data/data_output",
           "eng_wales_preprocessed_output": "./data/eng_wales_preprocessed",
           "bus_in_dir": "data/england_bus_timetable/",
           "train_in_dir": "data/england_train_timetable/",
           "timetable_date": "2011-10-05", "ni_rail_timetable_date": "2026-12-09"}
    monkeypatch.chdir(tmp_path)
    if make_files:
        d = tmp_path / "data" / "nptdr_2011"
        d.mkdir(parents=True)
        for n in ("bus", "train"):
            (d / f"{n}_highly_serviced_stops.feather").write_bytes(b"x")
        (d / "stops").mkdir()
        (d / "stops" / "Stops.feather").write_bytes(b"x")
    monkeypatch.setattr(mod, "load_config", lambda: dict(cfg))
    monkeypatch.setattr(mod, "check_data", lambda: [])
    for name in ("run_timetables", "run_pop_estimates", "run_ew_pre_process", "run_uk_table",
                 "run_sdg_format"):
        monkeypatch.setattr(mod, name, (lambda n: lambda *a, **k: calls.append(n))(name))
    monkeypatch.setattr(mod, "run_country", lambda n, las: calls.append(("country", n)))
    return mod, calls


def test_2011_skips_timetable_stages_when_files_exist(monkeypatch, tmp_path):
    mod, calls = _setup(monkeypatch, tmp_path, "2011", True)
    assert mod.main([]) == 0
    assert "run_timetables" not in calls
    assert ("country", "eng_wales") in calls


def test_2011_missing_nptdr_files_raises_clear_error(monkeypatch, tmp_path):
    mod, calls = _setup(monkeypatch, tmp_path, "2011", False)
    with pytest.raises((FileNotFoundError, RuntimeError, SystemExit)) as ei:
        mod.main([])
    assert "nptdr_2011" in str(ei.value) or "nptdr_2011" in repr(ei.value)
    assert "run_timetables" not in calls and ("country", "eng_wales") not in calls


def test_2011_uk_table_written_to_2011_dir_not_current(monkeypatch, tmp_path, capsys):
    mod, calls = _setup(monkeypatch, tmp_path, "2011", True)
    mod.main([])
    out = capsys.readouterr().out
    assert "data_output_2011" in out
    assert "data/data_output/SDG_11.2.1_UK_2011.csv" not in out


def test_current_vintage_main_paths_unchanged(monkeypatch, tmp_path, capsys):
    mod, calls = _setup(monkeypatch, tmp_path, "current", False)
    mod.main([])
    out = capsys.readouterr().out
    assert "data/data_output/SDG_11.2.1_UK_2011.csv" in out.replace("\\", "/")
    assert "run_timetables" in calls
