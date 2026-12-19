# TASK-18: low served-percentage areas, bus trip loss and Northern Ireland checks

This is a report only. No code or config was changed. Everything marked **measured** was computed from the files in `data/` on
2026-12-18. Anything marked **inferred** is a reading of the measurements, not a measurement.

Run settings: `timetable_date` 2026-12-16 (a Wednesday), window 06:00 to 19:59 (14 clock hours), buffers 500 m (bus) and 1000 m (rail),
NaPTAN stops kept by `filter_stops`. The bus feed is the BODS GTFS downloaded 2026-12-12. The UK table figures below are from
`SDG_11.2.1_UK_2011.csv`. They differ a little from the ones in the task text, because the feed changed after those were quoted.

| Local authority | Population | Served | Served % (UK table) | Served % in the task text |
|---|---|---|---|---|
| South Kesteven | 134,125 | 16,646 | 12.41 | 13.2 |
| South Northamptonshire | 85,446 | 4,160 | 4.87 | 5.4 |
| Cotswold | 83,180 | 9,044 | 10.87 | 11.5 |

My own calculation (bus stop hours from the GTFS plus the rail and OA files) reproduces all three served counts exactly, and the
86,720 highly serviced bus stops in `bus_highly_serviced_stops.feather` exactly.

## Summary

1. **The BODS bus feed is cut off.** `stop_times.txt` stops at 6,438,256,715 bytes, which is exactly the size listed for it inside
   `itm_all_gtfs.zip`. So the file on disk is what BODS published, not a failed unzip. Every trip with a `trip_id` above
   `VJac78395c...` has no stop times. That is 149,722 of the 457,362 trips running on 2026-12-16 (32.7 %). Nothing is lost below
   that id and nothing is kept above it. The loss is the same in every operator and area, so it is not concentrated where served %
   is lowest. It does hurt low-frequency (rural) stops most (see 4a and the model).
2. **The 06:00 hour is not the main cause.** Dropping only the 06:00 hour moves South Kesteven from 12.41 % to 12.60 %. The 19:00 hour
   alone gives 17.27 %. Dropping both ends (a 07:00 to 18:59 test) gives 53.32 %. In South Kesteven 120 stops cover exactly hours 07
   to 18 and nothing else. They are Grantham town routes (TransportConnect, Centrebus, Delaine) whose observed first departure is
   about 07:00 and last about 18:45.
3. **In all three areas almost all the served people come from rail (1 km), not buses.** South Kesteven: 14,810 of 16,646 are within
   1 km of a highly serviced station (Grantham and Stamford). Bus alone serves 3,929.
4. **Stop ids and operators are not the problem.** Every stop id in the three areas matches NaPTAN. No operator is missing that I can
   tell from the feed alone (see 1). Grantham station is in the rail output, with a departure in all 14 hours.
5. **Northern Ireland is in line with rural Great Britain**, not low. NI without Belfast is 21.55 %, against rural E&W 21.79 %. The
   centroid choice moves NI between 25.6 % and 47.6 % at the extremes, with 35.0 % if people are spread evenly over each small area.

## 1. The three low areas

### How each stop was counted (measured)

- Stops: NaPTAN stops inside the 2011 LAD boundary after `filter_stops` (bus, rail and tram types, status active, pending or new).
- Departures: boardable rows (`pickup_type` 0 or empty) of trips whose `service_id` runs on 2026-12-16, by the hour of `departure_time`.
- A stop is highly serviced if it has at least one departure in each of the 14 hours. This is the pipeline test.

| | South Kesteven | South Northamptonshire | Cotswold |
|---|---|---|---|
| NaPTAN stops in the LA | 1,101 | 740 | 1,430 |
| ATCO prefix of nearly all of them | 270 | 300 | 160 |
| Stops with no boardable departure 06:00 to 19:59 | 320 | 427 | 683 |
| Stops with a departure in every hour (14 of 14) | 3 | 3 | 4 |
| Stops with 13 hours | 24 | 17 | 5 |
| Stops with 12 hours | 142 | 18 | 15 |
| Highly serviced rail stations in the LA | Grantham, Stamford | Kings Sutton | Kemble, Moreton-in-Marsh |

### Stops with at least one departure, per clock hour

| Hour | 06 | 07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| South Kesteven (781 stops with any) | 108 | 385 | 426 | 500 | 477 | 488 | 414 | 463 | 393 | 400 | 479 | 442 | 362 | 133 |
| South Northamptonshire (313) | 108 | 184 | 134 | 182 | 191 | 193 | 186 | 222 | 232 | 206 | 227 | 144 | 179 | 145 |
| Cotswold (747) | 91 | 239 | 287 | 280 | 252 | 273 | 331 | 350 | 298 | 224 | 318 | 219 | 231 | 223 |

South Kesteven drops sharply at 06:00 (108) and 19:00 (133). That is the pattern of a service day of about 07:00 to 19:00.

### The stops that pass (departures per hour 06 to 19)

| Stop | 06 | 07 | 08 | 09 | 10 | 11 | 12 | 13 | 14 | 15 | 16 | 17 | 18 | 19 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Slate Mill Place, Grantham (270002701478) | 1 | 2 | 4 | 5 | 4 | 4 | 4 | 4 | 3 | 6 | 9 | 1 | 4 | 1 |
| Finkin Street, Grantham (2700LGHS4068) | 1 | 2 | 4 | 5 | 5 | 5 | 6 | 6 | 2 | 4 | 9 | 2 | 3 | 2 |
| The King's School, Grantham (2700LGKS0821) | 1 | 2 | 2 | 5 | 4 | 4 | 4 | 4 | 3 | 4 | 11 | 1 | 4 | 1 |
| Saxon Avenue Roundabout, near Northampton (300000806RE) | 2 | 2 | 3 | 4 | 1 | 3 | 2 | 3 | 4 | 3 | 1 | 3 | 2 | 2 |
| Saxon Avenue Roundabout, near Northampton (300000806RW) | 1 | 5 | 1 | 3 | 3 | 4 | 3 | 2 | 3 | 1 | 3 | 2 | 2 | 3 |
| Lake, near Northampton (300000806SA) | 6 | 4 | 6 | 13 | 8 | 14 | 8 | 13 | 12 | 7 | 14 | 5 | 8 | 3 |
| Bristol Road, Cirencester (1600GL1305) | 1 | 1 | 9 | 1 | 4 | 4 | 6 | 2 | 2 | 1 | 2 | 3 | 1 | 1 |
| Beeches Car Park, Cirencester (1600GL1272) | 1 | 4 | 6 | 3 | 4 | 4 | 2 | 7 | 3 | 2 | 2 | 3 | 1 | 2 |
| Phoenix Way, Cirencester (1600GLC424) | 1 | 1 | 9 | 1 | 4 | 4 | 6 | 2 | 2 | 1 | 2 | 3 | 1 | 1 |
| Hospital, Cirencester (1600GLC129) | 1 | 2 | 18 | 3 | 5 | 4 | 12 | 2 | 2 | 3 | 2 | 3 | 1 | 1 |

(The place names are my reading of the coordinates: Grantham about E 491400 N 336000, Cirencester about E 402000 N 201700, and the three Saxon Avenue and Lake stops about E 476000 N 255000, on the edge of Northampton. NaPTAN's town field was not in the stops file used.) The 06:00 and 19:00 hours are 1 or 2 departures at
nearly every passing stop, so one lost or missing trip would fail them.

### Which hours fail (stops that miss only one or two hours)

| | South Kesteven | South Northamptonshire | Cotswold |
|---|---|---|---|
| 13-hour stops: the missing hour | 06:00 (6), 07 (1), 09 (1), 10 (9), 18 (2), 19 (5) | 06 (8), 07 (2), 08 (5), 15 (2) | 06 (2), 09 (1), 18 (2) |
| 12-hour stops: most common missing pair | 06 and 19 (120 of 142) | 07 and 18 (5 of 18) | 06 and 19 (7 of 15) |
| Stops with 11 or more hours that fail 06:00 | 183 | 41 | 26 |
| Stops with 11 or more hours that fail 19:00 | 181 | 5 | 8 |

Grantham itself (174 stops within 2 km of the station, 143 with any departure): 11 stops have a 06:00 departure and 26 have a 19:00
departure. Of the 35 Grantham stops with 12 or more hours, 31 miss 06:00 and 23 miss 19:00.

The 120 South Kesteven stops that cover exactly 07 to 18 are served by routes 1K, 15B, 18B, 18S, 4P, 4R, 4S (TransportConnect),
1 (Centrebus) and 101 (Delaine). Their observed first departures are 07:00 to 07:51 and last departures 17:51 to 19:00. **Inferred:**
this is a real Wednesday service span in the schedule, not random loss. Missing trips from the feed cut (see 4a) could also hide a
06:xx or 19:xx trip, and the feed cannot tell the two apart.

### What changes the answer (measured, population-weighted OA centroids, same buffers)

| Scenario | South Kesteven | South Northamptonshire | Cotswold |
|---|---|---|---|
| Pipeline: 14 of 14 hours | 12.41 % | 4.87 % | 10.87 % |
| Rail only (highly serviced stations, 1 km) | 11.04 % | 2.49 % | 5.42 % |
| Bus only (14 of 14 hours) | 2.93 % | 2.38 % | 5.45 % |
| Drop the 06:00 hour (07 to 19) | 12.60 % | 6.68 % | 11.87 % |
| Drop the 19:00 hour (06 to 18) | 17.27 % | 4.87 % | 10.87 % |
| Drop both (07 to 18) | 53.32 % | 6.68 % | 16.18 % |
| At least 12 of the 14 hours | 63.27 % | 26.80 % | 23.79 % |
| At least 10 of the 14 hours | 75.16 % | 50.59 % | 37.77 % |
| Any departure in the window | 93.82 % | 72.71 % | 85.21 % |
| Every bus stop in NaPTAN, no timetable test | 95.98 % | 98.88 % | 98.85 % |

### Causes, per area

- **South Kesteven.** **Measured:** the hours test (all 14 hours) is the cause. 93.8 % of people are within reach of some stop with a
  departure in the window (or a highly serviced station), and 96.0 % within reach of any stop. Only 12.4 % pass the test, almost all through the two stations. **Inferred:** the main
  driver is the service day. About 120 stops have service from about 07:00 to about 18:45, so they fail both end hours. The cut in
  the feed adds to this and cannot be separated from it.
- **South Northamptonshire.** **Measured:** 427 of 740 stops have no departure at all on the date. Even "any departure" gives only 72.7 %,
  and 12 of 14 hours gives 26.8 %. **Inferred:** a thin rural network. Hourly-or-better all-day service exists at three stops
  on the edge of Northampton and at Kings Sutton station.
- **Cotswold.** **Measured:** 683 of 1,430 stops have no departure. Passing bus stops are all in Cirencester. Rail (Kemble,
  Moreton-in-Marsh) and Cirencester account for the whole 10.9 %. **Inferred:** a thin rural network, plus the 06:00 and 19:00 hours.

### Stop id matching, operators and Grantham station

- **Stop ids that do not match NaPTAN (measured):** 173 of 298,566 stop ids with a departure in the window. None have the South
  Kesteven prefix 270. Two have prefix 160 (Cotswold) and four have prefix 300 (South Northamptonshire). Nothing here explains a low area.
- **NaPTAN stops removed by `filter_stops` that still have a timetable (measured):** 796 stop ids (608 marked inactive, 188 active
  but of ferry or taxi type). In the three areas the count is 9 (270), 12 (300) and 1 (160). This is small, but it is worth knowing
  that 603 inactive bus stops (BCT) in England carry timetable departures on this date and are dropped.
- **Operators in the BODS feed for each area (measured, running trips that call at stops in the area):** South Kesteven:
  TransportConnect (250 trips), Centrebus (126), Delaine (94), Bland's (27), Stagecoach East Midlands (24), Sleafordian (11) and
  four small coach firms. South Northamptonshire: Stagecoach Midlands (204), FlixBus (133), Stagecoach Oxfordshire (39), Arriva
  Beds and Bucks (9). Cotswold: Stagecoach West (89), Pulhams (84), Swindon's Bus Company (39), Cotswold Green (24), Stagecoach Midlands
  (20), National Express (10), Bennetts and others. **Not measured:** whether an operator that runs in these areas is absent from
  BODS. I cannot tell that from the feed. It would need the local authority's own list of registered services.
- **Grantham station in the rail output (measured):** yes. TIPLOC `GTHM`, CRS `GRA`, E 491400 N 335200, matched to NaPTAN `9100GTHM`.
  Departures per hour 06 to 19 on 2026-12-16: 4, 8, 11, 10, 9, 11, 9, 11, 9, 11, 8, 9, 10, 9. Stamford (`STAMFD`) is also in, with
  1 to 3 per hour. Ancaster (`ANCASTR`) is not (7 of 14 hours). Grantham and Stamford together serve 14,810 people in the LA
  (11.04 %), so rail is working as designed here.
- The one other possible cause is the 1 km cap: 1,000 m around stations is small compared with the area of a district.

## 2. M4 addition (a): the 32 % of bus trips with no stop times

### What was measured

- 457,362 trips run on 2026-12-16. 307,640 have stop_times rows. 149,722 (32.74 %) have none. This is the join coverage figure
  (0.6726, minimum allowed 0.65), so the check passes.
- Over the whole feed it is the same: 2,791,910 trips, 1,880,446 with stop times (32.6 % without).
- **Cut-off.** Of the trips running on the date, every trip with a `trip_id` at or below `VJac78395c4e63baed44af7b1d6e7c1487ace38b0a`
  has stop times. Every trip above it has none. The ids are hashes, so this removes a random one third of trips in every route and
  operator. `stop_times.txt` is 6,438,256,715 bytes, equal to its size in the zip listing. The listing for `shapes.txt` is 6,438,256,657
  bytes. **Inferred:** BODS caps generated GTFS files at about 6.44 GB, so a re-download gives the same result. The previous download
  (`old_truncated_20261212`) was within 13 bytes of the same size.
- **By operator (agency).** There are 572 agencies on the date. For the 128 with at least 500 trips the loss is 29.2 % to 35.6 %
  (mean 32.7 %, spread 1.1 points). The large ones: West Midlands Bus 33.6 %, Go Ahead London 32.3 %, Bee Network 32.9 %, First Bristol
  33.2 %, Stagecoach East Midlands 32.6 %. Six small agencies lose everything (1 or 2 trips each). 24 agencies lose nothing.
- **By ATCO area prefix.** A lost trip has no stops, so its area cannot be read directly. I gave each route the area prefix of its
  stops, from its trips that do have rows. 864 trips (0.6 %) are in 518 routes with no rows at all and cannot be placed. Across the 119
  placed prefixes with at least 500 trips the loss is 29.3 % to 35.4 % (the quartiles are 31.8 % to 33.3 %). The three low LAs: 270 (South Kesteven)
  31.1 %, 300 (South Northamptonshire) 31.8 %, 160 (Cotswold) 32.9 %.

### Is the loss concentrated where served % is lowest?

**No.** The loss is close to uniform. South Kesteven (31.1 %), South Northamptonshire (31.8 %) and Cotswold (32.9 %) are at or just below
the national average, and the highest-loss areas (such as prefix 010, 33.8 %) are not the lowest-served areas.

### Where it does bite (inferred)

The loss is uniform in trips but not in effect. A stop is highly serviced only if every one of 14 hours keeps a trip. If each trip is
independently kept with probability 0.673 (which the id cut-off suggests), the chance that a stop with this true service passes is:

| True departures in each hour | 1 | 2 | 3 | 4 |
|---|---|---|---|---|
| Chance all 14 hours survive | 0.4 % | 20 % | 61 % | 85 % |

(1 - 0.327^n per hour, to the power 14. It treats trips as independent and ignores trips that are in one hour only.) So the loss
removes nearly every hourly-service stop, and few of the frequent ones. Rural and edge-of-town areas with hourly buses are hit
hardest, which is where served % is already lowest. I cannot say how many more people would be served on a complete feed. It cannot be
recovered from this feed.

## 3. M4 addition (b): Northern Ireland against rural England, Wales and Scotland

| Area | Served % |
|---|---|
| E&W urban | 80.57 |
| Scotland urban | 84.65 |
| Scotland rural | 28.76 |
| E&W rural | 21.79 |
| **NI overall** | **35.05** |
| NI without Belfast (1,480,423 people) | 21.55 |
| Belfast (333,874) | 94.92 |

NI has no urban/rural split in the pipeline, so there is no direct match. Belfast alone is 94.9 %, in line with the urban GB figures
(80.6 % and 84.7 %). The rest of NI (21.55 %) is within 0.3 points of rural E&W (21.79 %) and 7 points below rural Scotland (28.76 %).
The rest of NI is not all rural, so this is a loose comparison. **Inferred:** NI is not out of line. Across the eleven councils: Belfast 94.9,
Antrim and Newtownabbey 47.3, Lisburn and Castlereagh 41.2, Ards and North Down 29.2, Mid and East Antrim 27.3, Derry and Strabane 21.4,
Armagh, Banbridge and Craigavon 18.7, Causeway Coast and Glens 18.4, Newry, Mourne and Down 5.9, Mid Ulster 4.3, Fermanagh and
Omagh 3.5. The three lowest are the most rural. NI uses 1,487 highly serviced bus stops and 86 rail stations (Translink data, rail on
2026-12-02, other dates on 2026-12-16).

## 4. M4 addition (c): NI and the choice of small area centroid

### What the code does (measured)

- NI uses the `X_COORD` and `Y_COORD` of each SA2011 polygon. These are the **polygon's geometric centroid**: they are within 0.4 m (median)
  of the centroid of the polygon (99th percentile 0.7 m, maximum 126 m). They are not population weighted. England, Wales and Scotland
  use population-weighted OA centroids. NISRA publishes no 2011 population-weighted SA centroids.
- 4,537 small areas, median population 345, median area 16.9 ha. 496 areas over 1,000 ha hold 250,958 people (13.8 %).

### Method used here, and its limits

No population-weighted centroids exist for NI, and there are no OA polygons for England and Wales on disk either, so the effect cannot be
checked against GB. Instead I bracketed the answer with the SA polygons (transformed from the shapefile's Irish Grid to EPSG:27700),
using the same highly serviced stops and buffers as the run:

- **Lower bound:** a small area counts as served only if the whole polygon lies inside the union of the stop buffers.
- **Upper bound:** a small area counts as served if the polygon touches any buffer.
- **Uniform:** each area contributes its population times the share of its polygon area inside the buffers (people spread evenly over the area).
- **Shift test:** move every centroid by a random distance (normal, sd 100, 250, 500 m, 20 repeats) and rerun.

Limits: the bounds treat a small area as all-or-nothing and are far apart for large rural areas. The uniform case is wrong for rural
areas, where people live along roads and in villages, which is also where stops are. It is a bracket, not an estimate of the true value.

### Results (measured)

| Method | Served | Served % |
|---|---|---|
| Pipeline (geometric centroid) | 635,936 | 35.05 |
| Lower bound (whole area inside a buffer) | 464,981 | 25.63 |
| Upper bound (area touches a buffer) | 863,738 | 47.61 |
| Uniform over area | 635,433 | 35.02 |
| Centroids shifted, sd 100 m | | 34.87 (34.47 to 35.25) |
| Centroids shifted, sd 250 m | | 34.27 (33.48 to 34.94) |
| Centroids shifted, sd 500 m | | 32.49 (31.40 to 33.53) |

440 small areas have a served centroid but are not wholly covered. 491 have an unserved centroid but touch a buffer.

By area size (people in size class: centroid, lower, upper, uniform):

| Area size | Small areas | Population | Centroid % | Lower % | Upper % | Uniform % |
|---|---|---|---|---|---|---|
| under 10 ha | 1,702 | 510,169 | 70.40 | 61.49 | 76.24 | 69.89 |
| 10 to 50 ha | 1,271 | 525,008 | 44.54 | 27.64 | 57.11 | 44.05 |
| 50 to 200 ha | 424 | 216,552 | 15.73 | 2.86 | 40.36 | 17.23 |
| 200 to 1,000 ha | 644 | 311,610 | 2.85 | 0.00 | 22.23 | 3.16 |
| over 1,000 ha | 496 | 250,958 | 0.00 | 0.00 | 7.28 | 0.16 |

By council (centroid, lower, upper, uniform), the biggest gaps: Fermanagh and Omagh 3.51 (0.00 to 8.52, uniform 2.53), Mid Ulster 4.31
(0.37 to 16.79), Newry, Mourne and Down 5.86 (0.68 to 18.11), Causeway Coast and Glens 18.37 (7.97 to 33.34), Belfast 94.92 (83.83 to
99.94, uniform 94.43). The full table is in the scratch output only.

### Reading (inferred)

The geometric centroid is not biased overall in this test: the pipeline figure and the uniform-spread figure are 35.05 % and 35.02 %.
Any real bias is in the rural councils, where the size of the area makes the centroid a poor guess for where people live. A shift of
100 to 250 m costs under 1 point. The honest range for NI is about 26 % to 48 %, and the headline sits in the middle of it. Fermanagh
and Omagh, Mid Ulster, and Newry, Mourne and Down should be quoted with that caveat. The 250,958 people in areas over 1,000 ha are
counted as 0.0 % served at the centroid. Some of them live near a stop.

## Proposed tasks (not created)

1. **Feed cut-off.** Check whether BODS publishes regional GTFS files (each under the cap) or per-region TransXChange, and build the bus
   timetable from those. **Inferred, unverified:** the regional download exists. Expected effect: a large rise in the served percentage in
   every rural area, and a change to the headline. This is the biggest lever.
2. **Cut-off guard.** The `bus_trips_to_stop_times` check passes at 0.6726 with a minimum of 0.65. Make the run print the largest present
   `trip_id` and fail, or warn loudly, when the unseen trips are all above one id, since that is the cut-off signature. Record the cut-off in the
   notes sidecar and `docs/limitations.md`.
3. **Window sensitivity output.** Add an optional run (not the headline) that reports served % for a 07:00 to 18:59 window and for
   "at least 12 of 14 hours", so the end-hour effect is on record. South Kesteven moves from 12.4 % to 53.3 % and 63.3 %.
4. **Inactive stops with a timetable.** Keep NaPTAN stops marked inactive when BODS has a departure at them on the date (603 BCT stops
   in England). Check the stop status rule first (see question 3).
5. **NI sensitivity script.** Keep the bracket calculation as a script under `scripts/` so the 26 % to 48 % range can be regenerated when
   the NI data changes.
6. **Limitations page.** Add: feed cut-off; centroid type differs between NI (geometric) and GB (population weighted); NI range 26 % to 48 %.

## Questions for James

1. Is a stop that passes "at least one departure in every hour 06:00 to 19:59" the intended test for bus stops, given that most Grantham
   town routes run about 07:00 to 18:45? Options: keep it (strict, matches the rule), or use 07:00 to 18:59. South Kesteven moves from
   12.4 % to 53.3 % under the second option. This is a method decision, not a fix.
2. Do you want the feed cut-off fixed before the headline is quoted (proposed task 1), or quoted as it is with the limitation recorded?
3. Should NaPTAN stops marked inactive but present in the timetable on the date be kept? Today they are dropped (603 bus stops).
4. Rail stations combine both directions in one test, but a bus stop is one side of the road (one direction). That makes a station easier
   to pass than a bus stop for the same service frequency. **Inferred** from the Kings Sutton, Kemble and Moreton-in-Marsh counts, which look like
   two directions added up. Is that intended?
5. For NI, is a geometric-centroid result with a 26 % to 48 % range acceptable for V1.0, or do you want a population proxy tried (for example
   the 2011 census SA population distributed over residential address points, if that data is available)?

## Decisions (2026-12-19)

- Keep the strict 14-of-14 hourly test for v1.0 (the UN core indicator has no frequency test; see docs/limitations.md).
- Northern Ireland geometric centroids accepted for v1.0; a population proxy is TASK-27.
- Regional BODS feeds are to be used (TASK-26).
- Inactive stops: decision open (current NaPTAN status cannot show 2011 status).
- Nation CSVs stay unrounded unless asked (the user did not object).
- The `m4-start` tag was corrected on origin.
