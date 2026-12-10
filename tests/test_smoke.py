"""Smoke tests: the package imports in local mode and the GCP bucket is unreachable."""
import glob
import sys

import pytest


def test_import_data_ingest_succeeds_without_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    """Importing data_ingest works with cloud_local='local' and never reads secrets/."""
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    # Force a fresh import so module-level code actually runs under this test.
    monkeypatch.delitem(sys.modules, "data_ingest", raising=False)

    glob_patterns = []
    real_glob = glob.glob

    def spy_glob(pattern, *args, **kwargs):
        glob_patterns.append(pattern)
        return real_glob(pattern, *args, **kwargs)

    monkeypatch.setattr(glob, "glob", spy_glob)

    import data_ingest  # noqa: F401  (the import itself is under test)

    assert not any("secrets" in str(p) for p in glob_patterns), glob_patterns


def test_cloud_local_is_local() -> None:
    import data_ingest

    assert data_ingest.CLOUD_LOCAL == "local"


def test_bucket_access_raises_runtime_error_pointing_to_fetch_data() -> None:
    import data_ingest

    with pytest.raises(RuntimeError, match="fetch_data.py"):
        data_ingest.bucket.get_file_names()


def test_marker_selection_with_no_matching_tests_exits_zero() -> None:
    """A -m expression that selects nothing exits 0 instead of 5 (no tests collected).

Uses "data and not data" (can never match) so this never runs real-data tests: plain
`-m data` would execute tests/integration against data/ once those tests exist.
"""
    import subprocess
    from pathlib import Path

    repo_root = Path(__file__).resolve().parent.parent
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-m", "data and not data", "-q", "-p", "no:cacheprovider"],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=300,
    )

    assert result.returncode == 0, result.stdout + result.stderr
    assert "deselected" in result.stdout, result.stdout
    assert "passed" not in result.stdout and "failed" not in result.stdout, result.stdout
