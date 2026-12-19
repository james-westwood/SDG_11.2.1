# Limitations

This page lists every known limitation of the SDG 11.2.1 figures. It is the single register: each
limitation found in a task is added here. Each entry says what the limitation is, what it does to
the figures, and what would fix it. "Not measured" means no one has yet tested how large the effect is.

Limitations are grouped by theme (see also the [data vintage](#data-vintage) table):

- [Time mismatch](#time-mismatch)
- [The highly serviced test](#the-highly-serviced-test)
- [Stop types and capacity](#stop-types-and-capacity)
- [Geography and method](#geography-and-method)
- [How our method differs from the UN metadata](#how-our-method-differs-from-the-un-metadata)
- [Population and breakdowns](#population-and-breakdowns)
- [Pipeline and inputs](#pipeline-and-inputs)
- [Licence and attribution](#licence-and-attribution)
- [Findings from the 2026-12-19 adversarial review](#findings-from-the-2026-12-19-adversarial-review)

## Data vintage

Every input that feeds the calculation, with its vintage. The population, boundaries and centroids are 2011. For the 2026 network, the stops and timetables (NaPTAN, RJTTF045, BODS and Translink) are December 2026 or close to it, and no 2011 version of them exists, so those results are 2011 people on today's network. For Great Britain, the 2011 network uses the DfT NPTDR October 2011 stops and timetables (the rows marked "NPTDR" below). Northern Ireland has no 2011 timetable and uses 2026 data in both networks. Neither network is 2011 access.

| Path | Source | Year or date | Is there a 2011 version? |
|---|---|---|---|
| `data/stops/` | DfT NaPTAN API (2026 network) | December 2026 snapshot (refreshed if older than 7 days) | No public 2011 NaPTAN snapshot. The 2011 network uses the NPTDR October 2011 NaPTAN extract (next row) |
| `data/nptdr_2011/extracted/October-2011/Single Zips/NaPTANcsv.zip` (NPTDR) | DfT NPTDR October 2011 NaPTAN (Open Government Licence) | October 2011 | Yes, the 2011 network's stop list. It is not the March 2011 census date |
| `data/nptdr_2011/extracted/October-2011/National Files/national_bus_excluding_SouthamptonHantsPoortsmouth_ATCOPT.zip` (NPTDR) | DfT NPTDR October 2011 bus timetable (ATCO-CIF) | Sample week 3 to 9 October 2011; test day Wednesday 5 October 2011 | Yes. Southampton, Hampshire and Portsmouth are missing from this file |
| `data/nptdr_2011/extracted/October-2011/National Files/nationa_rail_ATCORAIL.zip` (NPTDR) | DfT NPTDR October 2011 rail timetable (ATCO-CIF) | Sample week 3 to 9 October 2011; labelled "for initial analysis" | Yes |
| `data/england_bus_timetable/raw/regional/*.zip` | DfT Bus Open Data Service (BODS) GTFS, 11 regional zips covering Great Britain (TASK-26) | Downloaded 19 December 2026; the feeds hold services from 19 December 2026 onward. Unpinned rolling feed; download date and SHA-256 are in the output notes (see "The BODS bus feed is not pinned") | No. BODS bus data is public from 2021 |
| `data/Output_Areas__December_2011__Boundaries_EW_BGC.csv` | ONS OA boundaries EW | December 2011 boundaries | Yes, this is the 2011 version |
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

## Time mismatch

### Population is 2011, the network is 2026

- **What:** The population is from 2011. For the 2026 network, the stops and timetables are current:
  NaPTAN stops downloaded in December 2026 (active, pending and new stops only), the rail timetable
  release RJTTF045 (generated 8 December 2026), and the DfT Bus Open Data Service (BODS) GTFS
  downloaded in December 2026. For the 2011 network (Great Britain), the stops and timetables are the
  DfT NPTDR October 2011 files, for the sample week 3 to 9 October 2011.
- **Effect:** On the 2026 network the result is 2011 people measured against today's network. It is not
  2011 access. On the 2011 network the mismatch is smaller, but it is still not 2011 access: a single
  sample week, interpolated bus times, and Southampton, Hampshire and Portsmouth missing from the bus file.
  A bus route cut or built since 2011 is counted as it is now. No public 2011 timetable exists:
  rail data is public from 2018 and BODS from 2021. The original ONS code had the same mismatch
  (it used a rail release from about 2020 to 2021).
- **Fix:** No fix is possible with public data for 2011 access. A later version could use Census
  2021 population to narrow the gap to about five years (after v1.0).

### Population uses mid-2011 estimates, not census day

- **What:** Results use ONS mid-2011 population estimates. The QA check compares them with the
  census count for each local authority (LA).
- **Effect:** 36 of the 348 LAs differ from the census by more than 0.5 %. For example Richmondshire
  is +2.5 % and Oxford is -1.1 %. England and Wales as a whole differs by +0.17 %. The
  [QA report](qa_report.md) shows the full check.
- **Fix:** Decide which reference is right and what the tolerance should be. This is an open
  decision for James.

### Stations closed or opened since 2011

- **What:** NaPTAN only lists stations that exist now.
- **Effect:** Stations that closed since 2011 are not counted. Stations that opened since are
  counted. Not measured.
- **Fix:** None with current data.

## The highly serviced test

### One date only

- **What:** The hourly test runs on one date: `timetable_date` in `config.yaml`, currently
  **Wednesday 13 January 2027** on the 2026 network (the 2011 network tests Wednesday 5 October 2011,
  `input_vintage: '2011'`). For rail, it applies the STP cancellations, overlays and new
  schedules that are valid on that date. For bus, it applies the GTFS calendar date ranges and
  `calendar_dates.txt` for that date.
- **Bus uses a different date (`bus_timetable_date`).** Great Britain bus is tested on
  **Wednesday 13 January 2027**, set by `bus_timetable_date` in `config.yaml`, which overrides
  `timetable_date` for the Great Britain bus step only. The BODS regional feeds downloaded on
  19 December 2026 hold services only from 19 December 2026 onward, so 16 December is not in them.
  On the 2026 network, rail is also on 13 January 2027, and Northern Ireland bus on `timetable_date`.
  Northern Ireland rail stays on 2 December 2026. The test dates are in the README.
- **Effect:** The result describes that one day. A stop that runs every hour on other weekdays but
  not on this Wednesday is dropped. A stop that only runs on this date can pass. Not measured.
  The Great Britain bus test date is a term-time Wednesday in the future: 13 January 2027 is a
  published timetable, not observed running, so the bus figures describe the timetable for that day.
  The feed check on 13 January 2027 is in finding (b) below.
- **Fix:** Test several dates, or define a typical day from many dates, and record the choice.

### Scotland uses the England and Wales stop files

- **What:** The Scotland hourly test uses the same GB bus and rail highly serviced stop files as
  England and Wales. Scottish stops are a subset of those files. No Scotland-only timetable is used.
- **Effect:** The test is the same for both nations. Scottish stops are only as complete as the
  GB bus and rail data. Not measured separately.
- **Fix:** None with current data. A Scotland-specific check would need the Scottish bus data
  compared stop by stop.

### Bank holidays are not read

- **What:** The CIF bank-holiday running flag is not read.
- **Effect:** None for 13 January 2027 or 5 October 2011, which are not bank holidays. If `timetable_date` is moved to a bank holiday, services
  that do not run that day are still counted.
- **Fix:** Read the bank-holiday flag in the CIF schedule records and skip those schedules on a
  bank holiday.

### A date outside the timetable's validity

- **What:** If `timetable_date` is outside the period covered by the downloaded timetables, no
  service is found on that date.
- **Effect:** Every stop fails the test, so the highly serviced figure is near zero. The pipeline
  gives no warning yet.
- **Fix:** Check the date against the validity period of the rail and bus files and stop with a
  clear error.

### The threshold is one departure per clock hour

- **What:** A stop is highly serviced if it has at least one departure in every clock hour from
  06:00 to 19:59 on the test date. This is the definition kept from the original code.
- **Effect:** One departure an hour counts as frequent enough. A stop with a bus at 06:05 and 07:55
  passes only if every hour has one. This is the method, not an error, but it is a loose test.
  Measured on 2026-12-11 (England and Wales 2011): starting the window at 07:00 instead of 06:00
  raises the headline from 70.55 % to 73.03 %. The 06:00 hour does not explain the lowest areas
  (South Kesteven 13.2 % becomes 13.4 %); see TASK-18 and [reviews/M3.md](reviews/M3.md).
- **Fix:** None needed unless the method changes. Any change is a method decision.

### Only departures count

- **What:** A call counts only if passengers can board there. Rail activity codes T, TB and U count.
  Bus stop times count only when they have a departure time and a boardable `pickup_type` (0 or
  empty). See [Bus: only boardable calls count](#bus-only-boardable-calls-count).
- **Effect:** A rail terminus where trains only set down (activity D or TF) is not counted. Not
  measured for rail. Bus effect is measured in the section above.
- **Fix:** None needed. This follows the method.

### Rail: repeat visits to a station

- **What:** A circular route can call at the same station twice. The second call's TIPLOC carries a
  location suffix (written like `LEEDS  2`).
- **Effect:** Before FIX-07 the suffix was read as part of the code, so that call never matched a
  station. 80,453 of 9,245,726 location records have a suffix. Stripping it adds 1 station
  (Mottisfont & Dunbridge) and removes none: 2,183 highly serviced rail stations, up from 2,182.
- **Fix:** Done in FIX-07: the 7-character TIPLOC is matched. No known limitation remains.

### Bus: only boardable calls count

- **What:** A bus stop time counts only if passengers can board there: GTFS `pickup_type` in
  `stop_times.txt` must be exactly `0` or empty (the GTFS default). Types 1, 2 and 3 are dropped.
  Type 1 is no pick-up. Types 2 and 3 (phone the operator, or arrange with the driver) are
  demand-responsive stops, so **demand-responsive stops are therefore not counted**. The column is
  read only when the file has it. A value with spaces (such as ` 0`) would be dropped too. No such
  value is in the data.
- **Effect:** Set-down-only stops no longer count, as with rail. In the December 2026 BODS file,
  1,726,968 of 75,570,066 bus calls have pickup_type 1, and no other value appears. Bus stops with
  a departure in every hour fall from 90,547 to 89,122. The England and Wales headline falls from
  70.55 % to 70.05 %.
- **Fix:** Decide whether demand-responsive stops (types 2 and 3) should count. The current choice
  is to exclude them, as a method decision (FIX-08).

### Rail: STP cancellations remove the whole UID

- **What:** For each train UID, the code keeps only the lowest-ranked STP type valid on the test
  date: cancellation (C), then overlay (O), then new (N), then permanent (P). So a cancellation
  removes every schedule with that UID, an overlay replaces the permanent schedule, and a new
  schedule also replaces the permanent schedule for that date. The docstring of
  `resolve_stp_schedules` previously said new schedules count on their own, which the code does not do.
- **Effect:** Only schedules valid on the single test date reach this step, and CIF has one
  schedule per UID, date and STP type, so per-UID precedence on one date is the standard reading.
  The M3 review raised this; it was rejected for the code but the docstring was wrong.
- **Fix:** FIX-07 corrected the docstring, so it now states the C, then O, N, P order the code applies.

### Weekend dates

- **What:** The code accepts any date. Rail uses the day bit for the date's weekday (Monday to
  Sunday). Bus uses the calendar column for the date's weekday, including `saturday` and `sunday`.
  The old rail code read only Monday to Friday.
- **Effect:** A weekend `timetable_date` now works in the code. Tests cover a service that runs only
  at weekends. No weekend run on the real data has been done.
- **Fix:** Run a weekend date on the real data and check the result.

### Northern Ireland rail is tested on 2 December 2026

- **What:** The NI rail test uses Wednesday 2 December 2026 (`ni_rail_timetable_date` in
  `config.yaml`), not 16 December. The published NIR timetable file (Translink, NI Railways and
  Enterprise) has an OperatingPeriod that ends on 13 December 2026, so 16 December is outside it.
  The NI bus test still uses `timetable_date`, 13 January 2027.
- **Effect:** The NI rail figure describes a different day from the NI bus figure and from England
  and Wales. 2 December is the last normal week inside the file, before the 7 to 13 December
  non-operation. If the date is outside every Service's period in a file, the code raises an error
  rather than returning no departures. Not measured.
- **Fix:** Set `ni_rail_timetable_date` to `2026-12-16` if Translink publishes a newer NIR file
  before release. This was a user decision on 12 December 2026.

### Northern Ireland small area centroids are geographically weighted

- **What:** NISRA publishes no 2011 population weighted centroids for small areas (only for 2021
  Data Zones). Each NI small area is placed at the `X_COORD` / `Y_COORD` of the SA2011 shapefile
  (geographically weighted centroid, TM65 Irish Grid), converted to EPSG:27700. This was a user
  decision on 12 December 2026. England and Wales use population weighted centroids.
- **Effect:** A geographically weighted centroid can sit away from where people live in a large or
  uneven small area, so a small area can be counted served or unserved when most of its residents
  are not. Not measured.
- **Fix:** Use population weighted centroids if NISRA publishes them for 2011.

### Northern Ireland stop locations come from two sources

- **What:** NI bus stops are placed at the `StopPoint` location (`Location` in WGS84) in the bus
  TransXChange files, converted to EPSG:27700. Only a bus stop with no location in the XML falls
  back to the `Latitude` and `Longitude` in Translink's `bus_stops_ni.csv`. The CSV is also the list
  the timetable stop codes joined to first (`PTI_REF_GIS`), which left about 10% of stop codes with
  no match. NI rail stations are placed at the `StopPoint` location inside the rail TransXChange file.
  A stop with no location in either source is logged and counted, not silently dropped.
- **Effect:** TXC and CSV coordinates for the same stop can differ; TXC wins. Placing bus stops from
  TXC adds the stops missing from the CSV (highly serviced bus stops rose from 1,440 to 1,487), but
  some stops that were in the CSV have moved, so a few areas fell outside 500 m. The NI headline
  served share is 635,936 of 1,814,297 = 35.05% (was 35.10%). Not measured further.
- **Fix:** Compare the two sources for stops that appear in both, and record how far they differ.

### Northern Ireland ignores bank holiday operation

- **What:** The TransXChange `BankHolidayOperation` element is not read.
- **Effect:** None for 2 December 2026 or 13 January 2027, which are not bank holidays. If a bank-holiday date is
  chosen, services that do not run that day are still counted.
- **Fix:** Read `BankHolidayOperation` and skip those journeys on a bank holiday.

### Northern Ireland services outside their operating period are skipped

- **What:** A Service whose `OperatingPeriod` does not cover the test date is skipped. The run only
  raises an error if no Service in a file covers the date.
- **Effect:** A file that covers the date only partly gives fewer departures than its full
  timetable would, with no warning for each skipped Service. The per-file journey counts in
  [method_timetable.md](method_timetable.md#northern-ireland-transxchange) show how many journeys
  run on each date. Not measured further.
- **Fix:** Log the number of skipped Services per file, if a file is found to mix periods.

### Northern Ireland rail join coverage is not recorded

- **What:** Join coverage is recorded for the NI bus stop locations (`ni_bus_stop_locations`, minimum
  1.0). It matched 12,883 of 12,883 bus stop refs with departures on the date. Rail stops have no
  join: they are placed from the rail TransXChange `StopPoint`, and a rail ref with no location is
  logged and counted but not written to `join_coverage.csv`.
- **Effect:** The rail stop locations have no recorded coverage. Not measured.
- **Fix:** Record the rail stop locations in `join_coverage.csv`, in the same style as the bus join.

## Stop types and capacity

### Ferry, air and other stop types are not counted

- **What:** With the filter on, only these stop types count: bus (BCE, BST, BCS, BCT), rail (RLY),
  and tram, metro and light rail (TMU, MET, PLT). Ferry, air and other NaPTAN types are not counted.
- **Effect:** Ferry terminals, airports and other stops do not add any access. Isles of Scilly comes
  out at 0 % because its only NaPTAN stops are an airport and ferry landings. Not measured for
  other areas.
- **Decision (James, 2026-12-18):** Ferries and airports are not public transport for this indicator.
  Ferries carry people between islands and airports carry them between regions or countries. Neither
  helps people get around locally. This is a method decision, not a data gap, so the Isles of Scilly
  figure of 0 % stands and is explained here.
- **Isles of Scilly:** the stops file (2026-12-10) has 19 stops there: airport, airport entrance and ferry
  types only, and no bus stops. The island bus service on St Mary's is not in NaPTAN, so Scilly shows 0 %
  because of this decision and the missing bus stops. The islands do have a bus and boats in reality.
- **Jersey and Guernsey:** Crown Dependencies, not part of the UK or the 2011 UK census, so they are outside
  the figures.
- **Fix:** None needed. Do not add FER, FBT, FTD or AIR stops.

### Tram, metro and light rail are not checked against a timetable

- **What:** Tram, metro and light rail stops (TMU, MET, PLT) count as served with no timetable test.
  They are assumed to run at least hourly. Their buffer is 500 m (low capacity; decision, user, 2026-12-19).
- **Effect:** A tram stop counts even if its service is less than hourly. It also means these stops
  are not affected by the filter. Not measured.
- **Fix:** Get a timetable for each light rail system (for example Metrolink, Tyne and Wear Metro,
  the London Underground and DLR) and apply the same test. Per-network research (TASK-R1) and
  per-network buffers (TASK-25) are a v1.1 to-do. v1.0 uses 500 m everywhere (user decision, 2026-12-19).

### Coach stops are excluded when the filter is on

- **What:** Coach stops (BCQ) are dropped when `use_highly_serviced` is true. They count in the
  all-stops comparison.
- **Effect:** Coach-only stops do not add access in the headline figure. Not measured.
- **Fix:** Use coach timetables if they are available, or record the choice as a method decision.

### Rail platforms and station entrances are not matched to the timetable

- **What:** When the filter is on, NaPTAN platform (RPL) and station entrance (RSE) stops are not
  matched to the rail timetable. Only the station point (RLY) is matched and given the 1,000 m
  buffer.
- **Effect:** Platform and entrance points are dropped from the headline figure. They are normally
  close to the station point, so the effect should be small. Not measured.
- **Fix:** Match RPL and RSE stops to the station they belong to, through the TIPLOC in their
  ATCO code.

### The rail timetable covers National Rail only

- **What:** The CIF timetable covers National Rail passenger services, including local and
  commuter lines. It does not cover the London Underground, DLR, Metro or trams.
- **Effect:** Those systems are dealt with by the tram, metro and light rail rule above.
- **Fix:** As above.

## Geography and method

### Straight-line distance, whole output areas

- **What:** Distance is straight-line in EPSG:27700. An output area (OA) counts as served or not
  served as a whole, using its population-weighted centroid. There is no walking network.
- **Effect:** A person may be counted as served when the road route to the stop is much longer than
  the straight line. Rural OAs are most affected. Not measured.
- **Fix:** Use a walking network and count people, not OA centroids. This is a method change.

### Buffer sizes are fixed by the method

- **What:** Bus and coach stops have a 500 m buffer. Rail stops have a
  1,000 m buffer. Tram, metro and light rail stops (TMU, MET, PLT) are low capacity with a 500 m buffer
  (James, 2026-12-19, following the UN metadata, which lists trams with buses). Before that decision
  they had 1,000 m. Tram capacity differs between networks (for example Tyne and Wear Metro versus
  Manchester Metrolink), so a per-network buffer, each with a cited source, is a to-do for v1.1
  (TASK-R1 research, TASK-25).
- **Effect:** Results depend on these sizes. A different size would change the figures.
- **Fix:** Change only by a method decision.

### Northern Ireland centroids are geometric (v1.0 decision)

- **What:** Great Britain uses population-weighted OA centroids. Northern Ireland uses the geometric
  small-area centroids. Decision (James, 2026-12-19): accept them for v1.0.
- **Effect:** The Northern Ireland served share is bracketed: 25.63 % if only areas wholly inside a
  buffer count, 47.61 % if any touching area counts, 35.02 % with people spread evenly over each area.
  The pipeline gives 35.05 %.
- **Fix:** A population proxy is a to-do (prd.json TASK-27).

### Inactive stops (decision open)

- **What:** NaPTAN status is the current (2026) status, so whether a stop was active in 2011 cannot be
  known from the data we hold. 796 stop ids marked inactive have timetable departures on the test date
  (608 of them marked inactive in the stop file); `filter_stops` currently drops them.
- **Effect:** Dropped stops lower the served share. Not measured as a total.
- **Fix:** Open, not decided. TASK-R2(c) (NaPTAN creation dates) may inform it.

## How our method differs from the UN metadata

Source: UN Metadata for indicator 11.2.1, last updated 2025-04-23
(<https://unstats.un.org/sdgs/metadata/files/Metadata-11-02-01.pdf>).

### The highly serviced test is stricter than the UN core indicator

- **What:** The UN core indicator is spatial only: 500 m to a low-capacity stop, 1 km to a high-capacity
  stop. "Public transport with frequent service during peak travel times" is listed only as an
  additional criterion. The metadata says the methodology "does not address the performance of the
  system, such as frequency of service", and treats frequency as a secondary indicator. An Expert Group
  Meeting in Berlin, 19-20 October 2017, recommended 20 minutes average waiting time during peak hours
  (from 5 am to 9 pm). Our "highly serviced" filter (a departure in every clock hour 06:00-19:59 on one
  date) is a team choice carried over from the original ONS code; it is not in the UN core definition.
- **Effect:** Our headline is lower than the UN core indicator would give. The all-stops figure
  (`use_highly_serviced` false) is the closest to the UN core definition. Decision (James, 2026-12-19):
  keep the strictest test (14 of 14 hours) for v1.0, and report the all-stops figure next to the headline.
- **Fix:** Report both figures together. Any change of the headline test is a method decision.

### Tram and ferry capacity differ from the UN text

- **What:** The UN text lists trams with low-capacity systems ("buses, trams, and Bus Rapid Transit")
  and ferries with high-capacity systems ("trains, metros and ferries"). Our code now treats trams (PLT, TMU,
  MET) as low capacity at 500 m, as the UN text does (decision, 2026-12-19). Ferries and airports are not public transport for this indicator and are
  never counted (decision, James, 2026-12-18).
- **Effect:** Trams now agree with the UN text. Ferries still differ from it (a recorded user decision). The change from 1,000 m to 500 m for trams lowers the served share a little; not separated from the other changes in the v1.0 run.
- **Fix:** Trams: per-network research (TASK-R1) and buffers (TASK-25) are a v1.1 to-do. Ferries: a recorded user decision.

## Population and breakdowns

### Disability breakdown uses the census base

- **What:** The disability counts come from the 2011 census table QS303 (usual residents). The
  total and the sex, age and urban/rural breakdowns use mid-2011 estimates.
- **Effect:** Disabled plus non-disabled can differ slightly from the total. England and Wales has
  56,075,912 census usual residents and 56,170,927 in the mid-2011 estimates. See
  [Disability Data](data_quality.md#disability-data).
- **Fix:** Rescale the counts to the mid-2011 total, or report the bases separately. This is a
  method decision.

### Northern Ireland population is census shares scaled to the estimate

- **What:** The Northern Ireland population is the NISRA small area mid-2011 estimate (SAPE, `Flat`
  sheet, Year 2011), not the census count. Each small area's census sex, age and disability counts
  are scaled by its SAPE total divided by its census total, so every breakdown sums to the estimate.
  Non-disabled is the remainder after disabled. A small area with a census total of 0 but a SAPE
  estimate above 0 raises an error, because there is no breakdown to scale.
- **Effect:** The census only supplies the shares within each small area, so the NI breakdowns
  describe the mid-2011 estimate, as in England and Wales. The NI total of 1,814,297 is 0.19 % above
  1,810,863, the 2011 census figure the integration test is set against. The breakdowns are not
  compared with census counts.
- **Fix:** Decide whether NI breakdowns should be reported against the census base, as for England
  and Wales (see the disability entry above). This is a method decision.

### Scotland's mid-2011 base is per council

- **What:** Scotland's population base is the NRS mid-2011 estimate for each council, not for each
  output area. Each council's census counts are scaled by one factor so the council total matches
  its estimate. Councils are matched by their 2011 council codes.
- **Effect:** Within a council every OA is scaled by the same factor. Differences in population
  change between OAs in the same council are not captured. Not measured.
- **Fix:** Use a finer published mid-2011 estimate, if one exists, with an OA lookup to match it.
  This is a method decision.

### Scotland's mid-2011 figures were revised after Census 2022

- **What:** The Scottish base is from the NRS Mid-Year Population Estimates time series (published
  14 July 2026). NRS revised mid-2011 to mid-2021 after Census 2022, and this workbook holds the
  revised figures.
- **Effect:** The Scotland total is 5,299,900, the NRS mid-2011 estimate. The 2011 census count is
  5,295,403. The total can differ slightly from figures published in 2012.
- **Fix:** None needed for the figures. Compare with the 2012 publication only if a like-for-like
  check is wanted.

### Scotland's output counts are not rounded

- **What:** Scottish counts are scaled, so they are not whole people. They are written as unrounded
  floats.
- **Effect:** Counts in `SC_results.csv` can have decimal places. The totals are the scaled values,
  not whole numbers.
- **Fix:** Round at the output step if the SDG data team needs whole people.

### Northern Ireland has no urban/rural breakdown

- **What:** The Northern Ireland pipeline does not produce an urban/rural split. The column is
  added to the output but left blank.
- **Effect:** No urban/rural figures for Northern Ireland.
- **Fix:** Add an urban/rural classification for Northern Ireland, or record that the breakdown is
  not available.

### UK urban/rural rows are blank because Northern Ireland has no classification

- **What:** The UK table combines the three nations. Northern Ireland has no urban/rural
  classification, so the Urban/Rural breakdown cannot be summed across the UK. The UK urban/rural
  rows are left blank (NaN), because a figure for two nations would look like a UK result.
- **Effect:** No UK urban/rural figures. England and Wales and Scotland have their own rows.
- **Fix:** Add an urban/rural classification for Northern Ireland.

### Scotland and England and Wales define urban/rural differently

- **What:** Scotland uses the Scottish Government two-fold classification, where settlements of
  3,000 people or more are urban. England and Wales use the ONS 2011 rural-urban classification,
  where the urban threshold is settlements of 10,000 people or more.
- **Effect:** The two urban/rural splits cannot be compared directly, and are not comparable
  with each other. Do not read a gap between them as a real difference.
- **Fix:** Apply one definition to all nations, which needs a common classification.

## Pipeline and inputs

### Highly serviced files are reused

- **What:** `run_timetables` in `src/main.py` skips building the bus and train stop files if they
  already exist in `data/`. The same happens if `timetable_date` changes.
- **Effect:** Changing the date or the timetable files in `config.yaml` does not change the stops
  until the old files are deleted. The results would be stale without any warning.
- **Fix:** Delete `bus_highly_serviced_stops.feather` and `train_highly_serviced_stops.feather`
  after a change. Better: store the date and file names with the output and check them on each run.

### Rail timetable is a manual download

- **What:** The rail timetable (CIF) must be downloaded by hand from the Rail Data Marketplace. The
  file names are set in `config.yaml`. The current files are `RJTTF045MSN.txt` and
  `RJTTF045MCA.txt`.
- **Effect:** A new timetable release needs a new download and a config change. Old data stays in
  use until changed.
- **Fix:** Automate the download if the Rail Data Marketplace allows it under the licence, or add a
  check that warns when the file is older than the test date.

### Bus stop data and licence not recorded here

- **What:** The NaPTAN and BODS licence terms are not yet recorded in this register.
- **Effect:** Unknown until checked.
- **Fix:** Read the licence terms for NaPTAN and BODS, and add them to
  [data_sources.md](https://github.com/james-westwood/SDG_11.2.1/blob/master/data_sources.md).

### Downloads without a Content-Length are not length-checked

- **What:** `grab_zip` checks a download against its `Content-Length` header. A response without that
  header cannot be checked for length.
- **Effect:** A server that closes the connection cleanly part way through the body, without sending
  `Content-Length`, would produce a truncated file that is accepted as complete. BODS sends
  `Content-Length`, so the bus download is checked. Not measured for other sources.
- **Fix:** Open the archive to check it before use, for sources that do not send `Content-Length`.

### The BODS bus feed is not pinned

- **What:** The Great Britain bus timetable is downloaded from the Bus Open Data Service, which
  publishes a rolling current feed. The download is not pinned to a version. Since TASK-26 the feed
  is the 11 regional zips (`data/england_bus_timetable/raw/regional/`), each re-downloaded when it is
  missing or more than 7 days old. Their SHA-256 values are recorded in the output notes.
- **Effect:** Two downloads on 2026-12-11 and 2026-12-12 moved England and Wales from 70.05 % to
  69.72 % with no code change. The output notes record the SHA-256, file date and size of the zip
  used (and of the Translink and NIR zips), so a result can be tied to the exact feed.
- **Fix:** Archive the zip used for a release and quote its SHA-256.

### Bus feed has no stop times for about a third of trips (national feed, resolved)

- **What:** About 146,000 bus trips that run on the timetable date (32 %) have no rows at all in the
  BODS national GTFS `stop_times.txt`. This was checked by searching the file for those trip IDs.
  The cause is the truncated national file, see
  [The BODS bus feed appears cut off (TASK-18)](#the-bods-bus-feed-appears-cut-off-task-18).
- **Effect:** On the national file these trips contribute no stop calls, so bus stops served only
  by them were not counted. The regional feeds (`bus_feed: regional`, the default) fill the gap:
  in the run of 19 December 2026, 100 % of the 570,424 trips running on 13 January 2027 have
  stop times (the national file gave 67.3 % on its date).
- **Fix:** Done in TASK-26 (regional feeds). The national file is still selectable with
  `bus_feed: national`, but it is truncated and gives the gap described here.

### Some stations have no coordinates

- **What:** 52 CRS codes in the serviced MSN stations have no row in `station_locations.csv`. Most
  are not railway stations in this sense: buses, Ireland, Metrolink, Underground and
  pseudo-locations. About 15 real stations that opened after 2011 are also missing: the Elizabeth
  line codes, Barking Riverside, Wixams, Elland, White Rose, Charfield, Portishead, Pill, Henbury,
  Winslow and Wellington (Somerset).
- **Effect:** These stations are not counted. The stations that opened after 2011 did not exist in
  2011, which fits a 2011 population base, but they are left out because they have no coordinates,
  not because of a 2011 rule. The effect is not measured.
- **Fix:** Add coordinates for these codes to `station_locations.csv`, then rerun.

### Bus breakdown is by ATCO area, not local authority

- **What:** The per-group bus stop coverage file (`join_coverage_bus_stop_times_to_naptan_by_group.csv`)
  groups stops by the first three characters of their ATCO code.
- **Effect:** These groups do not follow local authority boundaries, so the file cannot be read
  directly against a list of local authorities. It is a coverage report, not part of the result.
- **Fix:** Map ATCO areas to local authorities, as TASK-18 needs.

## Licence and attribution

These terms come from the Rail Delivery Group (RDG) data sharing agreement for the rail timetable.
The full text is on the Rail Data Marketplace. See also the rail row in `data_sources.md`.

- **Research and analysis only.** The rail timetable may be used for research and analysis only.
- **No redistribution.** Raw timetable files must not be redistributed. Only registered Rail Data
  Marketplace users may hold them. They are never committed to the repository or backed up outside
  the UK and Europe.
- **Use within the UK and Europe only.**
- **Attribution.** Credit the Rail Delivery Group as the source. The required line is:
  "Contains timetable data from the Rail Delivery Group (Rail Data Marketplace)."
- **No endorsement.** Do not imply that the Rail Delivery Group endorses the results.
- **Not misleading.** Outputs must not be presented in a misleading way. The 2011 population and
  current network are described in the caveat in `README.md`.
- **Report defects.** Report any data defects to the publisher.

## Northern Ireland timetable guards (FIX-11)

- The NI build stops with an error if an input file has no running journeys on its date, if the rail
  result is empty, if more than `max_unlocated` (0.5 %) of highly serviced stops have no location, or
  if a stop falls outside Easting 20,000 to 200,000 and Northing 380,000 to 620,000.
- Each run extracts the NI zips again (up to about 150 MB each) into `xml/<zip name>/`.
- The rail join minimum (`join_coverage.ni_rail_stop_locations`, 0.95) is set without a real-run
  observation. Reset it from the next real run.

## Rounding of published counts (FIX-13)

- Published counts are whole people. Only the UK table is rounded, after all calculation: Local authority counts are rounded by the largest-remainder method so that Served + Unserved = Total and the sex, age and urban/rural categories add up to their total. Nation counts are the sum of their local authorities and the UK counts the sum of the nations. Percentages are recomputed from the rounded counts. The nation result files and all internal results stay unrounded.
- Effect: a published count can differ from the unrounded figure by under one person per local authority, and a nation or UK count by under one person per local authority summed. The UK headline percentage moves by less than 0.001 points.

## Population by local authority against the 2011 census (FIX-14)

- **What:** England and Wales population comes from the mid-2011 estimates. The census count is for census day (27 March 2011). Scotland is scaled to mid-2011 estimates per council, and Northern Ireland per small area. The census reference is built by `scripts/build_census_reference.py` (391 authorities).
- **Effect:** National totals are within 0.2 % of the census, but 37 of 391 authorities differ by more than 0.5 % (36 in England and Wales, 1 in Scotland, none in Northern Ireland). The largest is Richmondshire at +2.5 %. Oxford and Cambridge are below the census (−1.1 % and −0.9 %). The cause has not been confirmed per authority. The likely reasons are the estimate date and the way estimates treat students and armed forces, which has not been checked here.
- **Fix:** Decide whether a 0.5 % tolerance per authority is right, or whether the difference is explained in the README. The full list is in `docs/qa_report.md`.

## Scotland and UK table guard rails (FIX-12)

- **Stops with an error, not a repair.** The Scotland build raises if an OA code repeats in the OA to council lookup, age, disability, urban/rural or centroid table (it no longer drops duplicates silently), if the stops or centroid file is missing or empty, if fewer than 99.9 % of OAs have a centroid, if the centroids are not in EPSG:27700, or if the mid-2011 table repeats a council.
- **Scale factors.** Every Scotland council scale factor (mid-2011 estimate / census total) must be between 0.9 and 1.1; the range is logged each run. A council outside it stops the run. The real range is 0.9967 to 1.0087.
- **UK table.** All nations must have the same single Year and a Series of blank, `Served` or `Unserved`. Every nation must carry the full Sex, Age (19 bins) and Urban/Rural category sets, except the breakdowns listed in `uk_table.NATION_LACKS_BREAKDOWN` (Northern Ireland has no Urban/Rural). A partial set now stops the run. The UK counts must equal the sum of the nations after rounding.
- **Not checked:** Disability Status is still not sum-checked (its census base differs, FIX-02).

## The BODS bus feed appears cut off (TASK-18)

- **What:** In the 2026-12-12 download, `stop_times.txt` is 6,438,256,715 bytes inside the zip and `shapes.txt` is 6,438,256,657 bytes. On 2026-12-16, 149,722 of 457,362 running trips (32.7 %) have no stop times. Every trip after one trip id has none, and every trip before it has them. The loss is spread evenly across operators (29 to 36 %) and ATCO areas (29 to 35 %).
- **Effect:** A third of bus trips are missing, so bus stops are understated. Stops with one departure an hour are hit hardest, because a missing trip leaves a gap in an hour. The headline figures for England and Wales and Scotland were lower than a complete feed gives. The size of the effect is measured below (TASK-26).
- **Cause, as found in TASK-18:** BODS caps the generated national file at about 6.44 GB (inferred then, not confirmed). See `docs/reviews/M3_low_areas.md`. TASK-26 found the regional feeds complete.
- **Fix:** Done in TASK-26 (merged in this PR). The bus step reads the 11 BODS regional feeds (`bus_feed: regional`,
  the default), one region at a time, and merges them.

**Measured in TASK-26 (run of 19 December 2026, regional feeds downloaded that day):**

- The regional `stop_times.txt` files add up to 10.8 GB. The national file's `stop_times.txt` is
  6,438,256,715 bytes, which is the cap. Trips running on 13 January 2027 that have stop times: 100 %
  (570,424 trips), against 67.3 % on the national file.
- Headline in this run (highly serviced, `use_highly_serviced: true`; bus tested 13 January 2027, rail
  16 December 2026, trams at 1,000 m): England and Wales **78.40 %** (44,038,218 of 56,170,927),
  Scotland **79.77 %** (4,227,994 of 5,299,900). Previously 69.72 % and 67.64 % on the national file
  (test date 16 December 2026). UK 77.27 %, Northern Ireland unchanged at 35.05 % (it uses Translink
  data, not BODS). The 2026 network headline is now England and Wales 78.23 %, Scotland 79.70 %, UK 77.11 %
  (rail on 13 January 2027, trams at 500 m).
- Highly serviced bus stops, Great Britain: 138,918 (England, Wales and Scotland in one file).
  Peak memory 6.3 GB RSS, about 12 minutes for the bus step.
- **The rise to 78.40 % mixes two changes, and they have not been separated.** The feed is now complete,
  and the bus test date moved from 16 December 2026 to 13 January 2027. So that figure is not a like
  for like correction of the 16 December result. The effect of each has not been measured.
- **The rise from 69.72 % to 78.23 % (2026 network) mixes three changes:** the complete feed, the test
  date (bus and rail both moved to 13 January 2027), and trams at 500 m instead of 1,000 m. The step
  from 78.40 % to 78.23 % mixes the rail test date and the tram buffer. None has been separated.
- **Date caveat.** The 13 January 2027 test uses the published timetable for a future Wednesday, not
  observed running. Service on that day may differ from what is published.
- **Lowest local authorities in this run (served %):** Comhairle nan Eilean Siar, Isles of Scilly and
  Shetland Islands 0.00; Fermanagh and Omagh 3.51; Mid Ulster 4.31; Newry, Mourne and Down 5.86;
  Powys 12.10; Telford and Wrekin 13.25. South Kesteven rose from 12.41 to 32.68, South
  Northamptonshire from 4.87 to 34.41, Cotswold from 10.87 to 22.15.

**Known minor issues from the TASK-26 QA** (not affecting the headline):

- `load_regional_feed` extracts one region's `stop_times.txt` (up to about 1.6 GB) to the system
  temporary directory. On the run machine that directory is RAM-backed (tmpfs), and tmpfs pages
  count against the memory cap. Run the bus step under the memory cap with enough headroom.
- `merge_trips` keeps the first `service_id` when the same `trip_id` has different `service_id`
  values in two regions. This is not asserted in code. It would change the join-coverage rate, not
  the result.

## 2011 stop list (TASK-28)

- **What:** The 2011 stop list is the October 2011 NaPTAN from the DfT NPTDR snapshot (406,873 rows, 405,032 kept after the stop-type filter; ACT 380,448, DEL 24,537, PEN 47). It is built by `scripts/build_nptdr_stops_2011.py` into the same columns as the 2026 `Stops.feather`. It is used by the 2011 network run (`input_vintage: '2011'`, TASK-30).
- **Effect:** DEL stops are kept as `inactive` and dropped later by `filter_stops`. The stops are from October 2011, not the March 2011 census date. NaPTAN carries no Northern Ireland stops from this source.
- **Fix:** None needed.

## 2011 timetables from the NPTDR snapshot (TASK-29)

- **What:** The 2011 highly serviced bus and rail stops are built from DfT's October 2011 NPTDR ATCO-CIF files for Wednesday 5 October 2011 (the sample week is 3 to 9 October 2011), with the same test as the 2026 build: a boardable departure in every clock hour 06:00 to 19:59. Used by the 2011 network run (`input_vintage: '2011'`, TASK-30).
- **Real run (memory-capped, 2 m 40 s, 0.7 GB peak):** bus 1,106,877 journeys read, 482,618 running on the date, 129,332 highly serviced stops; rail 53,975 journeys read, 21,927 running, 2,046 highly serviced stations. 100,469 of the 138,918 stops highly serviced in the 2026 bus file are also highly serviced in 2011 (the 2011 count includes BCQ stops that the later E&W step drops, so the counts are on a slightly different basis). Join coverage: 99.95 % of bus locations with departures are in the 2011 stops (149 of 307,886 are missing, mostly `0000SPT*` codes, Strathclyde); every rail location has coordinates. The bus join only tests that a code is in the stops file; codes dropped later for stop type, status or coordinates are counted in the report, not in the rate.
- **Weaknesses of the source:** Southampton, parts of Hampshire and Portsmouth bus data are the 2010 data re-issued and are not in the national bus file; the Bedfordshire subnet is the week of 10 to 16 October; services crossing regions can appear twice (it does not change the yes/no test, only a duplicate count, and the duplicate key includes the first date so some copies are not matched); many bus times between timing points are interpolated; the rail file is labelled "for initial analysis".
- **Rules chosen:** a term-time-only journey (flag T) runs and a holiday-only journey (flag H) does not on 5 October; a QE removal beats a QE addition if both cover the date; the bank holiday flag is ignored (5 October is not a bank holiday); a last date of 99999999 means open ended; departure times of 24:00 or later are not carried over from the previous day's journeys; the rail boarding codes are T, U, B and P (R request stops and D set-down are not counted, as the 2026 rule T/TB/U); coach stops are dropped and tram/metro stops are always counted, as in the 2026 run.
- **Rail codes:** in the 2011 file `tiploc_code` and `crs_code` are both the ATCO code without the leading `9100`, so they do not match real CRS codes.
- **Fix:** None needed for these items.

## Closer-to-2011 inputs (TASK-R2)

- **What:** The 2026 network's timetables are from 2026 and its stop list is the 2026 NaPTAN. DfT's October 2011 NPTDR snapshot (stops and timetables for Great Britain, week of 3 to 9 October 2011) is used for the 2011 network (`input_vintage: '2011'`, TASK-30). See [Closer-to-2011 inputs](research_2011_inputs.md).
- **Effect (measured, England and Wales only, sensitivity on the 2026 highly serviced stops):** dropping the 10,462 bus stops with a NaPTAN creation date after 2011 would cut the served share from 69.29 % to 65.11 %. That test over-removes, because 8,363 of those stops were in the 2011 NaPTAN. Keeping only bus stops active in the 2011 NaPTAN gives 68.93 %. Dropping the 48 rail stations not open in 2011-12 gives 69.22 %. Neither replaces a 2011 timetable.
- **Inactive stops:** the pipeline drops 47,695 stops that NaPTAN marks inactive today. 26,988 of the kept types (57 %) were active in the October 2011 NaPTAN.
- **Not available:** a 2011 timetable for Northern Ireland. No separate 2011 rail archive was found other than the NPTDR rail file.
- **Fix:** Follow-up tasks are proposed at the end of the research page; the user decides which go into v1.0.

## Findings from the 2026-12-19 adversarial review

On 2026-12-19 the 2011 network run was reviewed with Qwen3.8 Max (verdict: PROCEED WITH CHANGES). Findings
(a) to (g) below were checked against the code and data. Finding (d) is open.

### (a) Repeated trip ids across BODS regions are the same trip

- **What:** The same `trip_id` appears in more than one BODS regional feed. Measured: 137,678 repeated ids,
  0 with a different `route_id` or `service_id`. In a sample of 3,000 repeated trips, all 3,000 have the
  same stop set.
- **Effect:** In every measured respect the copies are identical, so keeping one copy does not change the
  hourly test. Not separately tested beyond the sample.
- **Fix:** None needed. `merge_trips` keeps the first copy.

### (b) The 13 January 2027 bus test day is close to the feed's peak

- **What:** On 13 January 2027 every BODS regional feed has 96 to 100 % of its own peak running-trip count
  over the Wednesdays from 23 December 2026 to 24 February 2027 (London 96.3 %, Yorkshire 97.8 %).
- **Effect:** The bus test day is close to the busiest Wednesday in that window, so the bus figure describes
  a high-service day in the published timetable rather than a typical one. Not measured.
- **Fix:** Test several Wednesdays and report the spread (see "One date only").

### (c) The bus test date is a published timetable, not observed running

- **What:** `bus_timetable_date` (13 January 2027) is a future date. The BODS feeds describe the timetable
  published for that day; no observed running data is used.
- **Effect:** The bus figure describes the published timetable for that Wednesday. Service actually run may
  differ.
- **Fix:** Compare with observed running when it is available, or test several dates.

### (d) The 2011 "QS transaction", term and QE flags are being checked (open)

- **What:** The NPTDR bus data has a "QS transaction" field (values N, D and R), term-time flags, and QE
  exception records. The review asked whether the 2011 build handles them correctly. The rules chosen so far
  are in the TASK-29 entry above.
- **Effect:** Not yet measured.
- **Fix:** Results will be added in the next update of this page.

### (e) The 2011 rail `crs_code` is a TIPLOC-style code, and the 2011 `NaptanCode` comes from SMSNumber

- **What:** In the 2011 rail file the `crs_code` column holds the TIPLOC-style code, not a real CRS code. In
  the 2011 stops file, `NaptanCode` is taken from the NaPTAN `SMSNumber` column.
- **Effect:** A 2011 rail `crs_code` cannot be matched to CRS-based data. The `NaptanCode` values match the
  2026 `NaptanCode` on a sample row, which is the only row checked.
- **Fix:** Check the whole column against the 2026 file if it is used for anything beyond the stop list.

### (f) 149 bus locations missing from the 2011 stops file are mostly 0000SPT codes (not sized)

- **What:** In the 2011 bus build, 149 of 307,886 bus locations with departures are not in the 2011 stops
  file. Most are `0000SPT` codes, which are Strathclyde.
- **Effect:** About 0.05 % of bus locations are dropped, mostly in Strathclyde. Their effect on the Scotland
  served share is not sized.
- **Fix:** Size the effect on the Strathclyde councils, or find the missing codes in another source.

### (g) The strict hourly test stays

- **What:** The review questioned the every-hour test (a departure in each clock hour from 06:00 to 19:59).
- **Effect:** The headline is stricter than the UN core indicator, as described in
  "The highly serviced test is stricter than the UN core indicator" above.
- **Fix:** Kept as a team choice (2026-12-19). Any change is a method decision.
