"""TASK-20: join coverage reporting (unit tests, synthetic data only).

API under test (new module src/join_coverage.py, imported as ``join_coverage``; no import-time IO):

    JOIN_NAMES: tuple[str, ...]
        The eleven join names, exactly:
        bus_stop_times_to_naptan, bus_trips_to_stop_times, rail_mca_to_msn_tiploc,
        rail_msn_to_station_locations, rail_station_to_naptan, stops_to_oa_buffers,
        oa_to_population, oa_to_centroids, oa_to_ruc, oa_to_disability, oa_to_la_lookup.
        config.yaml must have ``join_coverage:`` mapping each of these to a minimum match rate
        (0..1), with a comment documenting each.

    JoinReport (dataclass): name, n_left, n_matched, n_dropped, match_rate, min_rate (None if
        unchecked), examples (list, up to 10 distinct unmatched left keys, order of first
        appearance), n_near_miss (int), near_miss_examples (list, up to 10), breakdown
        (pandas DataFrame or None).

    JoinCoverageError(ValueError): message contains the join name and the match rate; has
        ``.report`` (the JoinReport).

    check_join(left_keys, right_keys, name, min_rate=None) -> JoinReport
        left_keys / right_keys: any iterable or pandas Series. n_left counts left ROWS (duplicates
        count each time, NaN/None count and are unmatched). A left key matches only if it EQUALS a
        right key exactly (no stripping, case folding or zero padding: never silently fixed).
        Unmatched keys whose normalised form (str(k).strip().upper().lstrip("0")) equals a
        normalised right key are "near misses": counted in n_near_miss and listed in
        near_miss_examples, still unmatched. match_rate = n_matched / n_left (1.0 if n_left == 0).
        Raises JoinCoverageError when min_rate is not None and match_rate < min_rate (equal passes).
        Logs the report at INFO (logger name unconstrained), message containing the join name.

    coverage_by_group(left_keys, right_keys, groups, name="") -> DataFrame
        groups aligned with left_keys. Columns group, n_left, n_matched, n_dropped, match_rate;
        one row per group, sorted by group.

    write_reports(reports, path, meta) -> None
        Writes/updates the CSV at ``path`` (creating parent dirs), one row per join. Columns:
        join, n_left, n_matched, n_dropped, match_rate, min_rate, n_near_miss, examples
        (";"-joined), timestamp, input_files, timetable_date. meta is a dict with
        ``timetable_date`` and ``input_files`` (dict join name -> list of paths, or a list used for
        every report; joined with ";"); timestamp is the write time (ISO string), added by the
        function. An existing file is UPSERTED by join name (other joins' rows kept, same join's
        row replaced) so the preprocessing and the calculation steps can each write theirs.
        A report with a breakdown also writes it to ``<path stem>_<join name>_by_group.csv``.
"""
import logging

import pandas as pd
import pytest
import yaml

import join_coverage as jc

EXPECTED_NAMES = {
    "bus_stop_times_to_naptan", "bus_trips_to_stop_times", "rail_mca_to_msn_tiploc",
    "rail_msn_to_station_locations", "rail_station_to_naptan", "stops_to_oa_buffers",
    "oa_to_population", "oa_to_centroids", "oa_to_ruc", "oa_to_disability", "oa_to_la_lookup",
    "ni_bus_stop_locations", "ni_rail_stop_locations",
    "nptdr_bus_locations_to_stops", "nptdr_rail_locations_to_qb",
}


# ---- check_join -------------------------------------------------------------------------------

def test_all_keys_matched():
    r = jc.check_join(["A", "B", "C"], ["C", "B", "A", "X"], "j")
    assert (r.name, r.n_left, r.n_matched, r.n_dropped, r.match_rate) == ("j", 3, 3, 0, 1.0)
    assert r.examples == []
    assert r.n_near_miss == 0
    assert r.min_rate is None


def test_some_unmatched_counts_rate_and_examples():
    r = jc.check_join(["A", "B", "C", "D"], ["A", "B", "X"], "j")
    assert (r.n_left, r.n_matched, r.n_dropped) == (4, 2, 2)
    assert r.match_rate == 0.5
    assert r.examples == ["C", "D"]


def test_duplicate_left_keys_count_as_rows_examples_distinct():
    r = jc.check_join(["A", "A", "B", "B", "B"], ["A"], "j")
    assert (r.n_left, r.n_matched, r.n_dropped) == (5, 2, 3)
    assert r.match_rate == pytest.approx(0.4)
    assert r.examples == ["B"]


def test_examples_capped_at_ten_but_dropped_counts_all():
    left = [f"K{i:02d}" for i in range(30)]
    r = jc.check_join(left, left[:5], "j")
    assert r.n_dropped == 25
    assert r.examples == left[5:15]


def test_nan_and_none_left_keys_are_unmatched():
    r = jc.check_join(pd.Series(["A", None, float("nan")]), ["A"], "j")
    assert (r.n_left, r.n_matched, r.n_dropped) == (3, 1, 2)


def test_accepts_series():
    r = jc.check_join(pd.Series(["A", "B"]), pd.Series(["B"]), "j")
    assert (r.n_matched, r.examples) == (1, ["A"])


def test_empty_left_is_full_rate_and_never_raises():
    r = jc.check_join([], ["A"], "j", min_rate=0.99)
    assert (r.n_left, r.n_dropped, r.match_rate) == (0, 0, 1.0)


def test_below_threshold_raises_naming_join_and_rate():
    with pytest.raises(jc.JoinCoverageError) as exc:
        jc.check_join(["A", "B", "C", "D"], ["A"], "bus_stop_times_to_naptan", min_rate=0.5)
    msg = str(exc.value)
    assert "bus_stop_times_to_naptan" in msg
    assert "0.25" in msg or "25" in msg
    assert exc.value.report.n_dropped == 3
    assert isinstance(exc.value, ValueError)


def test_exactly_at_threshold_passes_and_records_min_rate():
    r = jc.check_join(["A", "B"], ["A"], "j", min_rate=0.5)
    assert r.match_rate == 0.5 and r.min_rate == 0.5


def test_no_threshold_never_raises():
    assert jc.check_join(["A"], ["B"], "j").match_rate == 0.0


def test_logs_report_with_join_name(caplog):
    with caplog.at_level(logging.INFO):
        jc.check_join(["A", "B"], ["A"], "my_join_name")
    assert any("my_join_name" in rec.getMessage() for rec in caplog.records)


@pytest.mark.parametrize("left, right", [
    (["0123", "0456"], ["123", "456"]),          # leading zeros lost on one side
    ([" AB1", "CD2 "], ["AB1", "CD2"]),          # stray whitespace
    (["ab1", "cd2"], ["AB1", "CD2"]),            # case
])
def test_leading_zero_whitespace_case_are_reported_not_fixed(left, right):
    r = jc.check_join(left, right, "j")
    assert r.n_matched == 0 and r.n_dropped == 2
    assert r.n_near_miss == 2
    assert r.near_miss_examples == left


def test_near_miss_counts_only_the_fixable_ones():
    r = jc.check_join(["0123", "ZZZ", "OK"], ["123", "OK"], "j")
    assert (r.n_matched, r.n_dropped) == (1, 2)
    assert r.n_near_miss == 1
    assert r.near_miss_examples == ["0123"]
    assert r.examples == ["0123", "ZZZ"]


# ---- coverage_by_group ------------------------------------------------------------------------

def test_coverage_by_group_per_group_counts():
    left = ["a1", "a2", "a3", "b1", "b2"]
    out = jc.coverage_by_group(left, ["a1", "b1", "b2"], ["A", "A", "A", "B", "B"], name="j")
    assert list(out.columns) == ["group", "n_left", "n_matched", "n_dropped", "match_rate"]
    assert list(out["group"]) == ["A", "B"]
    assert list(out["n_left"]) == [3, 2]
    assert list(out["n_matched"]) == [1, 2]
    assert list(out["n_dropped"]) == [2, 0]
    assert list(out["match_rate"]) == pytest.approx([1 / 3, 1.0])


# ---- write_reports ----------------------------------------------------------------------------

def _two_reports():
    return [jc.check_join(["A", "B", "C"], ["A", "B"], "join_one", min_rate=0.5),
            jc.check_join(["x"], ["x"], "join_two")]


META = {"timetable_date": "2026-12-16",
        "input_files": {"join_one": ["data/a.csv", "data/b.csv"], "join_two": ["data/c.csv"]}}


def test_write_reports_one_row_per_join_with_meta(tmp_path):
    path = tmp_path / "out" / "join_coverage.csv"
    jc.write_reports(_two_reports(), path, META)
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    assert list(df.columns) == ["join", "n_left", "n_matched", "n_dropped", "match_rate",
                                "min_rate", "n_near_miss", "examples", "timestamp",
                                "input_files", "timetable_date"]
    one = df[df["join"] == "join_one"].iloc[0]
    assert (one["n_left"], one["n_matched"], one["n_dropped"]) == ("3", "2", "1")
    assert float(one["match_rate"]) == pytest.approx(2 / 3)
    assert float(one["min_rate"]) == 0.5
    assert one["examples"] == "C"
    assert one["input_files"] == "data/a.csv;data/b.csv"
    assert one["timetable_date"] == "2026-12-16"
    assert one["timestamp"] != ""
    assert len(df) == 2


def test_write_reports_upserts_by_join_name(tmp_path):
    path = tmp_path / "join_coverage.csv"
    jc.write_reports(_two_reports(), path, META)
    jc.write_reports([jc.check_join(["x", "y"], ["x"], "join_two"),
                      jc.check_join(["q"], ["q"], "join_three")], path, META)
    df = pd.read_csv(path)
    assert sorted(df["join"]) == ["join_one", "join_three", "join_two"]
    assert int(df.loc[df["join"] == "join_two", "n_dropped"].iloc[0]) == 1


def test_write_reports_writes_breakdown_file(tmp_path):
    rep = jc.check_join(["a1", "b1"], ["a1"], "bus_x")
    rep.breakdown = jc.coverage_by_group(["a1", "b1"], ["a1"], ["A", "B"], name="bus_x")
    jc.write_reports([rep], tmp_path / "join_coverage.csv", META)
    df = pd.read_csv(tmp_path / "join_coverage_bus_x_by_group.csv")
    assert list(df["group"]) == ["A", "B"]


# ---- config -----------------------------------------------------------------------------------

def test_join_names_constant():
    assert "ni_bus_stop_locations" in jc.JOIN_NAMES
    assert set(jc.JOIN_NAMES) == EXPECTED_NAMES and len(jc.JOIN_NAMES) == 15


def test_config_has_a_rate_for_every_join():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    block = cfg["join_coverage"]
    assert set(block) == EXPECTED_NAMES
    for name, rate in block.items():
        assert isinstance(rate, (int, float)) and 0 <= rate <= 1, name


def test_config_thresholds_are_documented():
    text = open("config.yaml", encoding="utf-8").read()
    section = text.split("join_coverage:", 1)[1]
    lines = [ln for ln in section.splitlines()[1:] if ln.strip()]
    block = []
    for ln in lines:
        if not ln.startswith((" ", "\t")) and not ln.startswith("#"):
            break
        block.append(ln)
    for name in EXPECTED_NAMES:
        assert any(name in ln and "#" in ln for ln in block), f"{name} has no comment"
