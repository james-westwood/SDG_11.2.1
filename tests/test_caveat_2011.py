"""The 2011-vintage notes carry their own caveat; the 2026-network caveat is for the current vintage only."""
import data_vintage as dv

CFG = {"timetable_date": "2011-10-05", "ni_rail_timetable_date": "2026-12-02", "input_vintage": "2011"}


def test_2011_notes_start_with_the_2011_caveat():
    notes = dv.vintage_notes(CFG, {})
    assert notes[0] == dv.CAVEAT_2011
    assert notes[0].startswith("Caveat:")
    assert dv.CAVEAT not in notes
    assert "December 2026" not in notes[0]
    assert "Northern Ireland" in notes[0]


def test_current_notes_still_start_with_the_2026_caveat():
    cfg = {**CFG, "input_vintage": "current", "timetable_date": "2026-12-16"}
    assert dv.vintage_notes(cfg, {})[0] == dv.CAVEAT
