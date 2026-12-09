from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def repo_root() -> Path:
    """Absolute path to the repository root (the directory holding config.yaml)."""
    return REPO_ROOT


@pytest.fixture(autouse=True)
def _chdir_to_repo_root(monkeypatch: pytest.MonkeyPatch) -> None:
    # src/data_ingest.py opens config.yaml relative to the current working
    # directory at import time, so every test runs from the repo root.
    monkeypatch.chdir(REPO_ROOT)


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Treat "no tests selected by an explicit -m expression" as success.

    `pytest -m data` with no real-data tests present should exit 0, not 5
    (NO_TESTS_COLLECTED). Without -m, exit 5 is kept so an empty suite still fails.
    """
    if exitstatus == pytest.ExitCode.NO_TESTS_COLLECTED and session.config.option.markexpr:
        session.exitstatus = pytest.ExitCode.OK
