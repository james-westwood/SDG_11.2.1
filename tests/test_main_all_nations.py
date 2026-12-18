"""FIX-15: main.py runs the three nations, then uk_table, then sdg_format.

Contract assumed of src/main.py (module globals, looked up at call time so tests can patch them):
- ``run_uk_table()`` and ``run_sdg_format()``: stage functions, called with no arguments.
- ``UK_TABLE_PATH`` (Path, data/data_output/SDG_11.2.1_UK_2011.csv): output of the uk_table stage.
- ``SDG_FORMAT_PATH`` (Path, data/data_output/sdg_format/indicator_11-2-1.csv): output of sdg_format.
- ``NATION_RESULT_PATHS`` (list[Path]): the nation result CSVs, inputs of the uk_table stage.
- Staleness (same rule as the other stages): uk_table runs when UK_TABLE_PATH is missing, a nation
  result is newer, (a nation result rewritten during the run counts, as the E&W rebuild rule does);
  sdg_format runs when SDG_FORMAT_PATH is missing, UK_TABLE_PATH is newer, or uk_table ran in
  this run. Both stages run after every run_country call, also with a --countries override.
- main() prints the UK_TABLE_PATH and SDG_FORMAT_PATH to stdout.
No test reads data/: every stage is stubbed and paths point into tmp_path.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import sys

import pytest
import yaml

_TESTS_DIR = str(Path(__file__).resolve().parent)
sys.path.insert(0, _TESTS_DIR)
try:
    import test_main as tm
    from test_main import main_mod, real_runs, _touch, MTIME_BASE, HOUR  # noqa: F401  (fixtures)
finally:
    sys.path.remove(_TESTS_DIR)  # tests/time_table would otherwise shadow the real package

REPO_ROOT = tm.REPO_ROOT
NATIONS = ["eng_wales", "scotland", "northern_ireland"]


def _setup(monkeypatch, mod, tmp_path, caplog, *, config=None, uk=None, fmt=None, nation_mtime=None):
    """Install the stage stubs. uk / fmt are output mtimes (None = missing)."""
    calls = tm._install(monkeypatch, mod, tmp_path, caplog, pop_present=True, ew_present=True,
                        config=config if config is not None else {"countries": NATIONS,
                                                                  "run_timetables": False})

    def spy(name):
        def _stage(*args):
            calls.append((name, args, len(caplog.records)))
        return _stage

    uk_path = tmp_path / "out" / "uk.csv"
    fmt_path = tmp_path / "out" / "sdg_format" / "indicator_11-2-1.csv"
    nations = [tmp_path / "out" / n for n in ("EW.csv", "SC.csv", "NI.csv")]
    monkeypatch.setattr(mod, "UK_TABLE_PATH", uk_path, raising=False)
    monkeypatch.setattr(mod, "SDG_FORMAT_PATH", fmt_path, raising=False)
    monkeypatch.setattr(mod, "NATION_RESULT_PATHS", nations, raising=False)
    monkeypatch.setattr(mod, "run_uk_table", spy("run_uk_table"), raising=False)
    monkeypatch.setattr(mod, "run_sdg_format", spy("run_sdg_format"), raising=False)
    for p in nations:
        if nation_mtime is not None:
            _touch(p, nation_mtime)
    if uk is not None:
        _touch(uk_path, uk)
    if fmt is not None:
        _touch(fmt_path, fmt)
    return calls


def _stages(calls):
    return [f"run_country({a[0]})" if n == "run_country" else n for n, a, _ in calls]


def test_default_config_lists_the_three_nations_in_order() -> None:
    cfg = yaml.safe_load((REPO_ROOT / "config.yaml").read_text(encoding="utf-8"))
    assert cfg["countries"] == NATIONS


def test_config_has_no_stale_ni_is_not_yet_comment() -> None:
    text = (REPO_ROOT / "config.yaml").read_text(encoding="utf-8")
    assert "NI is not yet" not in text


def test_default_run_runs_three_nations_then_uk_table_then_sdg_format(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog)
    assert main_mod.main([]) == 0
    assert _stages(calls)[-5:] == [
        "run_country(eng_wales)", "run_country(scotland)", "run_country(northern_ireland)",
        "run_uk_table", "run_sdg_format",
    ]


def test_uk_table_and_sdg_format_each_run_once_with_no_arguments(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog)
    main_mod.main([])
    assert [a for n, a, _ in calls if n in ("run_uk_table", "run_sdg_format")] == [(), ()]


def test_default_config_via_real_load_config_uses_three_nations(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog)
    monkeypatch.setattr(main_mod, "load_config", tm._load_main().load_config)  # real config.yaml
    main_mod.main([])
    assert [a[0] for a in tm._country_args(calls)] == NATIONS


def test_up_to_date_uk_table_and_sdg_format_are_skipped(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE,
                   uk=MTIME_BASE + HOUR, fmt=MTIME_BASE + 2 * HOUR)
    main_mod.main([])
    assert "run_uk_table" not in _stages(calls)
    assert "run_sdg_format" not in _stages(calls)


def test_missing_uk_table_runs_uk_table_then_sdg_format(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE,
                   fmt=MTIME_BASE + 5 * HOUR)
    main_mod.main([])
    assert _stages(calls)[-2:] == ["run_uk_table", "run_sdg_format"], (
        "sdg_format must rerun when the UK table was rebuilt in this run")


def test_newer_nation_result_reruns_uk_table(main_mod, monkeypatch, tmp_path, caplog) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE + 3 * HOUR,
                   uk=MTIME_BASE, fmt=MTIME_BASE + HOUR)
    main_mod.main([])
    assert "run_uk_table" in _stages(calls)


def test_nation_stubs_that_write_results_make_uk_table_run(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    # Output mtimes alone say fresh; the nations are rerun in this run, so uk_table must follow.
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE,
                   uk=MTIME_BASE + HOUR, fmt=MTIME_BASE + 2 * HOUR)

    def write_ew(*args):
        calls.append(("run_country", args, len(caplog.records)))
        _touch(main_mod.NATION_RESULT_PATHS[0], MTIME_BASE + 10 * HOUR)

    monkeypatch.setattr(main_mod, "run_country", write_ew)
    main_mod.main([])
    assert _stages(calls)[-2:] == ["run_uk_table", "run_sdg_format"]


def test_newer_uk_table_reruns_sdg_format_only(main_mod, monkeypatch, tmp_path, caplog) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE,
                   uk=MTIME_BASE + 3 * HOUR, fmt=MTIME_BASE + HOUR)
    main_mod.main([])
    assert "run_uk_table" not in _stages(calls)
    assert _stages(calls)[-1] == "run_sdg_format"


def test_missing_sdg_format_output_runs_sdg_format(main_mod, monkeypatch, tmp_path, caplog) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE,
                   uk=MTIME_BASE + HOUR)
    main_mod.main([])
    assert _stages(calls)[-1] == "run_sdg_format"


def test_countries_override_still_limits_nations_but_final_stages_follow(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog)
    main_mod.main(["--countries", "scotland"])
    st = _stages(calls)
    assert st.count("run_country(scotland)") == 1
    assert "run_country(eng_wales)" not in st and "run_country(northern_ireland)" not in st
    assert st[-3:] == ["run_country(scotland)", "run_uk_table", "run_sdg_format"]


def test_failed_data_check_runs_neither_final_stage(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _setup(monkeypatch, main_mod, tmp_path, caplog)
    monkeypatch.setattr(main_mod, "check_data", lambda: ["data/x.csv"])
    assert main_mod.main([]) == 1
    assert _stages(calls) == []


def test_main_prints_output_paths(main_mod, monkeypatch, tmp_path, caplog, capsys) -> None:
    _setup(monkeypatch, main_mod, tmp_path, caplog, nation_mtime=MTIME_BASE,
           uk=MTIME_BASE + HOUR, fmt=MTIME_BASE + 2 * HOUR)
    main_mod.main([])
    out = capsys.readouterr().out
    assert str(main_mod.UK_TABLE_PATH) in out
    assert str(main_mod.SDG_FORMAT_PATH) in out


def test_output_path_constants_point_at_expected_files(main_mod) -> None:
    assert Path(main_mod.UK_TABLE_PATH).as_posix().endswith(
        "data/data_output/SDG_11.2.1_UK_2011.csv")
    assert Path(main_mod.SDG_FORMAT_PATH).as_posix().endswith(
        "data/data_output/sdg_format/indicator_11-2-1.csv")
    names = sorted(Path(p).name for p in main_mod.NATION_RESULT_PATHS)
    assert names == ["NI_results.csv", "SC_results.csv", "SDG_11.2.1_results.csv"]


def _readme_run_section() -> str:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    start = text.index("## Running the pipeline")
    end = text.index("## Running Scotland")
    return text[start:end]


def test_readme_run_order_lists_main_then_uk_table_then_sdg_format_in_one_command() -> None:
    sec = _readme_run_section()
    pos = [sec.find(k) for k in ("src/main.py", "uk_table", "sdg_format")]
    assert all(p >= 0 for p in pos)
    steps = re.findall(r"^\d+\.\s.*$", sec, flags=re.M)
    joined = " ".join(steps)
    # main.py step names all three nations and says it runs the later two stages itself
    first = steps[0]
    for word in ("Scotland", "Northern Ireland", "uk_table", "sdg_format"):
        assert word in first, f"README step 1 must say main.py also runs {word}"
    assert "python src/uk_table.py" not in joined or "optional" in joined.lower() or "alone" in joined.lower()


def test_readme_no_longer_says_main_skips_scotland_or_ni() -> None:
    text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    assert "`src/main.py` does not run Scotland yet" not in text
    assert "`main.py` does not run it" not in text
    assert "(England and Wales, long format)" not in _readme_run_section()
