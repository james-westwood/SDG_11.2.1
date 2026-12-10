# Review of work merged after the M2 gate

- **Scope:** FIX-01..03, TASK-07, TASK-09, TASK-12, TASK-13, TASK-14, TASK-15 (PRs #9 to #17), `m2-end`..`5ec9db2`.
- **Why now:** milestones M3 and M4 cannot finish (TASK-08, 10, 11 wait on manual downloads H1 and H2),
  so this review covers everything finished in M3 to M6 so far.
- **Reviewer:** DeepSeek V4 Pro via opencode, 2026-12-10. The first run (pack with tests and FIX-01)
  timed out after 20 min with no output; the retry used a smaller pack: `uk_table.py`, `qa_checks.py`,
  `station_locations.py`, `sdg_format.py`, an excerpt of `SDG_train_timetable.py`, the real QA report.
  FIX-01 and FIX-03 were therefore not reviewed externally (both passed internal QA and a real-data run).
  Raw output: [post-M2_deepseek_raw.md](post-M2_deepseek_raw.md).
- **Reviewer verdict:** PROCEED WITH CHANGES ("aggregation maths is mostly sound").

## Real-data results at this point

| Check | Result |
|---|---|
| E&W pre-processing after FIX-01 validation | 181,408 OAs, 56,170,927 persons (unchanged), 16:03, peak 0.88 GB |
| Station locations (TASK-07) | 2,629 CRS-keyed stations, unique, all in GB |
| UK table (E&W only) | 45,394 rows; E&W total 56,170,927, 98.07 % served; UK rows blank (Scotland/NI absent) |
| QA checks vs QS303 census | nation +0.169 %; structural checks pass; 36 of 348 LAs outside 0.5 % (mid-2011 vs census day) |
| SDG format | 9,021 rows, no duplicates, values 0-100, xlsx = csv |

## Findings and decisions

| # | Finding (severity) | Verdict | Action |
|---|---|---|---|
| 1 | QA cannot catch a wrong served % (MAJOR) | DEFER | No published UK 11.2.1 figure exists to compare with. Independent hand checks of a few LAs are TASK-H3. |
| 2 | Census reference vs mid-2011 base; 0.5 % arbitrary (MAJOR) | ACCEPT (decision for James) | Raised: compare with the mid-2011 base (exact), or keep census with a wider tolerance. |
| 3 | `uk_table` sums every non-percent measure as people (MAJOR) | ACCEPT | FIX-04: only the count measure is summed; raise on any other measure. |
| 4 | Breakdown labels assumed equal across nations; no per-nation reconciliation (MAJOR) | ACCEPT | FIX-04: reject unknown labels; check each nation's breakdown counts sum to its total before summing to UK. |
| 5 | Stations dropped silently (MAJOR) | PARTLY ACCEPT | No-CRS stations cannot join the timetable anyway. The drops in `SDG_train_timetable.py` (drop_duplicates before the coordinate join, dropna) are original code (errors log #34): logging and counts added to TASK-08. |
| 6 | 98.07 % is not the indicator (no frequency filter, current network) (MAJOR) | ALREADY ADDRESSED | README "Current status" says provisional, all stops; release waits for TASK-08. |
| 7 | QA would merge blank-LA (nation/UK) rows into one pseudo-LA (MAJOR) | ACCEPT | FIX-05: QA ignores blank-LA rows for LA checks and reconciles LA, nation and UK rows when run on the UK table. |
| 8 | No GeoCode; "%" in both Series and Units (MINOR) | DEFER / REJECT | GeoCode needs LA codes in the results (later). "(%)" in Series matches the platform's own files (e.g. "Dwellings (%)"). |
