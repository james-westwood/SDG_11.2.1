"""Data vintage notes carried with the published outputs (TASK-24).

The figures are 2011 population against a current (2026) network. This module builds the
caveat and the per-input notes (test dates, download dates, SHA-256 of the unpinned feeds)
that ``sdg_format`` and ``uk_table`` write beside their results.

    NOT_AVAILABLE: str, CAVEAT: str
    file_facts(path) -> {"sha256", "size_bytes", "modified_date"}   never raises
    vintage_notes(config, facts) -> list[str]
    gather_facts(config) -> dict        facts for the roles in ROLES, from config["vintage_files"]
    gather_notes(config=None) -> list[str]
"""
import datetime
import hashlib
import logging
from pathlib import Path

import yaml

logger = logging.getLogger(__name__)

NOT_AVAILABLE = "not available"
CAVEAT = ("Caveat: the population is from 2011 (census and mid-2011 estimates) but the stops and "
          "timetables are the current network (December 2026). The figures are 2011 people "
          "measured against today's public transport network, not the 2011 network.")
ROLES = ("bods", "translink_ulsterbus", "translink_metro", "nir")
CHUNK = 1024 * 1024
CONFIG_PATH = Path(__file__).resolve().parents[1] / "config.yaml"


def file_facts(path):
    """SHA-256 (streamed), size and modified date of a file; NOT_AVAILABLE if unreadable."""
    try:
        path = Path(path)
        digest = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(CHUNK), b""):
                digest.update(chunk)
        stat = path.stat()
        modified = datetime.date.fromtimestamp(stat.st_mtime).isoformat()
        return {"sha256": digest.hexdigest(), "size_bytes": stat.st_size,
                "modified_date": modified}
    except OSError:
        return {"sha256": NOT_AVAILABLE, "size_bytes": NOT_AVAILABLE,
                "modified_date": NOT_AVAILABLE}


def _describe(facts, role):
    f = facts.get(role) or {}
    return (f"SHA-256 {f.get('sha256', NOT_AVAILABLE)}, file date "
            f"{f.get('modified_date', NOT_AVAILABLE)}, size "
            f"{f.get('size_bytes', NOT_AVAILABLE)} bytes")


def vintage_notes(config, facts):
    """Notes lines: the caveat, test dates per nation, and what each input is and when from."""
    day = config["timetable_date"]
    rail_day = config["ni_rail_timetable_date"]
    bus_day = config.get("bus_timetable_date") or day
    return [
        CAVEAT,
        f"Test date, England and Wales: {bus_day} for bus, {day} for rail.",
        f"Test date, Scotland: {bus_day} for bus, {day} for rail.",
        f"Test date, Northern Ireland bus: {day}.",
        f"Test date, Northern Ireland rail: {rail_day}.",
        "Population: Census 2011 and mid-2011 estimates; 2011 output area boundaries and "
        "population weighted centroids (Northern Ireland: geographically weighted centroids).",
        "Stops: NaPTAN, a December 2026 snapshot (no 2011 version is used); Northern Ireland "
        "stops from the current Translink lists.",
        "England and Wales rail timetable: RJTTF045 (Rail Data Marketplace, generated "
        "8 December 2026).",
        f"BODS GTFS bus feed is not pinned: the download changes over time and only holds future "
        f"services. {_describe(facts, 'bods')}. "
        "Two downloads on 2026-12-11 and 2026-12-12 moved England and Wales from 70.05 % to "
        "69.72 % with no code change.",
        f"Translink Ulsterbus and Goldliner TransXChange zip: {_describe(facts, 'translink_ulsterbus')}.",
        f"Translink Metro and Glider TransXChange zip: {_describe(facts, 'translink_metro')}.",
        f"Translink NI Railways and Enterprise TransXChange zip (NIR): {_describe(facts, 'nir')}.",
    ]


def load_config(path=CONFIG_PATH):
    with open(path) as f:
        return yaml.safe_load(f)


def gather_facts(config):
    """Facts for each role in config["vintage_files"]; absent files give NOT_AVAILABLE."""
    files = config.get("vintage_files") or {}
    facts = {role: file_facts(files[role]) for role in ROLES if role in files}
    if config.get("bus_feed", "regional") == "regional":
        # The 11 regional zips replace the national zip (TASK-26)
        facts["bods"] = regional_facts(config)
    return facts


def regional_facts(config):
    """One combined fact for the BODS regional zips: the SHA-256 of the sorted per-zip
    hashes, the total size and the latest modified date; NOT_AVAILABLE if any zip is unreadable."""
    zip_dir = Path(config.get("eng_bus_timetable_zip_dir",
                              "data/england_bus_timetable/raw/regional"))
    parts = [file_facts(zip_dir / f"{r}.zip") for r in config.get("eng_bus_timetable_regions", [])]
    if not parts or any(p["sha256"] == NOT_AVAILABLE for p in parts):
        return file_facts(zip_dir / "missing.zip")
    digest = hashlib.sha256("".join(sorted(p["sha256"] for p in parts)).encode()).hexdigest()
    return {"sha256": digest, "size_bytes": sum(p["size_bytes"] for p in parts),
            "modified_date": max(p["modified_date"] for p in parts)}


def gather_notes(config=None):
    """Vintage notes from the real input files; absent files are skipped gracefully."""
    try:
        config = config or load_config()
        return vintage_notes(config, gather_facts(config))
    except Exception as exc:  # notes must never stop the outputs being written
        logger.warning("Could not gather data vintage notes: %s", exc)
        return [CAVEAT]
