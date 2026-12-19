# Highly serviced stops (timetable filter)

The UN method counts a person as served only if a public transport stop nearby is **highly
serviced**. A stop is highly serviced if it has a departure in every clock hour of the day. This
page says exactly what the code does. The code is in `src/time_table/`.

## The rule

A stop is highly serviced if it has **at least one departure in every clock hour from 06:00 to
19:59 on the test date**. That is 14 hours: 06, 07, ..., 19. A departure from 06:00 to 06:59
counts for the 06 hour, and so on.

- **The test date.** The test runs on one date per input and per network. On the 2026 network,
  `timetable_date` in `config.yaml` is **Wednesday 13 January 2027** (Great Britain rail and
  Northern Ireland bus). `bus_timetable_date` is also **Wednesday 13 January 2027**, and it overrides
  `timetable_date` for the Great Britain bus step only. Northern Ireland rail uses
  `ni_rail_timetable_date`, **Wednesday 2 December 2026**, because its file ends on 13 December.
  `timetable_day` must name the same weekday as `timetable_date`, or the run stops with an error.
  The bus date is not 16 December 2026 because the BODS regional feeds hold services only from
  19 December 2026 onward. On the 2011 network the test date is **Wednesday 5 October 2011**, set by
  `input_vintage: '2011'` (see [The 2011 network](#the-2011-network)).
- **The hours.** `early_timetable_hour` (06) and `late_timetable_hour` (20) set the window. The end
  hour is not included.
- **Headline and comparison.** `use_highly_serviced: true` (the default) counts only highly serviced
  stops. This is the headline figure. `use_highly_serviced: false` counts all active stops. It is
  kept for comparison.

The result describes that one day. See the [limitations](limitations.md#the-highly-serviced-test).

## Which stop types are checked

| Stop type (NaPTAN) | Checked against the timetable? | Buffer |
|---|---|---|
| Bus stops: `BCE`, `BST`, `BCS`, `BCT` | Yes, bus timetable (GTFS) | 500 m |
| Rail stations: `RLY` | Yes, rail timetable (CIF) | 1,000 m |
| Tram, metro, light rail: `TMU`, `MET`, `PLT` | No. Always counted | 500 m (low capacity everywhere for v1.0; decision, user, 2026-12-19. Per-network research is a v1.1 to-do) |
| Coach stops: `BCQ` | Dropped when `use_highly_serviced` is true | 500 m (all-stops run only) |
| Rail platforms and entrances: `RPL`, `RSE` | Not matched. Dropped when the filter is on | 1,000 m (all-stops run only) |
| Ferry, air and other types | Not counted | not used |

Tram, metro and light rail stops are assumed to run at least hourly, so the filter does not test
them. Stops must also have a status of active, pending or new (see `filter_stops`).

## Which departures count

### Rail (CIF timetable)

A rail call counts as a departure if its activity code is one of:

- `TB`: the train starts here (origin station).
- `T`: the train stops to take up and set down passengers (an intermediate station).
- `U`: the train stops to take up passengers only.

A terminus (`TF`) and set-down only (`D`) do not count. A station where a train only arrives is not
served by that train.

Only schedules that run on the test date are used. The date must fall between the schedule's start
and end dates, and the bit for that weekday must be set. For each train UID, the STP indicator (in
the `BS` record) then decides which schedules count on that date. The lowest-ranked type wins:

1. `C` (cancellation): removes every schedule with that UID on the date.
2. `O` (overlay): if the UID has an overlay, only the overlay's calls count.
3. `N` (new): if the UID has no overlay, only the new schedules count.
4. `P` (permanent): counts only if the UID has no cancellation, overlay or new schedule on the date.

This means a new schedule (`N`) replaces the permanent one for the same UID on the same date. See the
[limitations](limitations.md#the-highly-serviced-test).

Each station is identified by its TIPLOC. Where several TIPLOCs share a CRS code, the station keeps
the TIPLOC that has services on the date. If none has services, the first one in the file is kept.
Rows dropped this way are logged with their CRS codes. A station with no coordinates in
`station_locations.csv` is also dropped and logged. The station's position is the NaPTAN rail stop
for its TIPLOC.

### Bus (GTFS timetable)

A bus stop time counts as a departure if its departure time falls in the window (06 to 19 hours).
Only trips whose service runs on the test date are used. A service runs on the date if either:

- the `calendar.txt` start date is on or before the date, the end date is on or after it, the flag for
  that weekday is 1, and `calendar_dates.txt` has no removal (exception type 2) for the date; or
- `calendar_dates.txt` adds it for the date (exception type 1).

The stop is matched on its NaPTAN ATCO code, which is the GTFS `stop_id`. Its position comes from
NaPTAN. Stops with no coordinates are dropped.

The regional files are read one at a time and merged. Services that run across regions appear in more
than one file, so duplicate trips and services are dropped and each is kept once. A `service_id` whose
calendar rows differ between regions stops the run.

Only boardable calls count: GTFS `pickup_type` must be `0` or empty (the GTFS default). Types 1, 2
and 3 are dropped, so set-down-only stops and demand-responsive stops (phone or arrange with driver)
are not counted. See the [limitations](limitations.md#bus-only-boardable-calls-count).

## Where the data comes from

- **Stops:** NaPTAN (DfT), downloaded by the pipeline (current active stops).
- **Bus timetable:** DfT Bus Open Data Service (BODS) GTFS for Great Britain, as 11 regional zips
  (`eng_bus_timetable_regions`), saved under `data/england_bus_timetable/raw/regional/`. The pipeline
  downloads each zip when it is missing or more than seven days old. The national file
  (`bus_feed: national`) is cut off at about 6.44 GB and is kept only for comparison; see the
  [limitations](limitations.md#the-bods-bus-feed-appears-cut-off-task-18).
- **Rail timetable:** the Rail Delivery Group timetable (CIF), release RJTTF045, from the Rail Data
  Marketplace. This is a manual download. Put the `.MSN` and `.MCA` files in
  `data/england_train_timetable/` and name them in `config.yaml`. The licence and attribution are in
  [data_sources.md](https://github.com/james-westwood/SDG_11.2.1/blob/master/data_sources.md).
- **Station coordinates:** `station_locations.csv`, keyed by CRS code (see `data_sources.md`).

The `.MSN` file gives each station's TIPLOC and CRS code. The `.MCA` file gives the schedules and
their calls.

## Running it

Each script writes a feather and a CSV file of the highly serviced stops. `src/SDG_eng_wales.py`
reads them. Run the scripts from the repository root:

    PYTHONPATH=src .venv/bin/python src/time_table/SDG_bus_timetable.py
    PYTHONPATH=src .venv/bin/python src/time_table/SDG_train_timetable.py

The outputs are:

- `data/england_bus_timetable/bus_highly_serviced_stops.feather` and `.csv`
- `data/england_train_timetable/train_highly_serviced_stops.feather` and `.csv`

Setting `run_timetables: true` in `config.yaml` runs both scripts from `src/main.py`, but only when
these files do not exist yet. If you change `timetable_date` or the rail files, delete the two
feather files first, or the old stops will be used. See the
[limitations](limitations.md#pipeline-and-inputs).

## Northern Ireland (TransXChange)

Translink publishes Northern Ireland's timetables as TransXChange 2.4 XML, not GTFS.
`src/time_table/transxchange.py` applies the same hourly test to them. It streams the XML, so the
largest file (about 150 MB) is never held in memory as one tree. Run it from the repository root,
after `scripts/fetch_data.py` has downloaded the three zips:

    .venv/bin/python src/time_table/transxchange.py

It takes three options, and the defaults work from the repository root:

- `--config`: the config file, `config.yaml` in the current folder. The bus date is `timetable_date`
  and the rail date is `ni_rail_timetable_date`.
- `--ni-dir`: `data/ni_timetable`. The script reads the zips in `raw/` (and extracts them to `xml/`
  if that folder is empty).
- `--bus-stops`: `data/stops/NI/bus_stops_ni.csv`, the Translink stop list. Bus stops are placed
  at the `StopPoint` location in the bus TransXChange files first (WGS84). This list is used only for
  a bus stop that has no location in the XML. A stop with no location in either source is logged
  and counted, not silently dropped.

The outputs are written to `--ni-dir`, with Easting and Northing in EPSG:27700:

- `data/ni_timetable/ni_bus_highly_serviced_stops.feather`
- `data/ni_timetable/ni_train_highly_serviced_stops.feather`

The bus file uses `timetable_date` (13 January 2027). The rail file uses `ni_rail_timetable_date`
(2 December 2026), because the NIR file ends on 13 December. See
[the limitations](limitations.md#northern-ireland-rail-is-tested-on-2-december-2026).

Result of the real run (bus 2026-12-16, rail 2026-12-02; the bus stop count is unchanged on 2027-01-13
as reported in the README, but the journey counts below were recorded on 2026-12-16 and were not
counted again for 13 January 2027):

- **Running journeys per file:** 543, 4,204 and 4,651 for the bus files, and 400 for the rail file.
- **Highly serviced stops:** 1,487 bus stops and 86 rail stops. The bus count was 1,440 before bus
  stops were placed from the TransXChange `StopPoint` records: about 10% of the timetable stop codes
  were missing from the CSV and were dropped. The rail count was 84; the two Belfast Grand Central
  platform refs (70009000GCP1 and GCP4) were dropped by the same CSV lookup. Grand Central opened
  after 2011; the timetable is the current one, so the station is counted.
- **Join coverage:** `ni_bus_stop_locations` matched 12,883 of 12,883 bus stop refs with departures
  on the date (minimum 1.0), so none were left without a location. See [join coverage](join_coverage.md).
- **Resources:** about 28 seconds, peak memory 437 MB.

## The 2011 network

The 2011 network replaces the Great Britain stop list and timetables with DfT's National Public
Transport Data Repository (NPTDR) October 2011 snapshot (Open Government Licence). It is selected by
`input_vintage: '2011'` in `config.yaml` (the quotes are needed). The vintage switch is in
`src/vintage.py`. It sets the 2011 stop file, the 2011 highly serviced files, the test date and
`data/data_output_2011/` as the output folder.

Two scripts build the inputs from the snapshot. Run them from the repository root, under the memory cap:

    systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 .venv/bin/python scripts/build_nptdr_stops_2011.py
    systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0 .venv/bin/python scripts/build_nptdr_2011_timetables.py

- `build_nptdr_stops_2011.py` reads the NaPTAN CSV zip and writes `data/nptdr_2011/stops/Stops.feather`.
- `build_nptdr_2011_timetables.py` reads the national bus ATCO-CIF zip and the rail ATCO-CIF zip. It tests
  Wednesday 5 October 2011 (`--date` changes the day). It writes `bus_highly_serviced_stops` and
  `train_highly_serviced_stops` as feather and CSV under `data/nptdr_2011/`, with a join coverage report.

The test is the same as the 2026 build: a boardable departure in every clock hour from 06:00 to 19:59 on
the date. The rules for the NPTDR data are:

- **Bus.** A journey runs on the date if its date range covers it and its day of week and term-time
  flag match. A term-time-only journey (flag T) runs and a holiday-only journey (flag H) does not on
  5 October. A removal (QE) beats an addition if both cover the date. Bank holidays are ignored, as
  5 October is not one. Departure times of 24:00 or later are not carried over from the previous day.
  Only boardable calls count, as on the 2026 network.
- **Rail.** Boarding codes are T, U, B and P. R (request stops) and D (set-down) are not counted,
  as on the 2026 network (where the codes are T, TB and U).
- **Coaches and trams.** Coach stops are dropped when the filter is on, as on the 2026 network. Tram,
  metro and light rail stops are always counted, as on the 2026 network, with a 500 m buffer.
- **Northern Ireland** has no 2011 timetable. It is not run on the 2011 network. Its result is read from
  the 2026 run (`data/data_output/NI_results.csv`), so run the 2026 network first.

Known weaknesses of the source are listed in the [limitations](limitations.md#2011-timetables-from-the-nptdr-snapshot-task-29):
the national bus file leaves out Southampton, Hampshire and Portsmouth, the Bedfordshire data is for the
week of 10 to 16 October, many times between timing points are interpolated, and the rail file is labelled
"for initial analysis".

The full order of commands for the v1.0 figures is in the README, under
[Reproduce v1.0](https://github.com/james-westwood/SDG_11.2.1/blob/master/README.md#reproduce-v10).

## Related pages

- [Method introduction](method_intro.md)
- [Limitations](limitations.md)
- [Known errors in the original code](existing_code_errors.md)
