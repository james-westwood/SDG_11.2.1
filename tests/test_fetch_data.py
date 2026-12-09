"""Unit tests for scripts/fetch_data.py. No network: every HTTP call is faked or forbidden."""

from __future__ import annotations

import importlib.util
import io
import os
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
import requests

REPO_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT = REPO_ROOT / "scripts" / "fetch_data.py"

_spec = importlib.util.spec_from_file_location("fetch_data", _SCRIPT)
fetch_data = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fetch_data)


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fail loudly if any test reaches requests without patching it first."""

    def _forbidden(*args, **kwargs):
        raise AssertionError(f"network access attempted in test: args={args!r} kwargs={kwargs!r}")

    monkeypatch.setattr(requests, "get", _forbidden)
    monkeypatch.setattr(requests, "request", _forbidden)
    monkeypatch.setattr(requests.Session, "request", _forbidden)


class _Resp(SimpleNamespace):
    """Minimal stand-in for requests.Response used by the fetch code."""

    def json(self):
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error", response=self)


# ---------------------------------------------------------------------------
# (a) _arcgis_features paging
# ---------------------------------------------------------------------------
def test_arcgis_features_pages_by_max_record_count_and_returns_all_five(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    url = "https://example.invalid/FeatureServer/0"
    pages = {
        0: [{"attributes": {"OBJECTID": 1}}, {"attributes": {"OBJECTID": 2}}],
        2: [{"attributes": {"OBJECTID": 3}}, {"attributes": {"OBJECTID": 4}}],
        4: [{"attributes": {"OBJECTID": 5}}],
    }
    query_params: list[dict] = []

    def fake_get(u, **kw):
        if u == url:
            # layer metadata: server allows 2 records per request
            return _Resp(status_code=200, _json={"maxRecordCount": 2, "fields": []})
        assert u == f"{url}/query"
        params = kw["params"]
        query_params.append(params)
        # Guard: a broken paging loop must fail, not spin forever.
        assert len(query_params) <= 10, "paging did not terminate"
        return _Resp(status_code=200,
                     _json={"features": pages.get(params["resultOffset"], [])})

    monkeypatch.setattr(fetch_data, "_get", fake_get)

    feats = fetch_data._arcgis_features(url, geometry=False)

    assert [f["attributes"]["OBJECTID"] for f in feats] == [1, 2, 3, 4, 5]
    assert len(feats) == 5
    assert [p["resultOffset"] for p in query_params] == [0, 2, 4]
    assert all(p["resultRecordCount"] == 2 for p in query_params)


def test_arcgis_features_stops_after_short_page_without_extra_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Edge: a single short page ends paging; no second query is made."""
    url = "https://example.invalid/FeatureServer/0"
    calls: list[int] = []

    def fake_get(u, **kw):
        if u == url:
            return _Resp(status_code=200, _json={"maxRecordCount": 2})
        calls.append(kw["params"]["resultOffset"])
        assert len(calls) <= 10, "paging did not terminate"
        return _Resp(status_code=200, _json={"features": [{"attributes": {"OBJECTID": 1}}]})

    monkeypatch.setattr(fetch_data, "_get", fake_get)

    feats = fetch_data._arcgis_features(url, geometry=False)

    assert len(feats) == 1
    assert calls == [0]


# ---------------------------------------------------------------------------
# (b) _get retries on HTTP 429
# ---------------------------------------------------------------------------
def test_get_retries_after_429_and_returns_the_200_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    responses = [
        _Resp(status_code=429, _json=None),
        _Resp(status_code=200, _json={"ok": True}),
    ]
    requested: list[str] = []
    sleeps: list[float] = []

    def fake_requests_get(url, **kw):
        requested.append(url)
        return responses.pop(0)

    monkeypatch.setattr(requests, "get", fake_requests_get)
    monkeypatch.setattr(fetch_data.time, "sleep", lambda s: sleeps.append(s))

    r = fetch_data._get("https://example.invalid/thing")

    assert r is not None and r.status_code == 200
    assert r.json() == {"ok": True}
    assert len(requested) == 2, "expected exactly one retry after the 429"
    assert len(sleeps) == 1 and sleeps[0] > 0, "expected one back-off sleep before retrying"


def test_get_gives_up_after_six_429s_and_raises(monkeypatch: pytest.MonkeyPatch) -> None:
    """Edge: persistent 429 is not retried forever; the final response is raised."""
    requested: list[str] = []
    sleeps: list[float] = []

    def fake_requests_get(url, **kw):
        requested.append(url)
        return _Resp(status_code=429, _json=None)

    monkeypatch.setattr(requests, "get", fake_requests_get)
    monkeypatch.setattr(fetch_data.time, "sleep", lambda s: sleeps.append(s))

    with pytest.raises(requests.HTTPError, match="429"):
        fetch_data._get("https://example.invalid/thing")
    assert len(requested) == 6
    assert len(sleeps) == 6


# ---------------------------------------------------------------------------
# (c) fetch_pop zip extraction
# ---------------------------------------------------------------------------
_SLUG = "north-east-slug"
_PAGE_URL = fetch_data._ONS_DS + _SLUG
_ZIP_LINK = "/file?uri=/peoplepopulationandcommunity/mid2002tomid2012_north_east.zip"


def _make_zip(members: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in members.items():
            z.writestr(name, data)
    return buf.getvalue()


def test_fetch_pop_writes_only_spreadsheets_and_leaves_existing_file_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    monkeypatch.setattr(fetch_data, "POP_REGIONS", {"North East": _SLUG})
    monkeypatch.setattr(fetch_data.time, "sleep", lambda s: None)

    zip_bytes = _make_zip({
        "NE_mid2002_2012.xls": b"REPLACEMENT",   # already on disk: must be skipped
        "NE_mid2002_2012_b.xlsx": b"NEW-XLSX",
        "UPPER.XLS": b"NEW-UPPER",
        "readme.txt": b"not a spreadsheet",
        "table.csv": b"a,b\n1,2\n",
        "notes.pdf": b"%PDF",
    })

    def fake_get(url, **kw):
        if url == _PAGE_URL:
            return _Resp(status_code=200,
                         text=f'<html><a href="{_ZIP_LINK}">download</a></html>')
        if url == "https://www.ons.gov.uk" + _ZIP_LINK:
            return _Resp(status_code=200, content=zip_bytes)
        raise AssertionError(f"unexpected URL in test: {url}")

    monkeypatch.setattr(fetch_data, "_get", fake_get)

    out_dir = tmp_path / fetch_data.POP_DIR
    out_dir.mkdir(parents=True)
    existing = out_dir / "NE_mid2002_2012.xls"
    existing.write_bytes(b"ORIGINAL")
    fixed_ns = 1_600_000_000_000_000_000
    os.utime(existing, ns=(fixed_ns, fixed_ns))
    mtime_before = existing.stat().st_mtime_ns

    fetch_data.fetch_pop()

    written = sorted(p.name for p in out_dir.iterdir())
    assert written == ["NE_mid2002_2012.xls", "NE_mid2002_2012_b.xlsx", "UPPER.XLS"]
    assert existing.read_bytes() == b"ORIGINAL"
    assert existing.stat().st_mtime_ns == mtime_before
    assert (out_dir / "NE_mid2002_2012_b.xlsx").read_bytes() == b"NEW-XLSX"
    assert (out_dir / "UPPER.XLS").read_bytes() == b"NEW-UPPER"


# ---------------------------------------------------------------------------
# (d) report() ok / MISS
# ---------------------------------------------------------------------------
def _status_lines(out: str) -> dict[str, str]:
    """Map each path printed by report() to its status token ('ok' or 'MISS')."""
    result: dict[str, str] = {}
    for line in out.splitlines():
        tokens = line.split()
        if len(tokens) == 2 and tokens[0] in ("ok", "MISS"):
            result[tokens[1]] = tokens[0]
    return result


def test_report_prints_ok_for_present_path_and_MISS_for_missing_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    present = "data/RUC11_OA11_EW.csv"
    missing = "data/Output_Areas__December_2011__Boundaries_EW_BGC.csv"
    (tmp_path / present).parent.mkdir(parents=True)
    (tmp_path / present).write_text("x")

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    assert statuses[present] == "ok"
    assert statuses[missing] == "MISS"


def test_report_status_matches_existence_for_every_expected_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    expected = (
        [o for _, o in fetch_data.GIT_FILES]
        + [layer["out"] for layer in fetch_data.GEO_LAYERS]
        + [item["out"] for item in fetch_data.ONS_ZIPS]
    )
    # Create every other expected file so both statuses occur.
    present = set(expected[::2])
    for p in present:
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_bytes(b"x")

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    for p in expected:
        want = "ok" if p in present else "MISS"
        assert statuses.get(p) == want, p


@pytest.mark.parametrize("n_files, expected_status", [(3, "MISS"), (10, "ok")])
def test_report_population_dir_is_ok_only_with_all_regions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
    n_files: int, expected_status: str,
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    pop_dir = tmp_path / fetch_data.POP_DIR
    pop_dir.mkdir(parents=True)
    for i in range(n_files):
        (pop_dir / f"region_{i}.xls").write_bytes(b"x")

    fetch_data.report()
    out = capsys.readouterr().out

    line = next(l for l in out.splitlines() if fetch_data.POP_DIR in l)
    assert line.split()[0] == expected_status
    assert f"({n_files} of {len(fetch_data.POP_REGIONS)} regions)" in line
