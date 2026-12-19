# Join coverage

A join that drops rows does not raise an error. A stop, station or output area with no partner
in the other table simply disappears from the result. Join coverage counts those drops for each
join in the England & Wales run and the bus and rail timetable steps, so a shortfall is visible
on every real run.

## What is measured

For each join:

- **n_left**: the number of keys on the left side. The timetable joins count distinct keys (one
  per stop, trip or TIPLOC). The OA joins count one key per output area.
- **n_matched**: how many left keys have an exactly equal key on the right side.
- **n_dropped**: `n_left - n_matched`.
- **match_rate**: `n_matched / n_left`.

Matching is exact. Nulls never match. Keys that would match only after trimming spaces,
upper-casing or removing leading zeros are counted as **near misses**. They are never fixed
silently: they stay unmatched, and the near-miss count is reported so the cause can be found
at source.

## The joins

| Join | Left side | Right side |
|------|-----------|------------|
| `bus_stop_times_to_naptan` | GTFS `stop_id` in the hourly `stop_times` | NaPTAN `ATCOCode` |
| `bus_trips_to_stop_times` | `trip_id`s running on the timetable date | `trip_id`s with any row in the full GTFS `stop_times.txt` |
| `rail_mca_to_msn_tiploc` | TIPLOCs of MCA schedule calls in the time window | `tiploc_code` in the MSN station file |
| `rail_msn_to_station_locations` | CRS codes of the serviced MSN stations | `station_code` in `station_locations.csv` |
| `rail_station_to_naptan` | TIPLOCs of serviced stations that have coordinates | NaPTAN rail stops (`RLY`), ATCO code `9100` + TIPLOC |
| `stops_to_oa_buffers` | Every buffered bus stop (`ATCOCode`) | The stops whose buffer contains at least one OA centroid |
| `oa_to_population` | OA codes of the population-weighted centroids | OA codes in the population estimates |
| `oa_to_centroids` | OA codes in the population estimates | OA codes in the population-weighted centroids |
| `oa_to_ruc` | OA codes of the population-weighted centroids | OA codes in the rural urban classification |
| `oa_to_disability` | OA codes of the population-weighted centroids | OA codes in the QS303 disability data |
| `oa_to_la_lookup` | OA codes of the population-weighted centroids | OA codes in the OA to local authority lookup |
| `ni_bus_stop_locations` | Distinct non-rail NI bus stop refs with departures on the date | Refs with a location, from the TransXChange StopPoint or the bus stops CSV |

`stops_to_oa_buffers` is informational. A stop whose buffer contains no OA centroid is not a loss
from the result, so its rate is not a measure of data lost.

## Output files

### join_coverage.csv

Written to `data/data_output/join_coverage.csv`, one row per join. Each step replaces the rows of
the joins it ran and keeps the rows of the others, so the file holds the latest result for every
join.

| Column | Meaning |
|--------|---------|
| `join` | The join name from the table above |
| `n_left` | Number of left keys |
| `n_matched` | Number of left keys with an exact match |
| `n_dropped` | Number of left keys with no match |
| `match_rate` | `n_matched / n_left` |
| `min_rate` | The minimum from `config.yaml`, blank if none is set |
| `n_near_miss` | Unmatched keys that would match after trimming, upper-casing or removing leading zeros |
| `examples` | Up to 10 unmatched left keys, separated by `;` |
| `timestamp` | When the row was written (local time) |
| `input_files` | The input files behind the join, separated by `;` |
| `timetable_date` | The timetable date from `config.yaml` |

### Per-group breakdown

The bus stop join also writes `data/data_output/join_coverage_bus_stop_times_to_naptan_by_group.csv`,
with one row per group and the columns `group`, `n_left`, `n_matched`, `n_dropped` and `match_rate`.
The group is the first three characters of the GTFS `stop_id`, which is the ATCO area code. It is
**not** a local authority: ATCO areas do not follow local authority boundaries.

## Minimum match rates

Each join has a minimum in `config.yaml`, under `join_coverage:`, one line per join:

```yaml
join_coverage:
  bus_stop_times_to_naptan: 0.995
  rail_mca_to_msn_tiploc: 0.98
  # ...one line per join
```

A rate below its minimum stops the run with a `JoinCoverageError` that names the join, the rate
and a few example keys. The CSV is still written before the error is raised, so the shortfall can
be inspected. A minimum of `0.0` means report only. The minimums in the table below were set from
the real run, so a later drop in coverage fails the run rather than passing unnoticed.

## Results of the real run

Run on 2026-12-12 with timetable date 2026-12-16, except the `bus_trips_to_stop_times` row, which is
from the run of 2026-12-19 on the regional bus feeds (bus test date 13 January 2027). At the time of
the 2026-12-12 run the headline was 70.05 %; the current figures are in the README.

| Join | Minimum | Match rate | Dropped | Notes |
|------|--------:|-----------:|--------:|-------|
| `rail_mca_to_msn_tiploc` | 0.98 | 0.9907 | 25 TIPLOCs | |
| `rail_msn_to_station_locations` | 0.97 | 0.9767 | 52 CRS codes | No coordinates. See [Limitations](limitations.md#some-stations-have-no-coordinates) |
| `rail_station_to_naptan` | 0.995 | 0.9995 | 1 | WORCPHL |
| `bus_stop_times_to_naptan` | 0.995 | 0.9994 | 174 stop IDs | 10 near misses |
| `bus_trips_to_stop_times` | 0.99 | 1.0 | 0 of 570,424 trips | Regional feeds, run 2026-12-19. The national file gave 0.6803 (about 146,000 trips with no stop times, 32 %). See [Limitations](limitations.md#bus-feed-has-no-stop-times-for-about-a-third-of-trips-national-feed-resolved) |
| `oa_to_population`, `oa_to_centroids`, `oa_to_ruc`, `oa_to_disability`, `oa_to_la_lookup` | 1.0 | 1.0 | 0 | Any dropped OA fails the run |
| `stops_to_oa_buffers` | 0.0 | 0.8628 | informational | Stops outside every OA buffer are not a loss |

## Scope

The England & Wales joins are covered, along with one Northern Ireland join, `ni_bus_stop_locations`,
which the NI TransXChange step writes (`src/time_table/transxchange.py`). A bus stop ref is located from
its TransXChange StopPoint first and from `bus_stops_ni.csv` only if it has no StopPoint location. On the
real run it matched 12,883 of 12,883 bus stop refs with departures on the date (minimum 1.0).

Not recorded:

- The Scotland (`src/SDG_scotland.py`) and Northern Ireland (`src/SDG_northern_ireland.py`) output
  area and small area joins. Neither pipeline calls `record_join`, so a dropped area there would not
  appear in `join_coverage.csv`.
- The NI rail stop locations. See [limitations](limitations.md#northern-ireland-rail-join-coverage-is-not-recorded).

The code is in `src/join_coverage.py`. Its tests are in `tests/test_join_coverage.py`.
