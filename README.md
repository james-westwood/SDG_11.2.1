# SDG 11.2.1 for the UK (2011)

## What this project is

UN Sustainable Development Goal indicator 11.2.1 is the proportion of the population that has
convenient access to public transport. This project calculates it for the United Kingdom for 2011,
broken down by sex, age, disability status and urban/rural class, for each local authority, each
nation and the UK. It produces England and Wales, Scotland and Northern Ireland, and a UK total (see
Current status). It is a fork of the archived ONSdigital project. The UK has never published this
indicator (<https://sdgdata.gov.uk/11-2-1/> says there is no data yet).

The goal is that anyone can clone this repository, fetch the inputs, run the pipeline and
reproduce the figures.

The method: a person is served if their output area's population-weighted centroid lies within
500 m (bus, coach, tram, metro, light rail) or 1,000 m (rail) in a straight line of a public transport
stop. Distances are in EPSG:27700. For v1.0, trams, metro and light rail are low capacity (500 m)
everywhere; per-network research is a v1.1 task. Ferries and airports are not public transport for
this indicator and are never counted.

The headline counts only **highly serviced** stops: a stop with at least one departure in every clock
hour from 06:00 to 19:59 on one test date. This strict every-hour test is a team choice; the UN core
indicator does not include it. Each network has its own test date (see
[Dates for each input](#dates-for-each-input)). Tram, metro and light rail stops are counted without
the timetable test. See [the method docs](docs/method_timetable.md).

## Current status

The v1.0 headline is the **2011 network**: the 2011 population measured against the bus and rail
network of DfT's October 2011 National Public Transport Data Repository (NPTDR) snapshot, tested on
Wednesday 5 October 2011. The **2026 network** result is shown beside it for comparison. The population
is the same in both columns.

| Nation | 2011 network (headline) | 2026 network | Population (2011) |
|---|---|---|---|
| England and Wales | **77.35 %** | 78.23 % | 56,170,927 |
| Scotland | **74.28 %** | 79.70 % | 5,299,900 |
| Northern Ireland | **35.05 %** (2026 data, flagged) | 35.05 % | 1,814,297 |
| UK (includes Northern Ireland, flagged) | **75.88 %** | 77.11 % | 63,285,124 |

- **Northern Ireland is flagged.** It has no 2011 timetable, so both columns use the 2026 Translink
  stops and timetables. The UK total in the 2011 column is England and Wales and Scotland on the 2011
  network, plus Northern Ireland on 2026 data.
- **Lowest local authorities on the 2011 network (served %):** Comhairle nan Eilean Siar 0.00, Isles of
  Scilly 0.00, Gosport 1.12, Fermanagh and Omagh 3.51, Mid Ulster 4.31, Newry, Mourne and Down 5.86.
  Gosport is understated: the national 2011 bus file leaves out Southampton, Hampshire and Portsmouth.
  Cotswold is 6.52 on the 2011 network and 22.15 on the 2026 network; South Kesteven is 27.22 and 32.68.
- **The two networks differ in stops and timetables only, but their test dates differ too** (5 October
  2011 against 13 January 2027). The gap between the columns is therefore not a measure of change in
  access alone.
- **History (earlier runs, not the headline).** England and Wales was 69.72 % on the cut-off national
  bus feed (bus and rail tested 16 December 2026, trams at 1,000 m), and 78.40 % on the complete regional
  bus feeds (bus tested 13 January 2027, rail 16 December 2026, trams at 1,000 m). Scotland was 67.81 %
  on the cut-off feed and 79.77 % on the regional feeds (rail 16 December 2026, trams at 1,000 m). The UK
  was 77.27 % on the regional feeds. The all-stops comparison for England and Wales (98.07 %) is from an
  earlier run and has not been re-measured.
- **Comparing these with the current figures mixes changes.** The step from 69.72 % to 78.23 % (2026
  network) mixes three changes: the complete bus feed, the test date (bus and rail both moved from
  16 December 2026 to 13 January 2027) and trams at 500 m instead of 1,000 m. The step from 78.40 % to
  78.23 % mixes the rail test date and the tram buffer. None of these changes has been separated, so the
  differences are not like-for-like corrections. See [the limitations](docs/limitations.md#the-bods-bus-feed-appears-cut-off-task-18).
- **Review.** An adversarial review of the 2011 network run (Qwen3.8 Max, 19 December 2026) returned
  PROCEED WITH CHANGES. Its findings and their status are in
  [docs/limitations.md](docs/limitations.md#findings-from-the-2026-12-19-adversarial-review).
- **Before the tag.** The v1.0 tag is for James to create (TASK-H4). The manual spot check (TASK-H3) is
  not needed for this release (user, 2026-12-19). See [ROADMAP.md](ROADMAP.md).

## Caveat: what the figures mean

The population is 2011 in both columns: the census 2011 and mid-2011 estimates (ONS for England and
Wales, NRS for Scotland, NISRA small area estimates for Northern Ireland). The stops and timetables
depend on the network:

- **2011 network, Great Britain.** The stops are the NPTDR October 2011 NaPTAN list. The bus and rail
  timetables are DfT's October 2011 ATCO-CIF files for a sample week, 3 to 9 October 2011, tested on
  Wednesday 5 October 2011. Some bus times are interpolated between timing points, the rail file is
  labelled "for initial analysis", the national bus file leaves out Southampton, Hampshire and
  Portsmouth, and the Bedfordshire bus data is for the week of 10 to 16 October. NaPTAN is October 2011,
  not the March 2011 census date.
- **2026 network.** The stops are the December 2026 NaPTAN list and the rail timetable is release
  RJTTF045. The bus timetable is the DfT Bus Open Data Service (BODS) regional GTFS, downloaded
  19 December 2026, tested on Wednesday 13 January 2027. That date is a published timetable for a future
  day, not observed running.
- **Northern Ireland, both columns.** No 2011 timetable exists, so Northern Ireland uses Translink's
  current stops and timetables (2026).

So the 2011 network result is 2011 people against the October 2011 timetable sample week. The 2026
network result is 2011 people against today's network: a bus service cut or built since 2011 is counted
as it is now. Neither is a historical measurement of 2011 access. The hourly test also uses one day per
network, so each result describes that day only. See [the limitations](docs/limitations.md).

Checks against the census are in [docs/qa_report.md](docs/qa_report.md). Every known limitation is
listed in [docs/limitations.md](docs/limitations.md).

## Licence and attribution

Rail timetable data comes from the Rail Data Marketplace under the Rail Delivery Group's terms:
research and analysis use only, no redistribution of the raw files, and use within the UK and
Europe only. Credit the source as:

> Contains timetable data from the Rail Delivery Group (Rail Data Marketplace).

The full terms are in [data_sources.md](data_sources.md) and [docs/limitations.md](docs/limitations.md).

## Getting the data

`data/` is git-ignored and large (several GB). The original Google Cloud bucket has been
deleted, so everything is rebuilt locally:

    python scripts/fetch_data.py           # restore and download everything automatic
    python scripts/fetch_data.py --check   # list what is present and what is missing

Run it from the repository root in a full clone (some files are restored from git history).
Each step skips files that already exist, so it is safe to re-run. Some inputs need a login or
have no stable link (the rail timetable, the NPTDR October 2011 snapshot, and the Scotland census files
and boundaries). These are listed with where to get them in [data_sources.md](data_sources.md).

## Data vintage

Every input that feeds the calculation, with its vintage. The population, boundaries and centroids are
2011 in both networks. For Great Britain, the 2011 network uses the NPTDR October 2011 stops and
timetables (NPTDR rows below). The 2026 network uses the December 2026 NaPTAN, RJTTF045 and BODS
data. Northern Ireland uses 2026 data in both, because no 2011 timetable exists.

| Path | Source | Year or date | Is there a 2011 version? |
|---|---|---|---|
| `data/stops/` | DfT NaPTAN API | December 2026 snapshot (refreshed if older than 7 days), used by the 2026 network | No for the 2026 network. The 2011 network uses the NPTDR October 2011 NaPTAN (next row) |
| `data/nptdr_2011/extracted/October-2011/Single Zips/NaPTANcsv.zip` (built into `data/nptdr_2011/stops/Stops.feather`) | DfT NPTDR October 2011 NaPTAN (Open Government Licence) | October 2011 | Yes, this is the 2011 network's stop list. It is not the March 2011 census date |
| `data/nptdr_2011/extracted/October-2011/National Files/national_bus_excluding_SouthamptonHantsPoortsmouth_ATCOPT.zip` | DfT NPTDR October 2011 bus timetable (ATCO-CIF) | Sample week 3 to 9 October 2011; test day Wednesday 5 October 2011 | Yes. Southampton, Hampshire and Portsmouth are missing from this file |
| `data/nptdr_2011/extracted/October-2011/National Files/nationa_rail_ATCORAIL.zip` | DfT NPTDR October 2011 rail timetable (ATCO-CIF) | Sample week 3 to 9 October 2011; the file is labelled "for initial analysis" | Yes |
| `data/england_bus_timetable/raw/regional/*.zip` | DfT Bus Open Data Service (BODS) GTFS, 11 regional zips covering Great Britain | Downloaded 19 December 2026; the feeds hold services from 19 December 2026 onward. Unpinned rolling feed; download date and SHA-256 are in the output notes (see "The BODS bus feed is not pinned") | No. BODS bus data is public from 2021 |
| `data/Output_Areas__December_2011__Boundaries_EW_BGC.csv` | ONS OA boundaries EW BGC | December 2011 boundaries | Yes, this is the 2011 version |
| `data/RUC11_OA11_EW.csv` | ONS Rural Urban Classification of OAs, EW | 2011 classification | Yes, this is the 2011 version |
| `data/disability_status/nomis_QS303.csv` | Nomis, Census 2011 QS303EW | Census 2011 | Yes, this is the 2011 version |
| `data/pop_weighted_centroids/2011/*.shp` | ONS OA population weighted centroids | December 2011 | Yes, this is the 2011 version |
| `data/LA_shp/2011/LAD_Dec_2011_EW_BGC.shp` | ONS LAD boundaries EW | December 2011 | Yes, this is the 2011 version |
| `data/LA_shp/2021/LAD_Dec_2021_UK_BGC.shp` | ONS LAD boundaries UK | December 2021 (used for Northern Ireland local authorities) | A 2011 version exists for England and Wales only; not checked for Northern Ireland |
| `data/oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv` | ONS OA to LAD lookup, EW | December 2011 | Yes, this is the 2011 version |
| `data/population_estimates/2002-2012/*.xls` | ONS OA population estimates mid-2002 to mid-2012 | Mid-2011 column used | Yes, this is the 2011 version |
| `data/ni_raw/census-2011-ks101ni.xlsx` | NISRA Census 2011 KS101NI | Census 2011 | Yes, this is the 2011 version |
| `data/census-2011-qs103ni.xlsx` | NISRA Census 2011 QS103NI | Census 2011 | Yes, this is the 2011 version |
| `data/ni_raw/census-2011-qs303ni.xlsx` | NISRA Census 2011 QS303NI | Census 2011 | Yes, this is the 2011 version |
| `data/ni_raw/SAPE20-SA-Totals.xlsx` | NISRA small area population estimates | Year 2011 is the population base; the file was published later | Yes, the 2011 figures are used |
| `data/ni_raw/11DC_Lookup_1_0.xls` | NISRA SA2011 to LGD lookup | 2011 small areas, 2014 LGDs | Small areas are 2011; LGD names are 2014 |
| `data/ni_raw/SA2011_shapefile/SA2011.shp` | NISRA SA2011 shapefile | 2011 small areas (geographically weighted centroids) | Yes, this is the 2011 version |
| `data/stops/NI/bus_stops_ni.csv` | OpenDataNI, Translink bus stop list | Current, not 2011 (date of the list unknown) | No 2011 version known |
| `data/stops/NI/train_stops_ni.csv` | OpenDataNI, Translink stations | Current, not 2011 (date of the list unknown) | No 2011 version known |
| `data/ni_timetable/raw/combined-ulsterbus-and-goldliner-txc-11th-nov-26.zip` | OpenDataNI, Translink Ulsterbus and Goldliner TransXChange | 12 November 2026 file, runs to 30 June 2027 | No 2011 version known |
| `data/ni_timetable/raw/metro-and-glider-txc-11th-nov-26.zip` | OpenDataNI, Translink Metro and Glider TransXChange | 12 November 2026 file, runs to 30 June 2027 | No 2011 version known |
| `data/ni_timetable/raw/nir-and-enterprise-10-sept-26.zip` | OpenDataNI, Translink NI Railways and Enterprise TransXChange | 10 September 2026 file, runs to 13 December 2026 | No 2011 version known |
| `data/england_train_timetable/RJTTF*MSN.txt` | Rail Delivery Group timetable (Rail Data Marketplace) | Release RJTTF045, generated 8 December 2026 | No. Rail data is public from 2018 |
| `data/england_train_timetable/RJTTF*MCA.txt` | Rail Delivery Group timetable (Rail Data Marketplace) | Release RJTTF045, generated 8 December 2026 | No. Rail data is public from 2018 |
| `data/england_train_timetable/station_locations.csv` | NaPTAN rail stations (CRS codes and coordinates) | December 2026 NaPTAN snapshot | No 2011 version used |
| `data/KS101SC.csv` | Scotland's Census 2011, KS101SC | Census 2011 | Yes, this is the 2011 version |
| `data/QS103_scotland_age.csv` | Scotland's Census 2011, QS103SC | Census 2011 | Yes, this is the 2011 version |
| `data/disability_status/QS303_scotland.csv` | Scotland's Census 2011, QS303SC | Census 2011 | Yes, this is the 2011 version |
| `data/urban_rural/scotland/oa2011_urban_rural_2013_2014.csv` | Scottish Government Urban Rural Classification | 2013-2014 classification on 2011 OAs | Not a 2011 classification; 2013-2014 is the version used |
| `data/pop_weighted_centroids/scotland/2011/OutputArea2011_PWC.shp` | NRS 2011 OA population weighted centroids | 2011 | Yes, this is the 2011 version |
| `data/oa_la_mapping/scotland/2011/indexes/OA_TO_HIGHER_AREAS.csv` | NRS 2011 Census Indexes, OA to council area | 2011 codes | Yes, this is the 2011 version |
| `data/oa_la_mapping/scotland/2011/indexes/COUNCIL AREA 2011 LOOKUP.csv` | NRS 2011 Census Indexes, council names | 2011 codes | Yes, this is the 2011 version |
| `data/population_estimates/scotland/nrs-mye-time-series.xlsx` | NRS mid-year estimates time series (Table 1, 2011) | Published 14 July 2026; the 2011 figures were revised after Census 2022 | Yes, the 2011 figures are used (revised) |

### Dates for each input

The test date is set per input and per network. The Great Britain bus timetable is the 11 BODS regional
GTFS zips (`bus_feed: regional`, the default). Each region is read in turn and merged. The feeds hold
services only from 19 December 2026 onward, so the 2026 network's Great Britain bus test cannot be on
16 December 2026.

| Input | 2011 network (headline) | 2026 network | Config key (2026 network) |
|---|---|---|---|
| Great Britain bus | Wednesday 5 October 2011 (NPTDR sample week) | Wednesday 13 January 2027 (BODS regional feeds) | `bus_timetable_date` |
| Great Britain rail | Wednesday 5 October 2011 (NPTDR sample week) | Wednesday 13 January 2027 (RJTTF045) | `timetable_date` |
| Northern Ireland bus (Translink TransXChange) | 2026 data, Wednesday 13 January 2027 | Wednesday 13 January 2027 | `timetable_date` |
| Northern Ireland rail (NIR TransXChange) | 2026 data, Wednesday 2 December 2026 | Wednesday 2 December 2026 (the file ends 13 December) | `ni_rail_timetable_date` |

The 2026 test dates are Wednesdays. `bus_timetable_date` overrides `timetable_date` for the Great Britain
bus step only. For the 2011 network the test date comes from `input_vintage: '2011'` (see
[Reproduce v1.0](#reproduce-v10)), not from these keys. A test date is a published timetable for that
day, not observed running.

## Reproduce v1.0

These are the commands that produce the headline figures, in order. Run them from the repository root on
a full clone. Every command that reads `data/` runs under the memory cap shown in
[Running the pipeline](#running-the-pipeline). The Great Britain bus step peaks at about 6.3 GB.

1. **Environment and automatic inputs.**

        uv venv --python 3.11 && uv pip install -r requirements.txt
        python scripts/fetch_data.py
        python scripts/fetch_data.py --check

2. **Manual inputs.** Save the rail timetable (RJTTF045 `MSN` and `MCA` files) in
   `data/england_train_timetable/`, as described in [data_sources.md](data_sources.md). Download and unpack the
   NPTDR October 2011 snapshot (1.27 GB, URL in `data_sources.md`) with `python scripts/fetch_nptdr_2011.py`.
   It saves `data/nptdr_2011/raw/October-2011.zip` and unpacks `data/nptdr_2011/extracted/` so that the
   paths in `data_sources.md` exist.

3. **The 2026 network, and the Northern Ireland results that the 2011 run reuses.** Northern Ireland is
   left out of the 2011 run and its result is read from `data/data_output/NI_results.csv`, so this step
   must come first. With `input_vintage: current` (the default), build the Northern Ireland stop files,
   then run the pipeline:

        .venv/bin/python src/time_table/transxchange.py
        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python src/main.py

   The outputs are in `data/data_output/`. Its UK table is `SDG_11.2.1_UK_2011.csv`, and its nation files
   are `SDG_11.2.1_results.csv`, `SC_results.csv` and `NI_results.csv`.

4. **The 2011 network.** Build the 2011 stop list and the 2011 highly serviced bus and rail stops from the
   NPTDR files. Each command runs under the memory cap:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 .venv/bin/python scripts/build_nptdr_stops_2011.py
        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 .venv/bin/python scripts/build_nptdr_2011_timetables.py

   The timetable script tests Wednesday 2011-10-05 by default (`--date`). It writes
   `data/nptdr_2011/bus_highly_serviced_stops.feather` and `data/nptdr_2011/train_highly_serviced_stops.feather`.

5. **Run the 2011 network.** In `config.yaml`, set `input_vintage: '2011'` (keep the quotes; YAML reads an
   unquoted 2011 as a number), then run the pipeline under the same cap:

        systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python src/main.py

   This runs England and Wales and Scotland, and then the UK table. Its outputs are in
   `data/data_output_2011/`, and the UK table is `data/data_output_2011/SDG_11.2.1_UK_2011.csv`. The
   Northern Ireland rows come from step 3.

Caveats for the 2011 network (also in [docs/limitations.md](docs/limitations.md)):

- The bus and rail timetables are an October 2011 sample week, 3 to 9 October 2011. The test day is
  Wednesday 5 October 2011.
- Some bus times are interpolated between timing points.
- Southampton, Hampshire and Portsmouth are missing from the national bus file, so Gosport (1.12 %) and the
  area around it are understated.
- The Bedfordshire bus data is for the week of 10 to 16 October, one week after the sample.
- The rail file is labelled "for initial analysis".
- The stops are NaPTAN October 2011, not March 2011.
- Northern Ireland uses 2026 data.
- Tram, metro and light rail are low capacity at 500 m everywhere. Ferries and airports are never counted.
- The hourly test is the strict every-hour test (06:00 to 19:59), a team choice.

## Running the pipeline

Create the environment, then run `src/main.py` from the repository root:

    uv venv --python 3.11 && uv pip install -r requirements.txt
    PYTHONPATH=src .venv/bin/python src/main.py

The headline also needs the two highly serviced stop files. Put the rail timetable files in place
first (see [data_sources.md](data_sources.md)). Then build the files with `run_timetables: true` in
`config.yaml`, or run the two scripts in [docs/method_timetable.md](docs/method_timetable.md). With
`use_highly_serviced: true` and no files, the run stops with an error.

The network is set by `input_vintage` in `config.yaml`:

- `current` (default): the 2026 network. Outputs are in `data/data_output/`.
- `'2011'` (quoted): the 2011 network. Outputs are in `data/data_output_2011/`. Northern Ireland is not run,
  and its result is read from `data/data_output/`. [Reproduce v1.0](#reproduce-v10) gives the full order.

Options:

- `--countries`: comma-separated countries, overriding `countries` in `config.yaml`
  (default `eng_wales`, `scotland`, `northern_ireland`). The UK table and SDG format stages
  still run afterwards. With `input_vintage: '2011'`, Northern Ireland is always left out.
- `--las`: comma-separated LAD11CD codes, to limit the England and Wales run to those local
  authorities, e.g. `--las E06000001,E06000002`.

`main.py` checks the inputs first and stops with a list of any that are missing. A full run is
memory heavy, so on Linux cap it:

    systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 env PYTHONPATH=src .venv/bin/python src/main.py

Run the steps in this order (outputs are under `data/data_output/` for the 2026 network, and
`data/data_output_2011/` for the 2011 network):

1. `src/main.py`: runs England and Wales, Scotland and Northern Ireland, then the `uk_table` and `sdg_format` stages itself.
   Nation results are `SDG_11.2.1_results.csv`, `SC_results.csv` and `NI_results.csv`. Each stage is
   skipped when its output is up to date. It prints the paths of the UK table and the SDG format file.
2. `python src/uk_table.py` (optional, to run this stage alone; run alone, this and the next stage always use the 2026-network paths in `data/data_output`, only `main.py` follows `input_vintage`): combines the nation results into
   `SDG_11.2.1_UK_2011.csv`. Totals are summed from counts and percentages recomputed. The UK rows
   are blank until all three nations have results.
3. `python src/sdg_format.py` (optional, alone): reads the UK table and writes
   `sdg_format/indicator_11-2-1.csv` and `.xlsx` in the SDG data team layout.
4. `python scripts/qa_checks.py --results PATH --census PATH`: checks the results and writes
   `docs/qa_report.md`. See [the QA report page](docs/qa_report.md).

More detail on each stage is in [docs/for_developers.md](docs/for_developers.md).

## Running Scotland

`src/main.py` runs Scotland. To run it on its own, from the repository root:

    PYTHONPATH=src .venv/bin/python src/SDG_scotland.py

It needs the two highly serviced stop files (see above) and the Scotland inputs in
[data_sources.md](data_sources.md). It writes `data/data_output/SC_results.csv`. Cap its memory the
same way as the main run. Every option is optional; the defaults are the paths in `data_sources.md`:

- `--stops`: the NaPTAN stops file.
- `--pwc`: the 2011 OA population weighted centroids shapefile.
- `--oa-la`: the NRS 2011 OA to council index (`OA_TO_HIGHER_AREAS.csv`).
- `--council-names`: the council code to name lookup (`COUNCIL AREA 2011 LOOKUP.csv`).
- `--output`: the results CSV.

Results (2011 population, hourly test with the highly serviced filter on):

- Total population: 5,299,900, the NRS mid-2011 estimate (the 2011 census count is 5,295,403).
- **2011 network (headline): 74.28 %.** 2026 network: 79.70 %.
- History, not the headline: 79.77 % on the 2026 network with rail tested 16 December 2026 and trams at
  1,000 m; 67.81 % on the cut-off national bus feed. Without the highly serviced filter, 95.19 % (earlier
  run, not re-measured).

Scotland's population base and its revised figures are explained in
[Scotland's mid-2011 base is per council](docs/limitations.md#scotlands-mid-2011-base-is-per-council).

## Running Northern Ireland

Northern Ireland is run by `main.py`. To run it on its own:

    PYTHONPATH=src .venv/bin/python src/SDG_northern_ireland.py

It needs the NI inputs (downloaded automatically by `scripts/fetch_data.py`) and the two highly
serviced stop files. Build those first from the three Translink TransXChange zips:

    .venv/bin/python src/time_table/transxchange.py

Options:

- `--las`: comma-separated LGD2014 codes, to limit the run to those local government districts
  (default: all of Northern Ireland).
- `--output`: the results CSV (default `data/data_output/NI_results.csv`).

Northern Ireland rail is tested on Wednesday 2 December 2026 (`ni_rail_timetable_date` in
`config.yaml`), because the published NIR timetable ends on 13 December. The NI bus test uses
`timetable_date`, Wednesday 13 January 2027. See [docs/limitations.md](docs/limitations.md).

Current results (2011 population, hourly test, bus and rail). The same Northern Ireland figure is used in
both networks, because no 2011 timetable exists:

- Population: 1,814,297 (NISRA small area mid-2011 estimates).
- Served: 635,936, **35.05 %**. The test uses 1,487 highly serviced bus stops and 86 rail stops.
- Belfast 94.9 %; Fermanagh and Omagh 3.5 %.
- 78.9 % of small area centroids are within 500 m of any bus stop, but only 34.1 % are within 500 m
  of a highly serviced one. The low Northern Ireland figure comes from the hourly rule in rural areas.

The timetables and stop list are current (2026) Translink data, while the population is the 2011 figure.
Bus stops are placed from the TransXChange stop locations, with the Translink stop list as a fallback.

## Running the tests

    .venv/bin/python -m pytest           # or: uv run pytest

The default run skips tests marked `data` and `slow`, and uses small synthetic fixtures in
`tests/fixtures/`. To run the checks against the real files in `data/`:

    systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 .venv/bin/python -m pytest -m data

Use the memory cap for any command that reads `data/`, so an overrun kills only that process.
Run only one real-data job at a time.

## Rounding of published counts

Published counts are whole people. Only the UK table is rounded, after all calculation: Local authority counts are rounded by the largest-remainder method so that Served + Unserved = Total and the sex, age and urban/rural categories add up to their total. Nation counts are the sum of their local authorities and the UK counts the sum of the nations. Percentages are recomputed from the rounded counts. The nation result files and all internal results stay unrounded. See [docs/limitations.md](docs/limitations.md).

## Documentation

The docs are built with mkdocs: `.venv/bin/python -m mkdocs build --strict` (needs `mkdocs`, `mkdocstrings` and
`mkdocstrings-python`; all in `requirements.txt`). See [docs/building_docs.md](docs/building_docs.md).
