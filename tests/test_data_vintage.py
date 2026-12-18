"""Tests for TASK-24: data vintage and caveats in outputs and docs.

Assumed API (src/data_vintage.py, imported flat as ``import data_vintage``):

    NOT_AVAILABLE: str            marker text containing "not available" (any case)
    CAVEAT: str                   the 2011-population / current-network caveat; mentions "2011"
    file_facts(path) -> dict      keys "sha256" (hex str), "size_bytes" (int),
                                  "modified_date" (ISO "YYYY-MM-DD"); never raises: for an absent
                                  path all three values are NOT_AVAILABLE
    vintage_notes(config, facts) -> list[str]
        config: dict with keys timetable_date, ni_rail_timetable_date (as in config.yaml)
        facts: dict mapping role -> file_facts dict, roles "bods", "translink_ulsterbus",
               "translink_metro", "nir". Missing roles are tolerated (shown as not available).
    sdg_format.main(input, outdir, notes=None): notes = extra list[str]; writes a sidecar *.txt in
        outdir (CAVEAT + notes) and a "Notes" sheet in the xlsx; CSV schema and Values unchanged.
    uk_table.main(inputs, output, notes=None): writes a sidecar *.txt beside output (CAVEAT + notes).
"""
import re
from pathlib import Path

import pandas as pd
import pytest

import data_vintage
import sdg_format
import uk_table

REPO = Path(__file__).resolve().parents[1]
CONFIG = {"timetable_date": "2026-12-16", "ni_rail_timetable_date": "2026-12-02"}
SHA_B = "b" * 64
SHA_T1, SHA_T2, SHA_N = "1" * 64, "2" * 64, "3" * 64


def _fact(sha, size, date):
    return {"sha256": sha, "size_bytes": size, "modified_date": date}


FACTS = {"bods": _fact(SHA_B, 123456789, "2026-12-12"),
         "translink_ulsterbus": _fact(SHA_T1, 111, "2026-11-11"),
         "translink_metro": _fact(SHA_T2, 222, "2026-11-12"),
         "nir": _fact(SHA_N, 333, "2026-09-10")}


# ------------------------------------------------------------------ file_facts
def test_file_facts_known_content(tmp_path):
    p = tmp_path / "x.zip"
    p.write_bytes(b"abc")
    f = data_vintage.file_facts(p)
    assert f["sha256"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert f["size_bytes"] == 3
    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", f["modified_date"])


def test_file_facts_missing_file_does_not_raise(tmp_path):
    f = data_vintage.file_facts(tmp_path / "nope.zip")
    assert set(f) == {"sha256", "size_bytes", "modified_date"}
    assert all(v == data_vintage.NOT_AVAILABLE for v in f.values())
    assert "not available" in data_vintage.NOT_AVAILABLE.lower()


# --------------------------------------------------------------- vintage_notes
def _text(notes):
    assert isinstance(notes, list) and all(isinstance(n, str) for n in notes)
    return "\n".join(notes)


def test_notes_carry_2011_population_current_network_caveat():
    t = _text(data_vintage.vintage_notes(CONFIG, FACTS))
    assert data_vintage.CAVEAT in t
    assert "2011" in data_vintage.CAVEAT
    assert "network" in data_vintage.CAVEAT.lower()


def test_notes_list_test_date_per_nation():
    notes = data_vintage.vintage_notes(CONFIG, FACTS)
    t = _text(notes)
    assert t.count("2026-12-16") >= 3   # E&W, Scotland, NI bus
    assert "2026-12-02" in t            # NI rail
    line = [n for n in notes if "2026-12-02" in n][0]
    assert "rail" in line.lower() and "Northern Ireland" in line
    for nation in ("England and Wales", "Scotland"):
        assert any(nation in n and "2026-12-16" in n for n in notes), nation
    assert any("Northern Ireland" in n and "bus" in n.lower() and "2026-12-16" in n for n in notes)


def test_notes_test_dates_read_from_config_not_hardcoded():
    cfg = {"timetable_date": "2027-01-06", "ni_rail_timetable_date": "2027-01-13"}
    t = _text(data_vintage.vintage_notes(cfg, FACTS))
    assert "2027-01-06" in t and "2027-01-13" in t
    assert "2026-12-16" not in t and "2026-12-02" not in t


def test_notes_warn_bods_feed_unpinned_with_hash_date_size():
    notes = data_vintage.vintage_notes(CONFIG, FACTS)
    line = [n for n in notes if SHA_B in n]
    assert line, "BODS sha256 missing"
    t = line[0]
    assert "not pinned" in t.lower() or "unpinned" in t.lower()
    assert "2026-12-12" in t and "123456789" in t
    assert any("70.05" in n and "69.72" in n for n in notes)


def test_notes_list_translink_and_nir_hashes_and_dates():
    t = _text(data_vintage.vintage_notes(CONFIG, FACTS))
    for sha, date in [(SHA_T1, "2026-11-11"), (SHA_T2, "2026-11-12"), (SHA_N, "2026-09-10")]:
        assert sha in t and date in t


def test_notes_when_files_absent_say_not_available_and_do_not_raise():
    absent = {k: data_vintage.file_facts(Path("/nonexistent/zzz")) for k in FACTS}
    t = _text(data_vintage.vintage_notes(CONFIG, absent))
    assert "not available" in t.lower()
    t2 = _text(data_vintage.vintage_notes(CONFIG, {}))
    assert data_vintage.CAVEAT in t2


def test_notes_state_per_input_vintage():
    t = _text(data_vintage.vintage_notes(CONFIG, FACTS))
    for word in ("NaPTAN", "RJTTF045", "Census", "Translink"):
        assert word in t, word


# ------------------------------------------------------ sdg_format outputs
COLS = ["Nation", "Year", "Sex", "Age", "Disability Status", "Local Authority",
        "Urban/Rural", "Series", "Observation Status", "Unit Multiplier",
        "Unit Measure", "Value"]


def _uk_csv(tmp_path):
    rows = [["UK", "2011", "", "", "", "", "", "Served", "Undefined", "Units", "percent", "61.23"],
            ["England and Wales", "2011", "", "", "", "", "", "Served", "Undefined", "Units",
             "percent", "70.05"]]
    p = tmp_path / "uk.csv"
    pd.DataFrame(rows, columns=COLS).to_csv(p, index=False)
    return p


def test_sdg_format_writes_sidecar_and_notes_sheet_without_changing_data(tmp_path):
    out = tmp_path / "o"
    sdg_format.main(_uk_csv(tmp_path), out, notes=["MARKER-LINE-XYZ"])
    csv = pd.read_csv(out / "indicator_11-2-1.csv", dtype=str, keep_default_na=False)
    assert list(csv.columns) == sdg_format.SDG_COLUMNS
    assert csv["Value"].tolist() == ["61.23", "70.05"]
    sidecars = list(out.glob("*.txt"))
    assert len(sidecars) == 1
    txt = sidecars[0].read_text()
    assert data_vintage.CAVEAT in txt and "MARKER-LINE-XYZ" in txt
    sheets = pd.read_excel(out / "indicator_11-2-1.xlsx", sheet_name=None, header=None, dtype=str)
    assert "Notes" in sheets
    cells = " ".join(sheets["Notes"].fillna("").astype(str).to_numpy().ravel())
    assert data_vintage.CAVEAT in cells and "MARKER-LINE-XYZ" in cells
    first = pd.read_excel(out / "indicator_11-2-1.xlsx", sheet_name=0, dtype=str)
    assert list(first.columns) == sdg_format.SDG_COLUMNS and len(first) == 2


def test_sdg_format_caveat_written_even_without_notes_argument(tmp_path):
    out = tmp_path / "o"
    sdg_format.main(_uk_csv(tmp_path), out)
    assert data_vintage.CAVEAT in next(out.glob("*.txt")).read_text()
    assert "Notes" in pd.ExcelFile(out / "indicator_11-2-1.xlsx").sheet_names


# ------------------------------------------------------- uk_table sidecar
def test_uk_table_writes_sidecar_note_beside_csv(tmp_path, monkeypatch):
    monkeypatch.setattr(uk_table, "NATION_LACKS_BREAKDOWN",
                        {n: ["Sex", "Age", "Urban/Rural"] for n in uk_table.NATIONS})
    cols = ["Year", "Sex", "Age", "Disability Status", "Local Authority", "Urban/Rural",
            "Series", "Observation Status", "Unit Multiplier", "Unit Measure", "Value"]

    def tbl(pop, served):
        r = lambda s, m, v: ["2011", "", "", "", "A", "", s, "Undefined", "Units", m, v]
        return pd.DataFrame([r("", "individual", pop), r("Served", "individual", served),
                             r("Unserved", "individual", pop - served),
                             r("Served", "percent", round(100 * served / pop, 2)),
                             r("Unserved", "percent", round(100 * (pop - served) / pop, 2))],
                            columns=cols)
    inputs = {}
    for name, (pop, served) in {"England and Wales": (100, 70), "Scotland": (50, 30),
                                "Northern Ireland": (40, 10)}.items():
        p = tmp_path / (name.replace(" ", "_") + ".csv")
        tbl(pop, served).to_csv(p, index=False)
        inputs[name] = p
    out_dir = tmp_path / "out"
    out = out_dir / "SDG_11.2.1_UK_2011.csv"
    uk_table.main(inputs, out, notes=["MARKER-LINE-XYZ"])
    assert out.exists()
    sidecars = list(out_dir.glob("*.txt"))
    assert len(sidecars) == 1
    txt = sidecars[0].read_text()
    assert data_vintage.CAVEAT in txt and "MARKER-LINE-XYZ" in txt
    got = pd.read_csv(out, dtype=str, keep_default_na=False)
    assert list(got.columns) == ["Nation"] + cols  # CSV schema unchanged


# ------------------------------------------------------------------- docs
def _read(rel):
    return (REPO / rel).read_text()


def _section(text, heading):
    m = re.search(rf"^(#+)\s+{re.escape(heading)}\s*$", text, re.M)
    assert m, f"no heading {heading!r}"
    rest = text[m.end():]
    nxt = re.search(rf"^#{{1,{len(m.group(1))}}}\s", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def _feeding_paths():
    """data/ paths in data_sources.md table rows whose last cell does not start 'none'/'not read'."""
    paths = []
    for line in _read("data_sources.md").splitlines():
        if not line.startswith("|") or set(line) <= set("|- "):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if re.match(r"(?i)(none|not read)", cells[-1]):
            continue
        paths += [p for p in re.findall(r"`(data/[^`]+)`", cells[0])]
    return paths


def test_parser_finds_inputs_in_data_sources():
    paths = _feeding_paths()
    assert len(paths) > 20
    assert "data/KS101SC.csv" in paths
    assert not any("Look-up_Tables_0" in p for p in paths)


@pytest.mark.parametrize("doc", ["docs/limitations.md", "README.md"])
def test_data_vintage_table_lists_every_feeding_input(doc):
    section = _section(_read(doc), "Data vintage")
    missing = [p for p in _feeding_paths() if p not in section]
    assert not missing, missing
    for word in ("2011", "NaPTAN", "RJTTF045", "BODS", "Translink"):
        assert word in section, word
    assert re.search(r"(?i)2011 version", section) or "2011 version exists" in section.lower()


def test_index_has_2011_caveat():
    t = _read("docs/index.md").lower()
    assert "2011" in t and "current" in t and "network" in t
    assert re.search(r"(?i)not\b.{0,40}2011 access|2011 people", _read("docs/index.md"))


def test_limitations_has_unpinned_feed_entry():
    t = _read("docs/limitations.md")
    assert re.search(r"(?im)^###\s+.*(not pinned|unpinned).*$", t)
    assert "70.05" in t and "69.72" in t and "SHA-256" in t


def test_limitations_uk_breakdown_rows_replaced():
    t = _read("docs/limitations.md")
    assert "still need the three results combined" not in t
    assert not re.search(r"(?im)^###\s+UK breakdown rows\s*$", t)
    m = re.search(r"(?im)^###\s+.*UK urban.*$", t)
    assert m, "no UK urban/rural heading"
    body = t[m.end():m.end() + 1200].lower()
    assert "blank" in body and "northern ireland" in body and "classification" in body


def test_limitations_scotland_vs_ew_urban_rural_definition():
    t = _read("docs/limitations.md")
    m = re.search(r"(?im)^###\s+.*(Scotland|Scottish).*urban.*$", t) or \
        re.search(r"(?im)^###\s+.*urban.*(Scotland|Scottish).*$", t)
    assert m, "no Scotland vs E&W urban/rural heading"
    body = t[m.end():m.end() + 1500]
    assert "3,000" in body and "10,000" in body
    assert re.search(r"(?i)cannot be compared|not comparable|can't be compared", body)
