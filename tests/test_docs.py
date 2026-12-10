"""Documentation tests: README sections, no deleted-bucket instructions, QA report in the nav, strict mkdocs build."""
import re
import subprocess
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
README = REPO / "README.md"
DOCS = REPO / "docs"
MKDOCS_YML = REPO / "mkdocs.yml"

# Historical records that legitimately describe the deleted bucket.
HISTORICAL = {DOCS / "existing_code_errors.md"}
HISTORICAL_DIRS = [DOCS / "reviews"]

BUCKET_PATTERNS = [
    "11-2-1-all-data",
    "gsutil",
    "gcloud",
    "GCPBucket",
    "cloud_local: cloud",
]


def _headings(text: str) -> list[tuple[int, str]]:
    """Return (level, heading text) for each markdown heading line, in order."""
    found = []
    for line in text.splitlines():
        match = re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        if match:
            found.append((len(match.group(1)), match.group(2)))
    return found


def _section(text: str, keywords: tuple[str, ...]) -> str | None:
    """Body of the first heading containing any keyword, up to the next heading of the same or higher level."""
    lines = text.splitlines()
    for index, line in enumerate(lines):
        match = re.match(r"^(#{1,6})\s+(.*\S)\s*$", line)
        if not match:
            continue
        level, title = len(match.group(1)), match.group(2).lower()
        if not any(keyword in title for keyword in keywords):
            continue
        body = []
        for following in lines[index + 1:]:
            next_match = re.match(r"^(#{1,6})\s+", following)
            if next_match and len(next_match.group(1)) <= level:
                break
            body.append(following)
        return "\n".join(body)
    return None


def _readme() -> str:
    assert README.exists(), f"README.md is missing at {README}"
    return README.read_text(encoding="utf-8")


# (a) README sections ---------------------------------------------------------

def test_readme_exists_and_has_headings() -> None:
    """README.md exists at the repo root and is structured with markdown headings."""
    assert _headings(_readme()), "README.md has no markdown headings"


def test_readme_has_project_description_section() -> None:
    """A heading introduces what the project is (UK SDG 11.2.1, 2011)."""
    body = _section(_readme(), ("project", "about", "overview", "what"))
    assert body is not None, "no project description heading (project/about/overview/what)"
    assert "11.2.1" in body or "11-2-1" in body, "project section does not name SDG indicator 11.2.1"
    assert "UK" in body or "United Kingdom" in body, "project section does not say it is for the UK"


def test_readme_has_caveat_section_mentioning_2011_and_current_stops() -> None:
    """The finish-point caveat says the 2011 population is used against current stops and timetables."""
    body = _section(_readme(), ("caveat", "limitation", "finish", "scope"))
    assert body is not None, "no caveat/limitation/finish heading"
    assert "2011" in body, "caveat section does not mention 2011"
    assert re.search(r"current|today", body, re.IGNORECASE), (
        "caveat section does not say the stops/timetables are current (or today's)"
    )
    assert re.search(r"stops?|timetables?", body, re.IGNORECASE), (
        "caveat section does not mention stops or timetables"
    )


def test_readme_getting_data_section_mentions_fetch_script_and_data_sources() -> None:
    """The getting-data section points to scripts/fetch_data.py and data_sources.md."""
    body = _section(_readme(), ("data",))
    assert body is not None, "no getting-data heading"
    assert "fetch_data.py" in body, "getting-data section does not mention fetch_data.py"
    assert "data_sources.md" in body, "getting-data section does not mention data_sources.md"


def test_readme_running_section_mentions_main_py() -> None:
    """The running section tells the reader to run main.py."""
    body = _section(_readme(), ("run", "usage"))
    assert body is not None, "no running/usage heading"
    assert "main.py" in body, "running section does not mention main.py"


def test_readme_tests_section_mentions_pytest() -> None:
    """The tests section explains how to run the test suite with pytest."""
    body = _section(_readme(), ("test",))
    assert body is not None, "no tests heading"
    assert "pytest" in body, "tests section does not mention pytest"


# (b) no instructions to use the deleted bucket ------------------------------

def _scanned_files() -> list[Path]:
    files = [README]
    for path in sorted(DOCS.rglob("*.md")):
        if path in HISTORICAL:
            continue
        if any(directory in path.parents for directory in HISTORICAL_DIRS):
            continue
        files.append(path)
    return files


def test_no_bucket_instructions_in_readme_or_docs() -> None:
    """Neither README.md nor docs/**/*.md (outside the historical records) tells anyone to use the deleted bucket."""
    assert README.exists(), f"README.md is missing at {README}"
    hits = []
    for path in _scanned_files():
        text = path.read_text(encoding="utf-8")
        for pattern in BUCKET_PATTERNS:
            for number, line in enumerate(text.splitlines(), start=1):
                if pattern in line:
                    hits.append(f"{path.relative_to(REPO)}:{number}: {pattern!r}: {line.strip()}")
    assert not hits, "bucket instructions remain:\n" + "\n".join(hits)


# (c) QA report page in the nav -----------------------------------------------

def _nav_leaves(node, out: list[str]) -> list[str]:
    if isinstance(node, str):
        out.append(node)
    elif isinstance(node, dict):
        for key, value in node.items():
            if isinstance(value, str):
                out.append(value)
            else:
                _nav_leaves(value, out)
    elif isinstance(node, list):
        for item in node:
            _nav_leaves(item, out)
    return out


def test_qa_report_page_is_in_mkdocs_nav_and_exists() -> None:
    """mkdocs.yml nav links a QA report page (qa_report.md) and that file exists under docs/."""
    config = yaml.safe_load(MKDOCS_YML.read_text(encoding="utf-8"))
    leaves = _nav_leaves(config.get("nav", []), [])
    qa_pages = [leaf for leaf in leaves if "qa" in leaf.lower()]
    assert qa_pages, f"no QA report page in mkdocs nav; nav leaves are {leaves}"
    for page in qa_pages:
        assert (DOCS / page).is_file(), f"nav points at docs/{page} but the file does not exist"


# (d) strict mkdocs build -----------------------------------------------------

def test_mkdocs_build_strict_exits_zero(tmp_path: Path) -> None:
    """`mkdocs build --strict` succeeds into a temporary site directory.

    The dev environment must provide mkdocs and every plugin mkdocs.yml lists
    (mkdocstrings, search). A missing plugin is a failure, not a skip.
    """
    site = tmp_path / "site"
    result = subprocess.run(
        [sys.executable, "-m", "mkdocs", "build", "--strict", "--site-dir", str(site)],
        cwd=REPO,
        capture_output=True,
        text=True,
        timeout=600,
    )
    assert result.returncode == 0, (
        f"mkdocs build --strict exited {result.returncode}\n"
        f"stdout:\n{result.stdout[-3000:]}\nstderr:\n{result.stderr[-3000:]}"
    )
