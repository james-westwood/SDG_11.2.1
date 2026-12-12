# Mistakes found in the original code

A running log of errors found in the inherited ONS code (and its unfinished #443 branch) while
bringing it to v1.0. Each entry gives where it was, what was wrong, what it did to the results, and
the task that fixed it. "Effect on results" matters most: it says whether figures produced by the
old code would have been wrong.

Started 2026-12-10 at James's request. Add to it whenever a task finds another one.

## Calculation (affects the indicator)

| # | Where | Mistake | Effect on results | Fixed in |
|---|-------|---------|-------------------|----------|
| 1 | `SDG_eng_wales.py` LA loop | Stops were clipped to the LA polygon (`find_points_in_poly(stops_geo_df, la_poly)`) before buffering. | A centroid near an LA boundary was not served by a stop just over the boundary. Against the method ("inside *any* buffer"); understated access in boundary OAs. | TASK-05 |
| 2 | `SDG_eng_wales.py` LA loop | Per-LA figures used the whole `ew_df`: `gpd.GeoDataFrame(ew_df…)`, `full_pop = ew_df.pop_count.sum()`, `pop_df=ew_df` in every disaggregation. | Every LA's totals and breakdowns were computed over all of England & Wales, not the LA. | TASK-05 |
| 3 | `data_transform.served_proportions_disagg` | Every column other than male/female took its denominator from `pop_count`. | Age-band and disability proportions were divided by the whole LA population, not the band's own population: badly understated. | TASK-05 (replaced) |
| 4 | `time_table_utils.filter_stops` | `(stops_df["Status"] is None)` is always `False`. | Stops with no Status were dropped, against the docstring ("keep active, pending or new"). | TASK-05 |
| 5 | `SDG_eng_wales.py` (stops) | NaPTAN stops were not filtered by Status on the all-stops path. | Inactive and deleted stops counted as serving people: overstated access. | TASK-05 |
| 6 | `eng_wales_pre_process.py` | `highly_serviced_train_stops = highly_serviced_bus_stops[column_filter]`. | Bus stops were relabelled as train stations and real stations were dropped: 1000 m buffers around bus stops and missing rail coverage. | TASK-04 |
| 7 | `eng_wales_pre_process.py` final merge | Disability (QS303) was read but never joined to `ew_df`. | No disability breakdown in the joined table. | TASK-04 |
| 8 | `eng_wales_pre_process.py` | `how='right'` merge on the LA *name*. | Added rows for LAs with no OAs; any name mismatch (case, spacing) dropped OAs silently. | TASK-04 |
| 9 | `SDG_eng_wales.py` | LAs selected with `str.contains(name)`. | An LA name contained in another pulled in extra polygons. | TASK-05 |
| 10 | `pop_estimates_cloud_pre_process.py` (#443) | `age_pop_by_sex` returned `(male, female, persons)` but `main()` unpacked `(persons, male, female)`. | Persons, Males and Females sheets would have been written under the wrong names. | TASK-03 |
| 11 | `data_output.reshape_for_output` | `df["variable"].replace(..., inplace=True)` on a column is a silent no-op under pandas copy-on-write. | Output Series read "Percentage served/unserved" instead of "Served/Unserved". | TASK-05 |

## Data loading and plumbing (crashes or silent misreads)

| # | Where | Mistake | Effect | Fixed in |
|---|-------|---------|--------|----------|
| 12 | `pop_estimates_cloud_pre_process.py` | Picked the 2011 table by list index (`yearly_table_names[9]`). | Wrong year if sheet order differs. ONS sheet names also differ in case between files (`Wales_2011`, `north_east_2011`). | TASK-03 |
| 13 | same | DuckDB `LIKE '%\_2011'` with no `ESCAPE` clause. | Matched nothing. | TASK-03 |
| 14 | same | `pd.ExcelFile` on the .xls files parses every sheet of a workbook. | 20 GB RSS; the OOM killer took the terminal (2026-12-09). | TASK-03 (xlrd `on_demand`, one sheet at a time) |
| 15 | same | Module-level `bucket = GCPBucket()`. | Import failed without credentials; the bucket is deleted. | TASK-03 |
| 16 | `data_ingest.get_whole_nation_pop_df` | `["OA11CD","All Ages"].append(...)` returns `None`, so `usecols` was ignored; the filename regex can't match `pop_estimate_2011.xlsx`; it writes a feather cache under `data/`. | Read every column; could not find the 2011 file; stale-cache risk. | TASK-04 (bypassed; helper now unused) |
| 17 | `eng_wales_pre_process.py` | `ul_la_file = dvc.uppercase_column_names(...)`: the function works in place and returns `None`. | Crash. | TASK-04 |
| 18 | `eng_wales_pre_process.py` | Merges left both `LAD11CD_pop` and `LAD11CD_la`. | No single `LAD11CD` column downstream. | TASK-04 |
| 19 | `data_transform.py` | `from convertbng.util import convert_bng`; convertbng 2.x moved it to `cutil`. | Import error (dependency drift, not a logic error). | TASK-04 |
| 20 | `main.py` | Ran timetables and all three countries unconditionally at import, with bucket downloads. | No way to run E&W alone; importing ran the pipeline. | TASK-06 |
| 22 | `data_ingest.persistent_exists` / `read_file_if_exists` | Runs `os.chdir(CWD)` on every call; `get_stops_file` ignores its `dir` argument and hard-codes `os.getcwd()/data/stops/Stops.feather`. | Relative paths resolve against the start-up directory, not the caller's; made a test read real data. | TASK-05 (callers resolve paths first); the chdir itself is still there |
| 23 | `eng_wales_pre_process` (boundaries, lookup) | `drop_duplicates('OA11CD')` keeps the first row of a duplicated OA. | A duplicate with a different LAD is silently resolved to whichever row comes first. | FIX-01 |
| 24 | `eng_wales_pre_process._build_parts` | Centroid, RUC11, QS303 and LA-name merges have no `validate`. | A duplicate OA in any of them multiplies rows: population counted twice. | FIX-01 |
| 25 | `eng_wales_pre_process.load_urb_rur` | Anything not in the urban code list maps to "rural", including a null RUC11 code; an OA absent from RUC11 gets NaN and falls out of both Urban and Rural. | Missing codes are counted as rural, or dropped from the urban/rural breakdown. | FIX-01 |
| 26 | `eng_wales_pre_process._build_parts` | Centroid CRS is overwritten with `config["default_crs"]`, never checked. | A centroid file in another CRS would be relabelled, not reprojected: every distance wrong. | FIX-01 |
| 27 | `eng_wales_pre_process.load_urb_rur` | dtype key `RU11CD`; the column is `RUC11CD`. | dtype not applied (harmless). | FIX-01 |
| 28 | `pop_estimates_pre_process.age_pop_by_sex` | Persons uses `Sex IN (1, 2)`; the sex tables use `Sex = 1` / `Sex = 2`. | Any other Sex code is silently dropped from every table. | FIX-01 |
| 29 | `pop_estimates_pre_process` | An OA in two regional files is summed. | Double-counted population, no error. | FIX-01 |
| 30 | `data_transform.disab_disagg` (Scotland/NI path) | Non-disabled = `pop_count - disabled`, and both are rescaled as `round(pop_count * census_share)`. | Different base from E&W; if census disabled exceeds the OA estimate, the share is > 1 and non-disabled goes negative. Unverified on real data. | Scotland no longer calls `disab_disagg` (TASK-10); NI still does, open (TASK-11) |
| 31 | `data_transform.disab_disagg` | `.astype(int)` after 0/0 when an OA has `pop_count` 0. | Crash. | Scotland no longer calls `disab_disagg` (TASK-10); NI still does, open (TASK-11) |
| 32 | `data_sources.md` | `station_locations.csv` described as keyed on TIPLOC; `SDG_train_timetable.py` joins MSN `crs_code` to `station_code`. | Anyone rebuilding the lost file from the docs would key it wrongly: every station gets NaN coordinates. | TASK-07 |
| 33 | `SDG_train_timetable.py` | `config['station_locations']` builds a path, then `'station_locations.csv'` is hard-coded again. | Config value ignored. | open |
| 34 | `SDG_train_timetable.py` | `msn_df.drop_duplicates(subset=['crs_code'])` keeps an arbitrary TIPLOC per CRS ("tiploc_code is unique, but crs_code isnt"). | The kept TIPLOC may not be the one with services: a station could drop out of the highly-serviced set. | TASK-08 (keeps the TIPLOC with services; logs dropped rows) |
| 35 | `SDG_northern_ireland.py` | Never calls `do.reorder_final_df` and has no urban/rural split, so its CSV lacks the `Urban/Rural` column the E&W and Scotland outputs have. | Outputs could not be combined into one UK table. | TASK-12 (column added blank) |
| 21 | `scripts/fetch_data.py` `_get` | Sleeps after the final 429 too. | Up to ~630 s wasted before raising. | open (minor) |
| 36 | `time_table_utils` hourly test, as in `SDG_bus_timetable.py` and `SDG_train_timetable.py` (`pivot_table(...)` then `(> 0).all(axis=1)`) | `pivot_table` has one column per hour that some stop departs in. If no stop departed in an hour, that column was missing, and the `.all(axis=1)` test never checked that hour. | Stops with a gap in service passed the test, so the filter was looser than the method. | TASK-08 (hours are checked explicitly, so a missing hour fails) |
| 37 | `SDG_train_timetable.py` | Only activity `T` was kept (`mca_stop_df['activity_type'] == 'T'`). Origin calls (`TB`) and pick-up only calls (`U`) were dropped. | Stations where trains start were not counted, and pick-up only stops were missed: access understated. | TASK-08 (`TB`, `T` and `U` count) |
| 38 | `time_table_utils.extract_mca`, `SDG_train_timetable.py` | CIF STP indicators and date ranges were ignored. Cancelled schedules (`C`) were still counted. Overlays (`O`) were added on top of the permanent schedule (`P`). Schedules valid only for one date, or expired, were counted for every Wednesday in the general day filter. | Services that did not run on the test date were counted, and overlays were double counted: access overstated. | TASK-08 (STP precedence and the test date; see the limitations page for the open questions) |
| 39 | `SDG_bus_timetable.py` | The default (`general`) day filter kept any trip whose calendar weekday flag was 1. The calendar start and end dates were not checked, and `calendar_dates.txt` was never read. | Services outside their date range were counted, and holiday additions and removals were ignored: access overstated for those dates. | TASK-08 (date range and `calendar_dates` applied) |
| 40 | `time_table_utils.filter_timetable_by_day` | Called `logger(...)` instead of `logger.info(...)` in four places. | A `TypeError` when the function ran (the `exact` day filter). The default setting never reached it, so the bug was latent. | TASK-08 (`logger.info`; the pipeline no longer calls the function) |
| 44 | `SDG_bus_timetable.py` (bus stop times) | Original bus code counted every `stop_times` call as a departure, ignoring `pickup_type`. | Set-down-only calls (pickup_type 1) counted as boardable: bus stops overstated. Headline 70.55 % → 70.05 %. | FIX-08 |
| 41 | `data_ingest.read_scottish_age` | `pd.read_csv(..., skiprows=4)` then `iloc[1:-4]`. pandas had already skipped the blank lines, so the cut dropped the last real output area (S00135306). Counts stayed strings, with `-` for zero. | The last Scottish output area (87 people) was missing from the age table. String counts also break any sum. | TASK-16 (`skipfooter=4`, `iloc[1:]`, `-` read as 0) |
| 42 | `SDG_scotland.py` age merge | The age table is joined to the population table by row position (`left_index=True`, `right_index=True`), not by OA code. | Right only while both tables have the same rows in the same order. A row dropped from one (see 36) moves every later area's ages onto the wrong OA. Not fixed in TASK-16; flagged for TASK-10. | Fixed in TASK-10: Scotland joins the age table by OA code. |
| 43 | `SDG_scotland.py`, `SDG_northern_ireland.py` QS303 reads | Disability reads were inline, with `drop_lst` and rename dictionaries keyed on the long nomis-style header text (e.g. "Disability: Day-to-day activities limited a lot; measures: Value"). | Any change to the publisher's header wording left the columns unrenamed, so the disability breakdown could not be found. NRS and NISRA headers differ from the old text. | TASK-16 (`read_disability_scotland`, `read_disability_ni`) |
| 45 | `time_table_utils.extract_mca` | Read the location as columns 3-10, which includes the CIF location suffix (8th character). | Repeat-visit calls (suffix `2` or `3`, a circular route calling at the same station twice) never matched a station, so those departures were lost. Stripping it adds 1 station (Mottisfont & Dunbridge). | FIX-07 (+1 station) |
| 46 | `data_ingest.grab_zip` | No `raise_for_status` and no retry; the zip was streamed straight to its final path. | An HTTP error page could be saved as the zip. A dropped connection lost the whole 1.6 GB BODS download (happened 2026-12-11). | FIX-09 (`raise_for_status`, 3 attempts with backoff, rename only after a complete download) |
| 47 | `eng_wales_pre_process.load_stops` | The train frame's `crs_code` was not renamed to `station_code`, although the bus frame's columns were. | A fresh clone crashed with `KeyError: 'station_code'` once both highly serviced feathers existed. | TASK-20 |
| 48 | `SDG_scotland.py` (original) | OAs were joined to councils through a postcode lookup, `PCD_OA_LSOA_MSOA_LAD_NOV21_UK_LU.csv` (postcode to 2011 OA to 2021 LAD). | The lookup missed 222 OAs, with 17,179 people (0.3 % of Scotland). Those OAs had no council, so they could not be placed in any council's figures. | TASK-10 (NRS 2011 Census Index, all 46,351 OAs) |
| 49 | `SDG_northern_ireland.py` (whole module) | No `if __name__ == "__main__"` guard. The whole pipeline ran on import: it read the inputs, downloaded the shapefiles, picked one local authority with `random.choice` (`ni_auth = [random_la]`) and wrote the output for that one area. | Importing the module ran a full calculation with network downloads, and the output covered one random local authority, not Northern Ireland. | TASK-11 (`main()` behind a `__main__` guard, `--las` and `--output` options) |

## Found, not yet fixed

- **Joins without duplicate guards** (`eng_wales_pre_process._build_parts`): no `validate="m:1"`, so a repeated OA11CD in RUC11, QS303 or the boundaries CSV would duplicate an OA silently. None in the real data today (181,408 unique). For the M2 review.
- **Duplicate OAs across regional population files, and Sex codes other than 1 or 2**, are not rejected in `pop_estimates_pre_process`. Not present in the real data. For the M2 review.
- **Stale outputs reused by `main.py`**: pre-processing is skipped whenever `ew_df.geojson` exists, even if the population workbook was rebuilt after it. For the M2 review.
- **Tram capacity** (PLT/TMU/MET treated as high capacity) is a method question, not a mistake: see TASK-R1.
