# Roadmap to v1.0

## The finish point

**v1.0 is done when a stranger can clone this repo, follow the README, and produce
the UK's figures for SDG indicator 11.2.1 for 2011, checked and released.**

The UK has never published this indicator: <https://sdgdata.gov.uk/11-2-1/> still says
"There is no data for this indicator yet". v1.0 produces figures good enough to fill
that page.

Concretely, all of these are true:

1. **Runs from a clean clone.** `scripts/fetch_data.py` plus the manual downloads in
   `data_sources.md`, then one documented command, with no cloud bucket and no credentials.
2. **Covers the UK.** England & Wales, Scotland and Northern Ireland, at output area /
   small area level.
3. **Calculates the indicator as the UN defines it.** Proportion of population within
   500 m of a low-capacity stop or 1 km of a high-capacity stop, counting only
   **highly serviced** stops (timetable frequency: a departure in every clock hour
   06:00–19:59 on one weekday; a team choice, not in the UN core definition). Trams, metro
   and light rail are low capacity (500 m) everywhere for v1.0. Ferries and airports are never counted.
4. **Has all the breakdowns:** sex, age, disability, urban/rural, and by local authority.
5. **Is checked.** Totals reconcile with census population; results are sanity-checked
   against the EU/UN methods and explained where they differ (`docs/comparison_to_EU_method.md`).
6. **Is released.** Output tables in the SDG data team format (Excel + CSV), docs site
   published, and git tag `v1.0`.

**Calculation year: 2011.** Every population, boundary and census input is from the
2011 census, and the 2011 files are the ones the code was written against.

**Headline network (decided 2026-12-19):** the 2011 network. Great Britain uses the DfT NPTDR
October 2011 stops and timetables (sample week 3 to 9 October 2011, test Wednesday 5 October 2011).
The 2026 network result is shown beside it, labelled. Northern Ireland has no 2011 timetable and uses
2026 Translink data in both.

**Known caveat to state in the release:** the population is 2011 in both networks. On the 2026 network
the stops and timetables are current data, so that result is "2011 population against today's network".
The 2011 network is a single October 2011 sample week, with the gaps listed in
[docs/limitations.md](docs/limitations.md). Neither is 2011 access.

### Out of scope for v1.0

- Other years, including Census 2021 (v1.1)
- Speed: SQL/DuckDB everywhere, vectorised calculation (v1.3)
- Network walking distance instead of straight-line buffers (v1.2)
- The ML extension ideas in the portfolio note

## Milestones

Issue numbers are the original ONS ones (rebuilt list in the vault note "SDG 11.2.1 - Rebuilt Issue List").

### M0: Recover (done 2026-12-09)

- [x] Final ONS master + history restored to `james-westwood/SDG_11.2.1`
- [x] #443 unmerged branch recovered from Software Heritage and fast-forwarded into master
- [x] Issue list rebuilt from branch names, merge commits and notification emails
- [x] Data sources mapped (`data_sources.md`); `scripts/fetch_data.py` rebuilds the automatic part
- [x] Runs without the deleted GCP bucket (`cloud_local: "local"`, lazy bucket)

### M1: All input data in place (done)

- [x] `scripts/fetch_data.py --check` shows everything automatic present
- [x] Manual downloads for Scotland and Northern Ireland (TASK-H2)
- [x] Rail timetable (CIF) from the Rail Data Marketplace (TASK-H1, release RJTTF045)
- [x] `station_locations.csv` rebuilt (TASK-07)
- [x] Dead OpenDataNI links replaced (NI bus data now from Translink TransXChange, TASK-22)

### M2: England & Wales, 2011, end to end (#419, #443) (done, reviewed: docs/reviews/M2.md)

- [x] Finish `pop_estimates_pre_process.py` (renamed, no cloud)
- [x] `eng_wales_pre_process.py` runs and writes `data/eng_wales_preprocessed/`
- [x] `SDG_eng_wales.py` writes the E&W results table

### M3: Highly serviced stops (#330) (done, reviewed: docs/reviews/M3.md, external review partial)

- [x] Bus timetable pipeline builds `bus_highly_serviced_stops`
- [x] Train timetable pipeline builds `train_highly_serviced_stops`
- [x] E&W uses only highly serviced stops, with a switch to compare against all stops

E&W headline (2011 network, test 5 October 2011): 77.35 % served. 2026 network: 78.23 % (run 2026-12-19; bus and rail tested 13 January 2027, trams at 500 m). Earlier runs, for history only: 78.40 % (trams at 1,000 m, rail 16 December 2026) and 69.72 % (cut-off national bus feed). These changes are not separated (see the README).

### M4: Scotland and Northern Ireland (#285) (all tasks merged; gate reviewed, FIX-11 to FIX-15 open: docs/reviews/M4.md)

- [x] Scotland runs: 74.28 % served on the 2011 network (79.70 % on the 2026 network; run 2026-12-19), mid-2011 base 5,299,900
- [x] Northern Ireland runs: 35.05 % served on 2026 data (no 2011 timetable), mid-2011 base 1,814,297
- [x] UK table: 75.88 % served of 63,285,124 on the 2011 network, Northern Ireland flagged (77.11 % on the 2026 network; run 2026-12-19)
- [x] UK-wide table combining all three (TASK-12)
- [x] M4 gate: `m4-end` tag, `pytest -m data` (11 passed), Qwen3.8 Max adversarial review, `docs/reviews/M4.md`
- [ ] FIX-11 to FIX-15 from the gate (guard rails, whole-person rounding, per-LA census check, `main.py` runs everything)

### M5: QA (#352, #175, #423)

- [x] Census reconciliation script and QA report (TASK-13, `docs/qa_report.md`)
- [x] Join coverage checks (TASK-20), CIF suffix, pickup_type, download retry fixes (FIX-07/08/09)
- [x] BODS bus feed cut-off fixed with the 11 regional feeds, `bus_feed: regional` (TASK-26, merged in this PR; 100 % of trips have stop times)
- [ ] Investigate the low-served areas (TASK-18; the feed cut-off it found is fixed by TASK-26, see the limitations register)
- [ ] Nice to have, not needed for v1.0 (user, 2026-12-19): profile the bus step and move it to DuckDB (TASK-17)
- [ ] Tram capacity research (TASK-R1): v1.0 uses low capacity, 500 m, everywhere (user decision, 2026-12-19). Per-network research and buffers (TASK-25) are a v1.1 to-do
- [x] 2011 network run (`input_vintage: '2011'`, TASK-30; run 2026-12-19): NPTDR October 2011 stops and timetables for Great Britain
- [ ] Adversarial review of the 2011 network run (2026-12-19, Qwen3.8 Max, PROCEED WITH CHANGES): findings in docs/limitations.md; finding (d), the 2011 QS transaction and QE flags, is open
- [ ] Data vintage table and 2011 caveat in docs and outputs (TASK-24)
- [ ] Research closer-to-2011 stop and station inputs (TASK-R2)
- [ ] Manual spot check of a handful of OAs on a map (TASK-H3, James): not needed for v1.0 (user, 2026-12-19)
- [ ] Compare with the EU/UN methods and explain differences (#175)

**Done when:** a QA note lists each check and its result.

### M6: Release (#418, #435)

- [x] Document the run order (#435) and a single entry point
- [x] Docs and limitations register (TASK-14)
- [x] Output tables in the SDG data team format (TASK-15)
- [x] README for v1 (TASK-21): rewritten 2026-12-19 with the 2011 network headline, the 2026 result beside it, and Reproduce v1.0 steps
- [ ] Docs site published (MkDocs, GitHub Pages)
- [ ] Tag `v1.0` with release notes (#418) (TASK-H4, James)

## Open questions

- Who are the outputs for now? Offering them to the ONS SDG team (sdgdata.gov.uk) shapes the output format and how much QA is needed.
- Licence and credit: keep ONS attribution and the original contributors (see `docs/about.md`).
