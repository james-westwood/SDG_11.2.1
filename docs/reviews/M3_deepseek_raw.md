# M3 DeepSeek V4 Pro raw output (partial)

Run 1 (2026-12-11) was cut off during finding 5. Run 2 (continuation) timed out after 1800 s with no output. Text below is run 1, verbatim.

# Independent review — SDG 11.2.1 UK 2011, milestone M3 (highly-serviced filter)

## 1. INDEPENDENT PLAN

Ordered, from highest to lowest value for "v1.0: anyone clones and reproduces, maths/logic correct".

1. **Golden-reference validation of the CIF/GTFS parsers against the official specs, on ~3 real stations.** Goal: prove the column offsets, day-bit, STP indicator and activity codes are right rather than self-consistent. Why now: every headline number is downstream of these parsers, and they cannot be validated by fixtures the author wrote. Entry: raw CIF (`RJTTF045MSN/MCA`) + the CIF/GTFS data dictionaries. Exit: hand-verified hour-coverage on 3 stations (one busy terminus, one 2-hourly rural, one suffixed-TIPLOC station) agrees with a human-readable timetable. Effort 4–6 h. Fail mode: the human-readable source disagrees for a reason (e.g., bank-holiday or engineering works) that isn't a code bug.

2. **Join-coverage logging + assertion (bus and rail).** Goal: make silent joins loud. Add a check that reports how many NaPTAN bus ATCOCodes match GTFS `stop_id` (broken if leading zeros differ) and how many serviced MCA TIPLOCs have no exact MSN TIPLOC match (broken by the location suffix). Why now: a smooth 70.55% hides a partial join. Exit: match rates logged and within a plausible range; any serviced TIPLOC without an MSN match is reported. Effort 2 h.

3. **Sensitivity analysis of the hour window (06 start, and "every hour" strictness).** Goal: quantify how much of the low town figures is the definition, not the data. Recompute with 07–19 (13 h), 08–18 (11 h), and ≥2/hour-peak variants; report stops failing *only* the 06 hour. Why now: this decides the two decisions the human must make (below) with data instead of opinion. Exit: a one-page table. Effort 3 h.

4. **Cold-clone reproducibility run.** Goal: prove "anyone can clone." Refill the CI/Actions, document the manual CIF download + `station_locations.csv` build step. Why now: v1.0's promise is the aim. Exit: fresh clone → same 70.55% within tolerance. Effort 4 h. Fail mode: the licensed CIF simply can't be shipped, so "clone and reproduce" is conditional — needs a written runbook.

5. **Fix the confirmed logic deviations (pick-up type, whole-UID STP), then release ceremonies.** Goal: close the known biases before tagging v1.0. Effort 4 h.

CUT/DEFER: Scotland & NI (out of scope), buffer tuning, walking-network/origins (method changes), disability-rescale discussion.

## 2. ATTACK ON THE AUTHOR'S PLAN AND RESULTS

### Finding 1 — TIPLOC location suffix silently drops serviced stations (rail join)
**VERIFIED that the mismatch exists; INFERRED that it drops stations.**

The MCA location field is read as 8 chars, `tiploc_code = line[2:10].strip()` (time_table_utils.py:310, 315, 320). The MSN TIPLOC is read as 7 chars, `tiploc_code = line[36:43].strip()` (:193). The 8th char of the MCA location is the timing-point *suffix*; nothing anywhere strips it. `serviced` is a set of these MCA codes; its consumers compare against MSN base TIPLOCs: `stations["tiploc_code"].isin(serviced)` (:620) and `msn_df["tiploc_code"].isin(serviced_tiplocs)` (:549). A station whose schedule calls carry a suffix (e.g. a terminating platform TIPLOC `XXXXXXX1` vs base `XXXXXXX`) fails both, and is dropped at the inner merge with NaPTAN (:625), with no log. Concrete failure: one such station per hour — its NaPTAN RLY stop is excluded from `train_highly_serviced_stops.feather`, so everyone within 1 km of it is counted unserved, biasing the figure down. Severity MAJOR, confidence MEDIUM (whether suffixed codes actually occur for passenger stations is not provable from the pack). Fix: strip the suffix (`tiploc[:7]` right-stripped, or drop the trailing char) consistently on the MCA side, or confirm with real data that no serviced code lacks an exact MSN match.

### Finding 2 — STP resolution groups by UID only; cancels/overlays a whole UID, not the schedule they refer to
**VERIFIED.**

`resolve_stp_schedules` (:343–358) computes `best = rank.groupby(schedules_df["uid"]).transform("min")`. Any `C` anywhere under a UID removes *every* schedule with that UID; any `O`/`N` replaces *every*. CIF STP `C`/`O`/`N` are meant to reference a specific schedule (matching dates and days), not the whole UID. Example: a UID that runs two physical trains on the date (two portions), one portion cancelled by a `C` → both trains drop → undercount of rail departures and, later, of stations. Second-order: the docstring (:346–347) says "N counts on its own" while the code makes `N` beat `P` (STP_PRECEDENCE :204, and `best != C` gate at :357). The limitation is *written down* (limitations.md:109–120) but "documented" is not "correct" for a release whose stated bar is "maths and logic must be correct". Severity MAJOR, confidence HIGH that the code does what I describe. Fix: either match STP to the referenced schedule or, if the CIF spec truly supports only UID-level STP for these files, fix the docstring and confirm the RDG semantics — do not leave the code/limitation/docstring in three-way disagreement.

### Finding 3 — Bus ignores `pickup_type`; set-down-only stops count as departures
**VERIFIED from code; bias direction INFERRED (overcount).**

`read_stop_times_filtered` reads only `trip_id, stop_id, departure_time` (:460); `bus_highly_serviced_stops` never reads `pickup_type` (limitations.md:102–107 admits this). The rail definition carefully distinguishes pick-up (T/TB/U) from set-down (D) and terminus (TF) – time_table_utils.py:365–388 – but the bus side has no equivalent. Concrete failure: a Route terminus where buses set down (`pickup_type=1`) but never pick up, with a set-down in every hour, passes the test and marks its surrounding OA served. This biases the headline *up* and directly contradicts the definition ("departure" = boardable). Severity MAJOR, confidence HIGH on the code; MEDIUM that BODS actually populates `pickup_type=1` at termini. Fix: read `pickup_type` and count only 0 (regular pick-up).

### Finding 4 — CIF column offsets are unverifiable from the pack, and the fixtures cannot catch an error
**INFERRED (cannot be verified); the tests are tautological.**

`extract_mca` depends on fixed offsets: STP at `line[79:80]` (:278), activity at `line[29:41]` (LO), `line[42:54]` (LI), `line[25:37]` (LT) (:180,184,190). If the STP indicator were at column 79 not 80, every STP classification shifts. The fixtures (`tests/fixtures/timetable_fixture.py`, `naptan_rail_910_fixture.xml`) are built by the same author to match the code's parsing, so an offset bug is invisible. The pack contains no CIF data dictionary and no verbatim-spec sample. Severity MAJOR (if wrong, broad silent bias), confidence LOW that they are wrong (they look consistent with standard CIF: LO/LI/LT time/activity columns match the usual 80-column layout). Fix: paste 2–3 lines verbatim from the RDG CIF specification into the tests, and do the golden-reference check (plan step 1).

### Finding 5 — The hour window starting at 06:00 is defensible as "the kept definition" but not as UN practice, and it likely drives the low town figures
**VERIFIED the rule; INFERRED it explains the towns.**

The rule is "≥1 departure in every clock hour 06…19" (config.yaml:46–47 → `highly_serviced_ids` `between(early, late-1)` :410, `needed=14` :414). This *is* a faithful implementation of the inherited definition. It is *not* what UN SDG 11.2.1 metadata operationalises (the metadata is loose on frequency; the original ONS method used a different high-frequency test). The author's own suspicion (BRIEF.md:44–45) is very likely correct: a market town whose first bus is 07:xx and last is 18:xx fails only the 06 hour and collapses. This is a *method* question (I flag, not fix), but it is the single most likely reason the headline reads 70.55 % and is not plausible-looking. Severity MAJOR, confidence HIGH. Fix (as decision, section
