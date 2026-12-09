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
   **highly serviced** stops (timetable frequency, 06:00–20:00 on a weekday).
4. **Has all the breakdowns:** sex, age, disability, urban/rural, and by local authority.
5. **Is checked.** Totals reconcile with census population; results are sanity-checked
   against the EU/UN methods and explained where they differ (`docs/comparison_to_EU_method.md`).
6. **Is released.** Output tables in the SDG data team format (Excel + CSV), docs site
   published, and git tag `v1.0`.

**Calculation year: 2011.** Every population, boundary and census input is from the
2011 census, and the 2011 files are the ones the code was written against.

**Known caveat to state in the release:** stops and timetables are *current* data
(NaPTAN and the bus open data service have no 2011 archive). v1.0 is therefore
"2011 population against today's network". Document it; don't try to solve it in v1.0.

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

### M1: All input data in place

- [ ] Run `scripts/fetch_data.py`; `--check` shows everything automatic present
- [ ] Manual downloads for Scotland and Northern Ireland (`data_sources.md`)
- [ ] Rail timetable (CIF) from data.atoc.org; set the filenames in `config.yaml`
- [ ] Rebuild `station_locations.csv` (only lost input with no public copy)
- [ ] Fix the dead OpenDataNI links in `config.yaml`

**Done when:** every path in `data_sources.md` exists.

### M2: England & Wales, 2011, end to end (#419, #443)

- [ ] Finish `pop_estimates_cloud_pre_process.py` (#443 stopped mid-change: "pre-changing ew_df to la_df"); rename it, since it no longer has anything to do with the cloud
- [ ] `eng_wales_pre_process.py` runs and writes `data/eng_wales_preprocessed/`
- [ ] `SDG_eng_wales.py` writes the E&W results table

**Done when:** one command produces the E&W 2011 table with all breakdowns.

### M3: Highly serviced stops (#330)

- [ ] Bus timetable pipeline builds `bus_highly_serviced_stops`
- [ ] Train timetable pipeline builds `train_highly_serviced_stops`
- [ ] `SDG_main` / E&W use only highly serviced stops (#330)

**Done when:** E&W results are calculated from highly serviced stops, with a switch to compare against all stops.

### M4: Scotland and Northern Ireland (#285)

- [ ] Scotland runs for 2011 (finish #285, 2011 council boundaries)
- [ ] Northern Ireland runs for 2011
- [ ] UK-wide table combining all three

### M5: QA (#352, #175, #423)

- [ ] Population totals match the 2011 census for each nation and council
- [ ] Spot-check a handful of OAs by hand on a map
- [ ] Compare with the EU/UN method results where they exist (#175); explain differences
- [ ] Unit tests for the core calculation and `mid_year_age_estimates` (#423)

**Done when:** a QA note lists each check and its result.

### M6: Release (#418, #435)

- [ ] Document the run order (#435) and a single entry point
- [ ] README: what it is, how to get the data, how to run, the caveats
- [ ] Docs site published (MkDocs, GitHub Pages)
- [ ] Output tables in the SDG data team format
- [ ] Tag `v1.0` with release notes (#418)

## Open questions

- Who are the outputs for now? Offering them to the ONS SDG team (sdgdata.gov.uk) shapes the output format and how much QA is needed.
- Licence and credit: keep ONS attribution and the original contributors (see `docs/about.md`).
