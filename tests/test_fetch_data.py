"""Unit tests for scripts/fetch_data.py. No network: every HTTP call is faked or forbidden."""

from __future__ import annotations

import importlib.util
import io
import os
import re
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
    """Map each path printed by report() to its status token ('ok' or 'MISS').

    A status line is "  <ok|MISS> <path>"; the path is everything after the status token,
    so paths containing spaces (e.g. "COUNCIL AREA 2011 LOOKUP.csv") are kept whole.
    """
    result: dict[str, str] = {}
    for line in out.splitlines():
        parts = line.strip().split(maxsplit=1)
        if len(parts) == 2 and parts[0] in ("ok", "MISS"):
            result[parts[1]] = parts[0]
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


# ---------------------------------------------------------------------------
# (e) manual inputs in report() (TASK-09)
#
# API these tests rely on (to be provided by scripts/fetch_data.py):
#
#   MANUAL: list of (label: str, paths: list[str], where: str)
#       paths are repo-relative to fetch_data.REPO. A path may be a glob
#       (e.g. "data/england_train_timetable/RJTTF*MSN.txt"), which is ok when at
#       least one file matches; this stands in for the weekly release name
#       (RJTTF045MSN.txt, RJTTF046MSN.txt, ...) in data_sources.md, so the
#       release number does not need editing each week.
#   report(): prints, after the automatic section, a "[manual]" section with one
#       "  ok   <path>" or "  MISS <path>" line per path in MANUAL, followed by
#       the "where" text. Every path resolves against fetch_data.REPO, so tests
#       point REPO at tmp_path.
#   missing_inputs(): does NOT include manual paths. main.check_data() aborts a
#       run on any entry, and an England & Wales run does not need the Scotland
#       or NI files, so manual inputs are reported but never block the run.
# ---------------------------------------------------------------------------
_DOC_MANUAL_HEADING = "## Manual"
_DOC_NOT_INPUTS_HEADING = "## Not inputs"


def _doc_manual_paths() -> list[str]:
    """Every concrete path in the Manual table of data_sources.md, in document order.

    A cell such as "`...RJTTF*MSN.txt`, `...RJTTF*MCA.txt`" gives two paths: a bare ".mca"-style
    tick reuses the directory and stem of the previous path. "<NNN>" also becomes "*".
    """
    text = (REPO_ROOT / "data_sources.md").read_text(encoding="utf-8")
    section = text.split(_DOC_MANUAL_HEADING, 1)[1].split(_DOC_NOT_INPUTS_HEADING, 1)[0]
    paths: list[str] = []
    for line in section.splitlines():
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        first_cell = line.strip().strip("|").split("|")[0].strip()
        if first_cell == "Path":
            continue
        prev = None
        for tick in re.findall(r"`([^`]+)`", first_cell):
            if not tick.startswith(".") and "/" not in tick:
                continue  # a sheet name such as `Table 1` is not a path
            if tick.startswith("."):
                tick = prev.rsplit(".", 1)[0] + tick
            paths.append(tick)
            prev = tick
    return [p.replace("<NNN>", "*") for p in paths]


def _create_for(root: Path, rel: str) -> None:
    """Create a file that satisfies repo-relative path rel (globs get a sample match)."""
    concrete = rel.replace("*", "467")
    (root / concrete).parent.mkdir(parents=True, exist_ok=True)
    (root / concrete).write_bytes(b"x")


def test_doc_manual_table_parser_finds_all_11_concrete_paths() -> None:
    """Guard on the test helper itself: data_sources.md Manual table has 11 concrete paths.

    The Northern Ireland rows moved to the Automatic table. The Manual table is the RJTTF CIF pair,
    station_locations, the three Scotland census files, the urban-rural file, the NRS centroids,
    the two NRS index files and the NRS time series.
    The sheet name in "(sheet `Table 1`)" is backticked but is not a path and must be skipped.
    The space-containing Scotland path must be kept whole.
    """
    paths = _doc_manual_paths()
    assert len(paths) == 11, paths
    assert "data/england_train_timetable/RJTTF*MSN.txt" in paths
    assert "data/england_train_timetable/RJTTF*MCA.txt" in paths
    assert "data/oa_la_mapping/scotland/2011/indexes/COUNCIL AREA 2011 LOOKUP.csv" in paths
    assert "Table 1" not in paths, paths
    assert not any("ttisf" in p for p in paths), paths


def test_every_manual_entry_in_data_sources_md_appears_in_report_output(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    for doc_path in _doc_manual_paths():
        assert doc_path in statuses, f"report() does not list {doc_path} from data_sources.md"
        assert statuses[doc_path] == "MISS", doc_path  # tmp_path is empty


def test_report_lists_every_path_in_MANUAL_with_ok_or_MISS(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    manual_paths = [p for _label, paths, _where in fetch_data.MANUAL for p in paths]
    assert manual_paths, "MANUAL has no paths"
    for p in manual_paths:
        assert statuses.get(p) == "MISS", f"{p} not reported as MISS in an empty tree"


def test_MANUAL_rail_timetable_uses_weekly_RJTTF_globs_not_ttisf() -> None:
    """The rail timetable comes from the Rail Data Marketplace: weekly RJTTF names, no ttisf."""
    rail = [paths for label, paths, _where in fetch_data.MANUAL if "timetable" in label.lower()]
    assert len(rail) == 1, [label for label, _p, _w in fetch_data.MANUAL]
    assert rail[0] == [
        "data/england_train_timetable/RJTTF*MSN.txt",
        "data/england_train_timetable/RJTTF*MCA.txt",
    ]
    assert not any("ttisf" in p for _label, paths, _w in fetch_data.MANUAL for p in paths)


def test_MANUAL_entries_are_label_list_of_paths_where_triples() -> None:
    """Each MANUAL entry carries a list of concrete paths, not one combined string."""
    assert fetch_data.MANUAL, "MANUAL is empty"
    for entry in fetch_data.MANUAL:
        assert len(entry) == 3, entry
        label, paths, where = entry
        assert isinstance(label, str) and label.strip()
        assert isinstance(paths, list) and paths, entry
        assert all(isinstance(p, str) and p and "," not in p for p in paths), paths
        assert isinstance(where, str) and where.strip()


def test_report_marks_present_manual_file_ok_and_absent_one_MISS(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    present = "data/KS101SC.csv"
    absent = "data/QS103_scotland_age.csv"
    (tmp_path / present).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / present).write_text("OA,count\n")

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    assert statuses[present] == "ok"
    assert statuses[absent] == "MISS"


def test_report_marks_every_manual_path_ok_when_all_are_present(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    doc_paths = _doc_manual_paths()
    for p in doc_paths:
        _create_for(tmp_path, p)

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    for p in doc_paths:
        assert statuses.get(p) == "ok", p


def test_report_glob_entry_is_ok_for_matching_file_and_MISS_for_its_sibling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Edge: RJTTF*MSN.txt is present for one week, the matching RJTTF*MCA.txt is not."""
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    _create_for(tmp_path, "data/england_train_timetable/RJTTF*MSN.txt")

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    assert statuses["data/england_train_timetable/RJTTF*MSN.txt"] == "ok"
    assert statuses["data/england_train_timetable/RJTTF*MCA.txt"] == "MISS"


def test_report_rail_glob_is_ok_for_any_weekly_release_number(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Edge: the glob is not pinned to release 467; a different week's files also count as ok."""
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    (tmp_path / "data/england_train_timetable").mkdir(parents=True)
    (tmp_path / "data/england_train_timetable/RJTTF045MSN.txt").write_bytes(b"x")
    (tmp_path / "data/england_train_timetable/RJTTF045MCA.txt").write_bytes(b"x")

    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)

    assert statuses["data/england_train_timetable/RJTTF*MSN.txt"] == "ok"
    assert statuses["data/england_train_timetable/RJTTF*MCA.txt"] == "ok"


def test_missing_inputs_excludes_manual_paths_when_they_are_absent(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Decision: manual inputs never appear in missing_inputs(), so check_data() does not abort."""
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)

    missing = fetch_data.missing_inputs()

    # station_locations.csv is in the Manual table of data_sources.md but is built by the
    # automatic "stations" step, so it is legitimately an automatic input.
    manual_only = [p for p in _doc_manual_paths() if p != fetch_data.STATION_LOCATIONS]
    assert len(manual_only) == 10
    for p in manual_only:
        assert p not in missing, p


def test_missing_inputs_is_empty_for_an_England_and_Wales_only_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression guard: with every automatic input present and no manual files, nothing blocks."""
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    for p in fetch_data._expected_paths():
        (tmp_path / p).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / p).write_bytes(b"x")
    pop_dir = tmp_path / fetch_data.POP_DIR
    pop_dir.mkdir(parents=True, exist_ok=True)
    for i in range(len(fetch_data.POP_REGIONS)):
        (pop_dir / f"region_{i}.xls").write_bytes(b"x")

    assert fetch_data.missing_inputs() == []


# ---------------------------------------------------------------------------
# TASK-11: Northern Ireland inputs are automatic downloads
#
# API assumed:
#   fetch_data.NI_DOWNLOADS: list of dicts {"name", "url", "out"}; "out" is repo-relative. The
#       SA2011 shapefile entry (url ends SA2011_Esri_Shapefile_0.zip) is a zip: every member is
#       extracted beside "out" (the .shp path).
#   fetch_data.fetch_ni(): downloads each entry through fetch_data._get, skipping files already
#       on disk; wired into main as --only step "ni" (default list includes it).
#   _expected_paths() / missing_inputs() / report() include every NI "out".
# ---------------------------------------------------------------------------
_NI_URLS = {
    "https://www.nisra.gov.uk/system/files/statistics/census-2011-ks101ni.xlsx",
    "https://www.nisra.gov.uk/system/files/statistics/census-2011-qs103ni.xlsx",
    "https://www.nisra.gov.uk/system/files/statistics/census-2011-qs303ni.xlsx",
    "https://www.nisra.gov.uk/system/files/statistics/SAPE20-SA-Totals.xlsx",
    "https://www.nisra.gov.uk/files/nisra/publications/11DC_Lookup_1_0.xls",
    "https://www.nisra.gov.uk/files/nisra/publications/Look-up%20Tables_0.xlsx",
    "https://www.nisra.gov.uk/files/nisra/publications/SA2011_Esri_Shapefile_0.zip",
    "https://admin.opendatani.gov.uk/dataset/495c6964-e8d2-4bf1-9942-8d950b3a0ceb/resource/"
    "fe217aa6-b015-4a2e-99e3-a8e7230b707a/download/translink-bus-stop-list.csv",
    "https://admin.opendatani.gov.uk/dataset/76fb7478-cc19-4254-af3c-b269596bc711/resource/"
    "30592a73-9641-4ce0-b5b7-db2b0f14bac2/download/translink-stationsni.csv",
}
_NI_SHP_ZIP = "SA2011_Esri_Shapefile_0.zip"


def test_ni_downloads_list_has_every_url_from_the_input_note() -> None:
    assert {d["url"] for d in fetch_data.NI_DOWNLOADS} == _NI_URLS
    assert len({d["out"] for d in fetch_data.NI_DOWNLOADS}) == len(fetch_data.NI_DOWNLOADS)


def test_ni_download_outputs_match_the_paths_the_config_reads() -> None:
    import yaml
    cfg = yaml.safe_load((REPO_ROOT / "config.yaml").read_text(encoding="utf-8"))["inputs"]
    outs = {d["url"].rsplit("/", 1)[-1]: d["out"] for d in fetch_data.NI_DOWNLOADS}
    want = {"census-2011-ks101ni.xlsx": "ni_usual_pop", "census-2011-qs103ni.xlsx": "ni_age",
            "census-2011-qs303ni.xlsx": "ni_disability",
            "SAPE20-SA-Totals.xlsx": "ni_population_estimates",
            "11DC_Lookup_1_0.xls": "ni_sa_to_lgd"}  # ni_oa_to_sa is unused, not required
    for fname, key in want.items():
        assert outs[fname] == cfg[key]["path"], (fname, key)
    assert outs["translink-bus-stop-list.csv"] == "data/stops/NI/bus_stops_ni.csv"
    assert outs["translink-stationsni.csv"].startswith("data/stops/NI/")


def test_ni_inputs_are_not_manual_any_more() -> None:
    manual = {p for _l, paths, _w in fetch_data.MANUAL for p in paths}
    assert not manual & {d["out"] for d in fetch_data.NI_DOWNLOADS}
    assert not any("/NI/" in p or "ni.csv" in p.lower() or "qs103ni" in p for p in manual)


def test_ni_outputs_are_reported_and_missing_in_an_empty_tree(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    missing = fetch_data.missing_inputs()
    fetch_data.report()
    statuses = _status_lines(capsys.readouterr().out)
    for d in fetch_data.NI_DOWNLOADS:
        assert d["out"] in missing, d["out"]
        assert statuses.get(d["out"]) == "MISS", d["out"]


def test_fetch_ni_downloads_each_file_and_leaves_existing_untouched(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    zip_bytes = _make_zip({"SA2011.shp": b"SHP", "SA2011.dbf": b"DBF", "SA2011.shx": b"SHX",
                           "SA2011.prj": b"PRJ"})
    requested: list[str] = []

    def fake_get(url, **kw):
        requested.append(url)
        if url.endswith(_NI_SHP_ZIP):
            return _Resp(status_code=200, content=zip_bytes)
        return _Resp(status_code=200, content=b"BODY:" + url.rsplit("/", 1)[-1].encode())

    monkeypatch.setattr(fetch_data, "_get", fake_get)

    kept = next(d for d in fetch_data.NI_DOWNLOADS if d["url"].endswith("census-2011-ks101ni.xlsx"))
    existing = tmp_path / kept["out"]
    existing.parent.mkdir(parents=True)
    existing.write_bytes(b"ORIGINAL")

    fetch_data.fetch_ni()

    assert set(requested) == _NI_URLS - {kept["url"]}
    assert existing.read_bytes() == b"ORIGINAL"
    bus = next(d for d in fetch_data.NI_DOWNLOADS if d["url"].endswith("translink-bus-stop-list.csv"))
    assert (tmp_path / bus["out"]).read_bytes() == b"BODY:translink-bus-stop-list.csv"
    shp = next(d for d in fetch_data.NI_DOWNLOADS if d["url"].endswith(_NI_SHP_ZIP))
    shp_dir = (tmp_path / shp["out"]).parent
    assert {p.suffix for p in shp_dir.iterdir()} >= {".shp", ".dbf", ".shx", ".prj"}
    assert (tmp_path / shp["out"]).read_bytes() == b"SHP"
    assert fetch_data.missing_inputs() == [p for p in fetch_data.missing_inputs()
                                           if not p.startswith("data/stops/NI")
                                           and p not in {d["out"] for d in fetch_data.NI_DOWNLOADS}]


def test_fetch_ni_second_run_makes_no_requests(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(fetch_data, "REPO", tmp_path)
    for d in fetch_data.NI_DOWNLOADS:
        (tmp_path / d["out"]).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / d["out"]).write_bytes(b"x")

    def boom(url, **kw):
        raise AssertionError(f"re-downloaded {url}")

    monkeypatch.setattr(fetch_data, "_get", boom)
    fetch_data.fetch_ni()


def test_main_default_steps_include_ni(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[str] = []
    monkeypatch.setattr(fetch_data, "fetch_git", lambda: calls.append("git"))
    monkeypatch.setattr(fetch_data, "fetch_geo", lambda: calls.append("geo"))
    monkeypatch.setattr(fetch_data, "fetch_pop", lambda: calls.append("pop"))
    monkeypatch.setattr(fetch_data, "fetch_stations_step", lambda: calls.append("stations"))
    monkeypatch.setattr(fetch_data, "fetch_ni", lambda: calls.append("ni"))
    monkeypatch.setattr(fetch_data, "report", lambda: None)
    monkeypatch.setattr("sys.argv", ["fetch_data.py"])
    assert fetch_data.main() == 0
    assert "ni" in calls
