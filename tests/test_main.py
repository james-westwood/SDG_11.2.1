"""Tests for src/main.py, the single entry point for the E&W pipeline (TASK-06, #435).

API under test. src/main.py is being rewritten to this contract:

- ``main(argv: list[str] | None = None) -> int``. Returns 0 on success. When ``check_data()``
  reports missing inputs it returns 1 (return code, not SystemExit), logs and prints every
  missing path, and runs no later stage.
- Importing ``src/main.py`` runs nothing: no stage function, no runpy, no pipeline module import.
- Options: ``--countries a,b`` (comma-separated; overrides config ``countries``; order kept).
  ``--las CODES`` (raw string) is passed as the second positional argument of ``run_country``.
- Stage functions, looked up as module globals at call time so tests can patch them:
  ``check_data() -> list[str]`` (missing paths), ``run_pop_estimates()``, ``run_ew_pre_process()``,
  ``run_timetables()``, ``run_country(name, las)``. ``run_country`` is called positionally.
- Output checks read module globals ``POP_ESTIMATE_PATH`` and ``EW_PREPROCESSED_PATH``
  (``pathlib.Path``) at call time.
- Input locations are module globals too, read at call time and patched by these tests (FIX-03):
  ``POP_INPUT_DIR`` (``pathlib.Path``, the directory holding the 2002-2012 ``.xls`` inputs) and
  ``EW_INPUT_PATHS`` (``list[pathlib.Path]``, the E&W inputs other than the population workbook).
  Only ``.xls`` files directly in ``POP_INPUT_DIR`` count for the population rule. Missing input
  files are ignored by the staleness check.
- Staleness rules (mtime based, ``os.stat().st_mtime``):
  - ``run_pop_estimates`` runs when ``POP_ESTIMATE_PATH`` is missing, or when any ``.xls`` in
    ``POP_INPUT_DIR`` is newer than ``POP_ESTIMATE_PATH``. Otherwise it is skipped.
  - ``run_ew_pre_process`` runs when ``EW_PREPROCESSED_PATH`` is missing, when
    ``POP_ESTIMATE_PATH`` or any path in ``EW_INPUT_PATHS`` is newer than ``EW_PREPROCESSED_PATH``,
    or when ``run_pop_estimates`` rebuilt the workbook earlier in the same run. Otherwise it is skipped.
- ``load_config() -> dict`` with keys ``countries`` (default ``['eng_wales']``) and
  ``run_timetables`` (default ``False``).
- Run order: check_data -> run_timetables (only when enabled) -> run_pop_estimates (if its output
  is missing or stale) -> run_ew_pre_process (if its output is missing or stale) -> run_country for
  each country in order.
- ``run_country('eng_wales', las)`` calls ``SDG_eng_wales.main(['--las', las])`` when ``las`` is given.
- Each stage logs at INFO before it runs.

No test reads real data: every stage is patched, output paths point into tmp_path, and runpy is
replaced by a recorder for the whole module.
"""

from __future__ import annotations

import importlib.util
import logging
import os
import runpy
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parent.parent
MAIN_PATH = REPO_ROOT / "src" / "main.py"

# Modules that importing src/main.py must not pull in (they run pipelines or read data).
PIPELINE_MODULES = (
    "SDG_eng_wales",
    "SDG_scotland",
    "SDG_northern_ireland",
    "pre_processing.eng_wales_pre_process",
    "pre_processing.pop_estimates_pre_process",
    "time_table.SDG_bus_timetable",
    "time_table.SDG_train_timetable",
)

DEFAULT_CONFIG = {"countries": ["eng_wales"], "run_timetables": False}
MISSING_EXAMPLE = [
    "data/RUC11_OA11_EW.csv",
    "data/LA_shp/2011/LAD_Dec_2011_EW_BGC.shp",
]


# ---------------------------------------------------------------------------
# Import helpers
# ---------------------------------------------------------------------------
@pytest.fixture
def real_runs(monkeypatch: pytest.MonkeyPatch) -> list:
    """Record every runpy / subprocess call. Nothing is executed for real."""
    calls: list = []

    def _record(*args, **kwargs):
        calls.append((args, kwargs))
        return None

    monkeypatch.setattr(runpy, "run_module", _record)
    monkeypatch.setattr(subprocess, "run", _record)
    monkeypatch.setattr(subprocess, "Popen", _record)
    return calls


def _load_main():
    spec = importlib.util.spec_from_file_location("sdg_main_under_test", MAIN_PATH)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def main_mod(monkeypatch: pytest.MonkeyPatch, real_runs: list):
    """src/main.py imported fresh for each test, with pipeline imports blocked."""
    for name in PIPELINE_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)
    return _load_main()


# ---------------------------------------------------------------------------
# Stage harness
# ---------------------------------------------------------------------------
def _install(
    monkeypatch: pytest.MonkeyPatch,
    mod,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    *,
    missing=(),
    config=None,
    pop_present: bool = False,
    ew_present: bool = False,
) -> list[tuple[str, tuple, int]]:
    """Patch every stage, the config and the output paths. Returns the call log.

    Each entry is (stage name, positional args, number of log records when called).
    """
    calls: list[tuple[str, tuple, int]] = []

    def spy(name, result=None):
        def _stage(*args):
            calls.append((name, args, len(caplog.records)))
            return result

        return _stage

    pop_path = tmp_path / "pop_estimate_2011.xlsx"
    ew_path = tmp_path / "ew_df.geojson"
    if pop_present:
        pop_path.write_bytes(b"")
    if ew_present:
        ew_path.write_bytes(b"")

    cfg = DEFAULT_CONFIG if config is None else config
    monkeypatch.setattr(mod, "POP_ESTIMATE_PATH", pop_path)
    monkeypatch.setattr(mod, "EW_PREPROCESSED_PATH", ew_path)
    # FIX-03 input locations: empty by default, so no existing test depends on data/.
    monkeypatch.setattr(mod, "POP_INPUT_DIR", tmp_path / "inputs_2002_2012", raising=False)
    monkeypatch.setattr(mod, "EW_INPUT_PATHS", [], raising=False)
    monkeypatch.setattr(mod, "load_config", lambda: dict(cfg))
    monkeypatch.setattr(mod, "check_data", spy("check_data", list(missing)))
    monkeypatch.setattr(mod, "run_timetables", spy("run_timetables"))
    monkeypatch.setattr(mod, "run_pop_estimates", spy("run_pop_estimates"))
    monkeypatch.setattr(mod, "run_ew_pre_process", spy("run_ew_pre_process"))
    monkeypatch.setattr(mod, "run_country", spy("run_country"))
    # FIX-15: the UK table and SDG format stages run after the nations. Stubbed here, with
    # outputs in tmp_path, and filtered out of _order() so the older tests keep their meaning.
    monkeypatch.setattr(mod, "UK_TABLE_PATH", tmp_path / "uk.csv", raising=False)
    monkeypatch.setattr(mod, "SDG_FORMAT_PATH", tmp_path / "sdg" / "indicator.csv", raising=False)
    monkeypatch.setattr(mod, "NATION_RESULT_PATHS", [], raising=False)
    monkeypatch.setattr(mod, "run_uk_table", spy("run_uk_table"), raising=False)
    monkeypatch.setattr(mod, "run_sdg_format", spy("run_sdg_format"), raising=False)
    caplog.set_level(logging.INFO)
    return calls


def _order(calls) -> list[str]:
    """Stage names in call order; run_country entries include the country name."""
    labels = []
    for name, args, _ in calls:
        if name in ("run_uk_table", "run_sdg_format"):
            continue
        labels.append(f"run_country({args[0]})" if name == "run_country" else name)
    return labels


def _country_args(calls) -> list[tuple]:
    return [args for name, args, _ in calls if name == "run_country"]


# ---------------------------------------------------------------------------
# (a) order of stages
# ---------------------------------------------------------------------------
def test_all_stages_run_in_order_when_outputs_are_missing(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)

    rc = main_mod.main([])

    assert rc == 0
    assert _order(calls) == [
        "check_data",
        "run_pop_estimates",
        "run_ew_pre_process",
        "run_country(eng_wales)",
    ]


# ---------------------------------------------------------------------------
# (b) skipping when the output already exists
# ---------------------------------------------------------------------------
def test_pop_stage_is_skipped_when_pop_estimate_output_exists(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, pop_present=True)

    main_mod.main([])

    assert "run_pop_estimates" not in _order(calls)
    assert _order(calls) == ["check_data", "run_ew_pre_process", "run_country(eng_wales)"]


def test_ew_pre_stage_is_skipped_when_ew_preprocessed_output_exists(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, ew_present=True)

    main_mod.main([])

    assert "run_ew_pre_process" not in _order(calls)
    assert _order(calls) == ["check_data", "run_pop_estimates", "run_country(eng_wales)"]


def test_both_preprocessing_stages_skipped_when_both_outputs_exist(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, pop_present=True, ew_present=True)

    main_mod.main([])

    assert _order(calls) == ["check_data", "run_country(eng_wales)"]


# ---------------------------------------------------------------------------
# (c) data check failure
# ---------------------------------------------------------------------------
def test_data_check_failure_returns_1_names_each_missing_path_and_runs_no_later_stage(
    main_mod, monkeypatch, tmp_path, caplog, capsys
) -> None:
    calls = _install(
        monkeypatch, main_mod, tmp_path, caplog, missing=MISSING_EXAMPLE, config={
            "countries": ["eng_wales"],
            "run_timetables": True,
        }
    )

    rc = main_mod.main([])

    assert rc == 1, "a failed data check must give a non-zero return code"
    assert _order(calls) == ["check_data"], "no stage may run after a failed check"
    out = capsys.readouterr()
    message = caplog.text + out.out + out.err
    for path in MISSING_EXAMPLE:
        assert path in message, f"missing path {path!r} not named in log or output"


# ---------------------------------------------------------------------------
# (d) --countries override
# ---------------------------------------------------------------------------
def test_countries_flag_overrides_config_and_keeps_given_order(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    config = {"countries": ["eng_wales", "northern_ireland"], "run_timetables": False}
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config=config)

    main_mod.main(["--countries", "scotland,eng_wales"])

    assert _order(calls)[-2:] == ["run_country(scotland)", "run_country(eng_wales)"]
    assert _order(calls).count("run_country(northern_ireland)") == 0
    assert _order(calls).count("run_country(eng_wales)") == 1


def test_countries_flag_with_one_country_runs_only_that_country(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    config = {"countries": ["eng_wales", "scotland"], "run_timetables": False}
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config=config)

    main_mod.main(["--countries", "northern_ireland"])

    assert _order(calls)[-1] == "run_country(northern_ireland)"
    assert [a[0] for a in _country_args(calls)] == ["northern_ireland"]


# ---------------------------------------------------------------------------
# (e) --las pass-through
# ---------------------------------------------------------------------------
def test_las_is_passed_through_to_run_country_for_eng_wales(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)

    main_mod.main(["--las", "E06000001,E06000002"])

    assert _country_args(calls) == [("eng_wales", "E06000001,E06000002")]


def test_without_las_flag_run_country_gets_none(main_mod, monkeypatch, tmp_path, caplog) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)

    main_mod.main([])

    assert _country_args(calls) == [("eng_wales", None)]


def test_run_country_eng_wales_calls_sdg_eng_wales_main_with_las_argv(
    main_mod, monkeypatch
) -> None:
    received: list = []
    fake = types.ModuleType("SDG_eng_wales")
    fake.main = lambda argv=None: received.append(argv) or 0
    monkeypatch.setitem(sys.modules, "SDG_eng_wales", fake)

    main_mod.run_country("eng_wales", "E06000001,E06000002")

    assert received == [["--las", "E06000001,E06000002"]]


def test_run_country_eng_wales_without_las_passes_no_las_token(main_mod, monkeypatch) -> None:
    received: list = []
    fake = types.ModuleType("SDG_eng_wales")
    fake.main = lambda argv=None: received.append(argv) or 0
    monkeypatch.setitem(sys.modules, "SDG_eng_wales", fake)

    main_mod.run_country("eng_wales", None)

    assert len(received) == 1
    assert "--las" not in (received[0] or [])


# ---------------------------------------------------------------------------
# (f) timetables
# ---------------------------------------------------------------------------
def test_timetables_run_before_preprocessing_when_enabled(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    config = {"countries": ["eng_wales"], "run_timetables": True}
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config=config)

    main_mod.main([])

    order = _order(calls)
    assert "run_timetables" in order
    assert order.index("run_timetables") < order.index("run_pop_estimates")
    assert order.index("run_timetables") < order.index("run_ew_pre_process")


def test_timetables_do_not_run_when_config_disables_them(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    config = {"countries": ["eng_wales"], "run_timetables": False}
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config=config)

    main_mod.main([])

    assert "run_timetables" not in _order(calls)


def test_timetables_do_not_run_when_config_has_no_run_timetables_key(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config={})

    main_mod.main([])

    assert "run_timetables" not in _order(calls)


def test_config_without_countries_key_defaults_to_eng_wales_only(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config={})

    main_mod.main([])

    assert _country_args(calls) == [("eng_wales", None)]


# ---------------------------------------------------------------------------
# (g) import has no side effects
# ---------------------------------------------------------------------------
def test_importing_main_runs_nothing(monkeypatch, real_runs, capsys) -> None:
    for name in PIPELINE_MODULES:
        monkeypatch.delitem(sys.modules, name, raising=False)

    _load_main()

    out = capsys.readouterr()
    assert real_runs == [], f"importing src/main.py ran: {real_runs!r}"
    assert out.out == "" and out.err == "", "importing src/main.py printed output"
    imported = [name for name in PIPELINE_MODULES if name in sys.modules]
    assert imported == [], f"importing src/main.py imported pipeline modules: {imported}"


# ---------------------------------------------------------------------------
# Logging, constants and config defaults
# ---------------------------------------------------------------------------
def test_each_stage_logs_before_it_runs(main_mod, monkeypatch, tmp_path, caplog) -> None:
    config = {"countries": ["eng_wales"], "run_timetables": True}
    calls = _install(monkeypatch, main_mod, tmp_path, caplog, config=config)

    main_mod.main([])

    counts = [count for name, _, count in calls if name not in ("run_uk_table", "run_sdg_format")]
    assert counts[0] > 0, "first stage ran without any log line before it"
    assert all(later > earlier for earlier, later in zip(counts, counts[1:])), (
        f"some stage ran without a log line since the previous stage: {counts}"
    )


def test_output_path_constants_point_at_expected_outputs(main_mod) -> None:
    pop = Path(main_mod.POP_ESTIMATE_PATH).as_posix()
    ew = Path(main_mod.EW_PREPROCESSED_PATH).as_posix()

    assert pop.endswith("data/population_estimates/2011/pop_estimate_2011.xlsx")
    assert ew.endswith("data/eng_wales_preprocessed/ew_df.geojson")


def test_config_yaml_declares_countries_and_run_timetables_defaults() -> None:
    with open(REPO_ROOT / "config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)

    assert cfg.get("countries") == ["eng_wales", "scotland", "northern_ireland"]  # FIX-15
    assert cfg.get("run_timetables") is True  # headline figure needs the highly-serviced stop files


# ---------------------------------------------------------------------------
# FIX-03: stale stage outputs are rebuilt, fresh ones are skipped
# ---------------------------------------------------------------------------
# Fixed epoch times, so mtimes never depend on when the test runs. HOUR apart keeps
# the ordering unambiguous.
HOUR = 3600
MTIME_BASE = 1_700_000_000


def _touch(path: Path, mtime: float, data: bytes = b"") -> Path:
    """Create ``path`` (and parents) and set its mtime explicitly."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    os.utime(path, (mtime, mtime))
    return path


def _ew_inputs(tmp_path: Path) -> list[Path]:
    base = tmp_path / "ew_inputs"
    return [base / "RUC11_OA11_EW.csv", base / "LAD_Dec_2011_EW_BGC.shp"]


def test_ew_pre_reruns_when_pop_workbook_is_newer_than_ew_output(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    monkeypatch.setattr(main_mod, "EW_INPUT_PATHS", _ew_inputs(tmp_path), raising=False)
    _touch(main_mod.EW_PREPROCESSED_PATH, MTIME_BASE)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE + HOUR)
    for path in _ew_inputs(tmp_path):
        _touch(path, MTIME_BASE)

    rc = main_mod.main([])

    assert rc == 0
    assert _order(calls) == [
        "check_data",
        "run_ew_pre_process",
        "run_country(eng_wales)",
    ], "ew_df.geojson is older than the population workbook, so E&W pre-processing must rerun"


def test_ew_pre_reruns_when_an_ew_input_file_is_newer_than_ew_output(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    inputs = _ew_inputs(tmp_path)
    monkeypatch.setattr(main_mod, "EW_INPUT_PATHS", inputs, raising=False)
    _touch(main_mod.EW_PREPROCESSED_PATH, MTIME_BASE)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE - HOUR)
    _touch(inputs[0], MTIME_BASE)
    _touch(inputs[1], MTIME_BASE + HOUR)  # only the second E&W input is newer

    main_mod.main([])

    assert "run_ew_pre_process" in _order(calls), (
        "an E&W input newer than ew_df.geojson must force E&W pre-processing to rerun"
    )


def test_ew_pre_is_skipped_when_ew_output_is_newer_than_all_its_inputs(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    inputs = _ew_inputs(tmp_path)
    monkeypatch.setattr(main_mod, "EW_INPUT_PATHS", inputs, raising=False)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE + HOUR)
    for path in inputs:
        _touch(path, MTIME_BASE)
    _touch(main_mod.EW_PREPROCESSED_PATH, MTIME_BASE + 2 * HOUR)  # newest of everything

    main_mod.main([])

    assert "run_ew_pre_process" not in _order(calls), (
        "ew_df.geojson is newer than every E&W input, so pre-processing must be skipped"
    )
    assert _order(calls) == ["check_data", "run_country(eng_wales)"]


def test_pop_stage_reruns_when_an_xls_in_input_dir_is_newer_than_workbook(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    pop_in = tmp_path / "inputs_2002_2012"
    monkeypatch.setattr(main_mod, "POP_INPUT_DIR", pop_in, raising=False)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE)
    _touch(pop_in / "mye_2002.xls", MTIME_BASE - HOUR)
    _touch(pop_in / "mye_2012.xls", MTIME_BASE + HOUR)  # one .xls is newer than the workbook

    main_mod.main([])

    assert "run_pop_estimates" in _order(calls), (
        "a 2002-2012 .xls newer than pop_estimate_2011.xlsx must trigger a population rebuild"
    )
    assert _order(calls).index("run_pop_estimates") < _order(calls).index("run_country(eng_wales)")


def test_pop_stage_is_skipped_when_workbook_is_newer_than_every_xls(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    pop_in = tmp_path / "inputs_2002_2012"
    monkeypatch.setattr(main_mod, "POP_INPUT_DIR", pop_in, raising=False)
    _touch(pop_in / "mye_2002.xls", MTIME_BASE)
    _touch(pop_in / "mye_2012.xls", MTIME_BASE + HOUR)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE + 2 * HOUR)
    _touch(main_mod.EW_PREPROCESSED_PATH, MTIME_BASE + 3 * HOUR)

    main_mod.main([])

    assert "run_pop_estimates" not in _order(calls)


def test_non_xls_files_in_input_dir_do_not_trigger_pop_rebuild(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    pop_in = tmp_path / "inputs_2002_2012"
    monkeypatch.setattr(main_mod, "POP_INPUT_DIR", pop_in, raising=False)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE)
    _touch(main_mod.EW_PREPROCESSED_PATH, MTIME_BASE + 2 * HOUR)
    _touch(pop_in / "notes.csv", MTIME_BASE + HOUR)
    _touch(pop_in / "mye_2012.xlsx", MTIME_BASE + HOUR)

    main_mod.main([])

    assert "run_pop_estimates" not in _order(calls), (
        "only .xls files in the input dir are inputs to the population workbook"
    )


def test_rebuilt_pop_workbook_forces_ew_pre_even_when_ew_output_looks_fresh(
    main_mod, monkeypatch, tmp_path, caplog
) -> None:
    calls = _install(monkeypatch, main_mod, tmp_path, caplog)
    pop_in = tmp_path / "inputs_2002_2012"
    inputs = _ew_inputs(tmp_path)
    monkeypatch.setattr(main_mod, "POP_INPUT_DIR", pop_in, raising=False)
    monkeypatch.setattr(main_mod, "EW_INPUT_PATHS", inputs, raising=False)
    _touch(main_mod.POP_ESTIMATE_PATH, MTIME_BASE)
    _touch(pop_in / "mye_2012.xls", MTIME_BASE + HOUR)
    for path in inputs:
        _touch(path, MTIME_BASE)
    # ew_df.geojson is dated in the future, so after the rebuild the workbook (dated now)
    # is still older than it. Only the "rebuilt in this run" rule can force a rerun.
    future = time.time() + 24 * HOUR
    _touch(main_mod.EW_PREPROCESSED_PATH, future)

    def rebuild_pop(*args):
        calls.append(("run_pop_estimates", args, len(caplog.records)))
        main_mod.POP_ESTIMATE_PATH.write_bytes(b"rebuilt")  # the real stage rewrites the workbook

    monkeypatch.setattr(main_mod, "run_pop_estimates", rebuild_pop)

    main_mod.main([])

    assert main_mod.POP_ESTIMATE_PATH.stat().st_mtime < main_mod.EW_PREPROCESSED_PATH.stat().st_mtime, (
        "test premise: input mtimes alone must say ew_df.geojson is fresh"
    )
    assert _order(calls) == [
        "check_data",
        "run_pop_estimates",
        "run_ew_pre_process",
        "run_country(eng_wales)",
    ], "a population workbook rebuilt in this run must force E&W pre-processing to rerun"


# ---------------------------------------------------------------------------
# Scotland run: main.py must call SDG_scotland.main with an explicit argv
# ---------------------------------------------------------------------------
def test_run_country_scotland_calls_sdg_scotland_main_with_explicit_empty_argv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The bug: run_country('scotland') goes through runpy.run_module, so SDG_scotland.main()
    # is called with no argv and parses main.py's own sys.argv (['main.py', '--countries', ...]).
    # Here runpy.run_module only records the call, so the spy on SDG_scotland.main sees nothing
    # unless run_country calls main() directly with an explicit list.
    import SDG_scotland

    main_mod = _load_main()
    monkeypatch.setattr(sys, "argv", ["main.py", "--countries", "scotland"])
    run_module_calls: list = []
    monkeypatch.setattr(runpy, "run_module", lambda *a, **k: run_module_calls.append((a, k)))
    received: list = []
    monkeypatch.setattr(SDG_scotland, "main", lambda argv=None: received.append(argv) or 0)

    main_mod.run_country("scotland", None)

    assert received == [[]], (
        f"SDG_scotland.main must be called once with an explicit [] when las is None; "
        f"got calls={received!r}, runpy.run_module calls={run_module_calls!r}"
    )


def test_run_country_northern_ireland_calls_main_with_explicit_empty_argv(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # As for Scotland: runpy would let SDG_northern_ireland.main() parse main.py's own sys.argv.
    import SDG_northern_ireland

    main_mod = _load_main()
    monkeypatch.setattr(sys, "argv", ["main.py", "--countries", "northern_ireland"])
    run_module_calls: list = []
    monkeypatch.setattr(runpy, "run_module", lambda *a, **k: run_module_calls.append((a, k)))
    received: list = []
    monkeypatch.setattr(SDG_northern_ireland, "main", lambda argv=None: received.append(argv) or 0)

    main_mod.run_country("northern_ireland", None)

    assert received == [[]], (
        f"SDG_northern_ireland.main must be called once with an explicit []; "
        f"got calls={received!r}, runpy.run_module calls={run_module_calls!r}"
    )
    assert run_module_calls == []
