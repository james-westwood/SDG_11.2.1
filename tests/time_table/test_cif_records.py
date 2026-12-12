"""FIX-07: CIF records built character for character from the RDG / Network Rail CIF End User
Specification (80-character records), synthetic data only.

Column layout relied on (1-based positions, as in the specification):

  BS  Basic Schedule
      record identity 1-2 ("BS") | transaction type 3 (N/R/D) | train UID 4-9
      | date runs from 10-15 (yymmdd) | date runs to 16-21 (yymmdd) | days run 22-28 (Mon..Sun)
      | bank holiday running 29 | train status 30 | train category 31-32 | train identity 33-36
      | headcode 37-40 | course indicator 41 | service code 42-49 | portion id 50
      | power type 51-53 | timing load 54-57 | speed 58-60 | operating chars 61-66
      | train class 67 | sleepers 68 | reservations 69 | connect indicator 70
      | catering code 71-74 | service branding 75-78 | spare 79 | STP indicator 80 (P/O/N/C)
  LO  Location Origin
      "LO" 1-2 | location 3-10 (TIPLOC 3-9 + suffix 10) | scheduled departure 11-15
      | public departure 16-19 | platform 20-22 | line 23-25 | engineering allowance 26-27
      | pathing allowance 28-29 | activity 30-41 | performance allowance 42-43 | spare 44-80
  LI  Location Intermediate
      "LI" 1-2 | location 3-10 (TIPLOC 3-9 + suffix 10) | scheduled arrival 11-15
      | scheduled departure 16-20 | scheduled pass 21-25 | public arrival 26-29
      | public departure 30-33 | platform 34-36 | line 37-39 | path 40-42 | activity 43-54
      | engineering allowance 55-56 | pathing allowance 57-58 | performance allowance 59-60
      | spare 61-80
  LT  Location Terminating
      "LT" 1-2 | location 3-10 (TIPLOC 3-9 + suffix 10) | scheduled arrival 11-15
      | public arrival 16-19 | platform 20-22 | path 23-25 | activity 26-37 | spare 38-80

The current code reads LI departure from 16-19 (4 characters, ignoring the half-minute 'H' in
column 20); the tests are consistent with that.
"""
import datetime

import pandas as pd
import pytest
import yaml

from time_table import time_table_utils as ttu

START, END, WEEKDAYS = "261201", "270301", "1111100"
TARGET = datetime.date(2026, 12, 16)  # Wednesday


def _put(fields):
    """Place (first_col, text) fields into an 80-character record (1-based columns)."""
    rec = [" "] * 80
    for col, text in fields:
        for i, ch in enumerate(text):
            rec[col - 1 + i] = ch
    out = "".join(rec)
    assert len(out) == 80
    return out


def location(tiploc, suffix=" "):
    """Spec location field: 7-character TIPLOC (cols 3-9) + suffix (col 10)."""
    assert len(tiploc) <= 7 and len(suffix) == 1
    return tiploc.ljust(7) + suffix


def bs(uid, stp="P", days=WEEKDAYS, start=START, end=END, txn="N"):
    return _put([(1, "BS"), (3, txn), (4, uid), (10, start), (16, end), (22, days),
                 (30, "P"), (31, "OO"), (33, "2C01"), (80, stp)])


def lo(tiploc, hhmm, suffix=" ", activity="TB"):
    return _put([(1, "LO"), (3, location(tiploc, suffix)), (11, hhmm + " "), (16, hhmm),
                 (20, "1  "), (30, activity)])


def li(tiploc, hhmm, suffix=" ", activity="T"):
    return _put([(1, "LI"), (3, location(tiploc, suffix)), (11, hhmm + " "), (16, hhmm + " "),
                 (26, hhmm), (30, hhmm), (34, "2  "), (43, activity)])


def lt(tiploc, hhmm, suffix=" ", activity="TF"):
    return _put([(1, "LT"), (3, location(tiploc, suffix)), (11, hhmm + " "), (16, hhmm),
                 (20, "3  "), (26, activity)])


def _write(tmp_path, lines):
    msn = tmp_path / "T.MSN"
    mca = tmp_path / "T.MCA"
    msn.write_text("  FILE-SPEC=05 1.00 01/12/26 18.00.00   1\n"
                   + "A" + " " * 4 + "Alpha Town".ljust(26) + " " * 5 + "AAAA".ljust(7)
                   + " " * 6 + "AAA".ljust(3) + " " * 20 + "\n")
    mca.write_text("\n".join(["HDTPS.UCFCATE.PD2612011112202518TPS.UCFCATE.PD261130  FA261201270301"
                              .ljust(80)] + lines + ["ZZ".ljust(80)]) + "\n")
    return str(msn), str(mca)


@pytest.fixture
def config():
    with open("config.yaml", encoding="utf-8") as fh:
        cfg = yaml.safe_load(fh)
    cfg.update(early_timetable_hour=6, late_timetable_hour=20, timetable_day="wednesday",
               day_filter="general", timetable_date="2026-12-16")
    return cfg


LOCS = pd.DataFrame({"station_code": ["AAA"], "latitude": [51.0], "longitude": [-3.0]})
NAPTAN = pd.DataFrame({"ATCOCode": ["9100AAAA"], "NaptanCode": [None], "Easting": [400000.0],
                       "Northing": [300000.0], "StopType": ["RLY"]})


def _serviced(tmp_path, config, lines):
    msn, mca = _write(tmp_path, lines)
    out = ttu.train_highly_serviced_stops(msn, mca, LOCS, NAPTAN, config)
    return list(out["crs_code"])


def _train(n, calls):
    """LO ORIGIN -> LI calls (list of (tiploc, hhmm, suffix, activity)) -> LT ENDX."""
    first = calls[0][1]
    lines = [bs(f"C{n:05d}"), lo("ORIGIN", first)]
    lines += [li(t, h, s, a) for t, h, s, a in calls]
    lines.append(lt("ENDX", calls[-1][1]))
    return lines


HOURS = list(range(6, 20))


# ---- record construction guard -----------------------------------------------------------------

def test_records_are_exactly_80_characters_and_fields_sit_where_the_spec_says():
    recs = [bs("C00001", "O"), lo("AAAA", "0600", "2"), li("AAAA", "0700", "2"),
            lt("AAAA", "0800", "3")]
    assert all(len(r) == 80 for r in recs)
    assert recs[0][79] == "O" and recs[0][3:9] == "C00001" and recs[0][9:15] == START
    assert recs[1][2:10] == "AAAA   2" and recs[1][10:14] == "0600" and recs[1][29:31] == "TB"
    assert recs[2][2:10] == "AAAA   2" and recs[2][15:19] == "0700" and recs[2][42:44] == "T "
    assert recs[3][2:10] == "AAAA   3" and recs[3][15:19] == "0800" and recs[3][25:27] == "TF"


# ---- extract_mca: TIPLOC is 7 characters, suffix is not part of it -----------------------------

@pytest.mark.parametrize("suffix", ["2", "3"])
def test_extract_mca_tiploc_has_no_suffix_for_lo_li_lt(tmp_path, suffix):
    lines = [bs("C00001"), lo("AAAA", "0600", suffix), li("AAAA", "0700", suffix),
             lt("AAAA", "0800", suffix)]
    _, mca = _write(tmp_path, lines)
    _, stops = ttu.extract_mca(mca, TARGET)
    assert [s[2] for s in stops] == ["AAAA", "AAAA", "AAAA"]


def test_extract_mca_seven_character_tiploc_is_kept_whole(tmp_path):
    _, mca = _write(tmp_path, [bs("C00001"), lo("ABCDEFG", "0600", "2"), lt("HIJKLMN", "0700")])
    _, stops = ttu.extract_mca(mca, TARGET)
    assert [s[2] for s in stops] == ["ABCDEFG", "HIJKLMN"]


# ---- highly serviced through suffixed calls ----------------------------------------------------

def test_station_visited_twice_by_one_train_counts_both_hours(tmp_path, config):
    lines = []
    for n, h in enumerate(range(6, 20, 2)):
        lines += _train(n, [("AAAA", f"{h:02d}10", " ", "T"), ("MIDDLE", f"{h:02d}30", " ", "T"),
                            ("AAAA", f"{h + 1:02d}10", "2", "T")])
    assert _serviced(tmp_path, config, lines) == ["AAA"]


def test_station_served_only_by_suffixed_calls_is_highly_serviced(tmp_path, config):
    lines = []
    for n, h in enumerate(HOURS):
        lines += _train(n, [("AAAA", f"{h:02d}15", "2", "T")])
    assert _serviced(tmp_path, config, lines) == ["AAA"]


def test_suffix_3_counts_too(tmp_path, config):
    lines = []
    for n, h in enumerate(HOURS):
        lines += _train(n, [("AAAA", f"{h:02d}15", "3", "T")])
    assert _serviced(tmp_path, config, lines) == ["AAA"]


def test_suffixed_lo_origin_tb_counts_as_departure(tmp_path, config):
    lines = []
    for n, h in enumerate(HOURS):
        lines += [bs(f"C{n:05d}"), lo("AAAA", f"{h:02d}15", "2"), lt("ENDX", f"{h:02d}45")]
    assert _serviced(tmp_path, config, lines) == ["AAA"]


def test_suffixed_call_with_set_down_only_does_not_count(tmp_path, config):
    lines = []
    for n, h in enumerate(HOURS):
        act = "D" if h == 12 else "T"
        lines += _train(n, [("AAAA", f"{h:02d}15", "2", act)])
    assert _serviced(tmp_path, config, lines) == []


def test_suffixed_calls_with_only_set_down_never_count(tmp_path, config):
    lines = []
    for n, h in enumerate(HOURS):
        lines += _train(n, [("AAAA", f"{h:02d}15", "2", "D")])
    assert _serviced(tmp_path, config, lines) == []


def test_suffixed_lt_terminating_call_is_not_a_departure(tmp_path, config):
    lines = []
    for n, h in enumerate(HOURS):
        lines += [bs(f"C{n:05d}"), lo("ORIGIN", f"{h:02d}05"), lt("AAAA", f"{h:02d}15", "2")]
    assert _serviced(tmp_path, config, lines) == []


# ---- BS STP indicators through resolve_stp_schedules (regression guard) ------------------------

def _resolve(tmp_path, bs_lines):
    lines = []
    for b in bs_lines:
        lines += [b, lo("ORIGIN", "0600"), lt("ENDX", "0700")]
    _, mca = _write(tmp_path, lines)
    schedules, _ = ttu.extract_mca(mca, TARGET)
    df = pd.DataFrame(schedules, columns=["schedule_id", "uid", "stp"])
    return list(ttu.resolve_stp_schedules(df)["stp"]) if len(df) else []


def test_bs_stp_indicator_is_read_from_column_80(tmp_path):
    lines = []
    for n, stp in enumerate("POCN"):
        lines += [bs(f"C0000{n}", stp), lt("ENDX", "0700")]
    _, mca = _write(tmp_path, lines)
    schedules, _ = ttu.extract_mca(mca, TARGET)
    assert [s[2] for s in schedules] == ["P", "O", "C", "N"]


def test_stp_p_alone_stands(tmp_path):
    assert _resolve(tmp_path, [bs("C00001", "P")]) == ["P"]


def test_stp_o_replaces_p(tmp_path):
    assert _resolve(tmp_path, [bs("C00001", "P"), bs("C00001", "O")]) == ["O"]


def test_stp_n_alone_stands(tmp_path):
    assert _resolve(tmp_path, [bs("C00001", "N")]) == ["N"]


def test_stp_c_removes_the_uid(tmp_path):
    assert _resolve(tmp_path, [bs("C00001", "P"), bs("C00001", "C")]) == []


def test_stp_c_beats_o_and_p(tmp_path):
    assert _resolve(tmp_path, [bs("C00001", "P"), bs("C00001", "O"), bs("C00001", "C")]) == []


def test_stp_c_for_one_uid_leaves_another_uid(tmp_path):
    got = _resolve(tmp_path, [bs("C00001", "P"), bs("C00001", "C"), bs("C00002", "P")])
    assert got == ["P"]
