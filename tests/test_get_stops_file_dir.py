"""get_stops_file reads Stops.feather from its dir argument (TASK-30)."""
import os
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import data_ingest as di  # noqa: E402


def test_reads_the_feather_in_the_given_dir(tmp_path):
    d = tmp_path / "snapshot"
    d.mkdir()
    pd.DataFrame({"ATCOCode": ["a", "b"]}).to_feather(d / "Stops.feather")
    df = di.get_stops_file("http://example.invalid", str(d))
    assert list(df["ATCOCode"]) == ["a", "b"]


def test_missing_feather_in_other_dir_raises_not_downloads(tmp_path, monkeypatch):
    def no_download(*a, **k):
        raise AssertionError("must not download")
    monkeypatch.setattr(di, "dl_stops_make_df", no_download)
    with pytest.raises(FileNotFoundError):
        di.get_stops_file("http://example.invalid", str(tmp_path / "nope"))


def test_default_dir_still_uses_data_stops(monkeypatch):
    seen = {}
    monkeypatch.setattr(di, "persistent_exists", lambda p: seen.setdefault("p", p) and True)
    monkeypatch.setattr(di, "_get_latest_stop_file_date", lambda d: 99999999)
    monkeypatch.setattr(pd, "read_feather", lambda p: pd.DataFrame())
    di.get_stops_file("http://example.invalid", os.path.join("data", "stops"))
    assert os.path.normpath(seen["p"]) == os.path.normpath(
        os.path.join(os.getcwd(), "data", "stops", "Stops.feather"))
