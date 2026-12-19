"""scripts/fetch_nptdr_2011.py: unpack only the Single Zips and National Files members (synthetic zip)."""
import importlib.util
import os
import zipfile

import pytest

_spec = importlib.util.spec_from_file_location(
    "fetch_nptdr_2011", os.path.join(os.path.dirname(__file__), "..", "scripts", "fetch_nptdr_2011.py"))
fetch = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fetch)


def _zip(path, names):
    with zipfile.ZipFile(path, "w") as z:
        for n in names:
            z.writestr(n, "x")
    return path


def test_extract_only_wanted_members(tmp_path):
    z = _zip(tmp_path / "s.zip", ["October-2011/Single Zips/NaPTANcsv.zip", "October-2011/National Files/a.zip",
                                  "October-2011/Timetable Data/CIF/x.zip", "__MACOSX/October-2011/Single Zips/._a",
                                  "October-2011/NPTDR_background_2011.pdf"])
    n = fetch.extract(str(z), str(tmp_path / "out"))
    assert n == 2
    assert (tmp_path / "out" / "October-2011" / "Single Zips" / "NaPTANcsv.zip").exists()
    assert not (tmp_path / "out" / "October-2011" / "Timetable Data").exists()


def test_extract_raises_when_nothing_matches(tmp_path):
    z = _zip(tmp_path / "s.zip", ["October-2011/other.txt"])
    with pytest.raises(ValueError, match="no Single Zips"):
        fetch.extract(str(z), str(tmp_path / "out"))


def test_download_skips_when_the_file_is_already_complete(tmp_path):
    dest = tmp_path / "raw" / "o.zip"
    dest.parent.mkdir()
    dest.write_bytes(b"abcd")
    assert fetch.download("http://invalid.invalid/x", str(dest), expected=4) == str(dest)


def test_download_rejects_a_wrong_size(tmp_path, monkeypatch):
    class R:
        def __init__(self): self.d = [b"abc", b""]
        def read(self, n): return self.d.pop(0)
        def __enter__(self): return self
        def __exit__(self, *a): return False
    monkeypatch.setattr(fetch.urllib.request, "urlopen", lambda url: R())
    with pytest.raises(ValueError, match="expected 10"):
        fetch.download("http://x", str(tmp_path / "o.zip"), expected=10)
    assert not (tmp_path / "o.zip").exists()
