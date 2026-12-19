# TASK-R2: closer-to-2011 inputs

This is a report only. No code, config or method was changed. Everything marked **verified** was tried on 2026-12-19 (URLs fetched,
files downloaded to a scratch folder outside the repository, counts computed). Anything marked **inferred** is a reading of those
results, and **not found** means it was searched for and not found.

## Summary

| Option | Available? | Recommendation |
|---|---|---|
| (a) NPTDR October 2011 snapshot | **Yes, verified.** Whole of Great Britain, stops and timetables, bus, coach, rail, metro, ferry | Do it. It is the best single answer to the 2011 gap, and it also answers (b), (c) and (e) |
| (b) Archived NaPTAN and timetables 2010-2012 | **Yes**, same files, a second copy on the Internet Archive; the stop list also comes from DfT on request | Use the NPTDR copy; record the Wayback copy as a fallback |
| (c) Creation dates in raw NaPTAN | Yes, but the field is a poor test for "existed in 2011" (see below) | Do not use it. Use the 2011 NaPTAN stop list instead |
| (d) 2011 station list (ORR) | **Yes, verified** (ORR 2011-12 usage, time series workbook) | Do it as a cheap filter now; it is also a check on (a) |
| (e) 2011 rail timetable | **Yes, verified** inside NPTDR (ATCO-CIF, 53,975 journeys). No separate 2011 RDG/ATOC archive found | Use the NPTDR rail file |

The main finding is that DfT published exactly the 2011 data this project needs, and it is still downloadable. The bus feed is
about 163 MB for England, Scotland and Wales (bus excluding Southampton, Hampshire and Portsmouth), the rail file 4 MB, and the 2011
NaPTAN 19 MB. They are not in the ATCO-CIF form the pipeline reads today, so using them is a new ingest, not a config change.

## (a) DfT NPTDR, National Public Transport Data Repository

- **What it is.** One sample week each October, 2004 to 2011, of timetables for all public transport in Great Britain. The 2011 week is
  3 to 9 October 2011 (verified from `NPTDR_background_2011.pdf`, inside the zip). Great Britain only: no Northern Ireland.
- **Catalogue page.** <https://www.data.gov.uk/dataset/d1f9e79f-d9db-44d0-b7b1-41c216fe5df6/nptdr> (verified, HTTP 200). It says the
  data is "static" and "superseded by the Traveline National Dataset". **Licence: Open Government Licence** (as stated on that page).
- **The download link.** Each year is a UK Government Web Archive copy, captured 11 August 2020:
  `https://webarchive.nationalarchives.gov.uk/ukgwa/20200811183150/http://data.dft.gov.uk.s3.amazonaws.com/nptdr/October-2011.zip`.
  **Caution:** that URL returns an HTML page that frames the file, not the zip. The raw zip is the same URL with `if_` after the
  timestamp (`.../ukgwa/20200811183150if_/http://data.dft.gov.uk.s3.amazonaws.com/nptdr/October-2011.zip`). Verified: HTTP 200,
  `application/zip`, 1,272,022,135 bytes, and HTTP range requests work, so single members can be fetched without the whole 1.27 GB. The
  original `data.dft.gov.uk` S3 address now returns 403.
- **Contents (read from the zip's central directory, 1,901 entries, about 1.07 GB uncompressed).**
  - `NPTDR_background_2011.pdf`, the methodology note.
  - `Single Zips/`: `nptdr2011cif.zip` (283 MB), `nptdr2011txc.zip` (193 MB), `NaPTANcsv.zip` (19 MB), `NaPTANxml.zip` (23 MB), `Nptg.zip` (1.9 MB).
  - `National Files/`: national rail (4 MB), bus excluding Southampton, Hampshire and Portsmouth (163 MB), coach (0.5 MB), metro (2.4 MB), ferry (0.07 MB).
  - `Timetable Data/CIF/Admin_Area_NNN/` and `Stops Data/CSV|XML/`: the same data split by local transport authority (ATCO area).
- **Formats.** ATCO-CIF (positional text) and TransXChange; stops as NaPTAN CSV/XML. Verified by unpacking the rail, metro, coach and NaPTAN
  members. The background note says most 2009 to 2011 data arrived as ATCO-CIF and the TransXChange was converted from it.
- **Known weaknesses of the 2011 snapshot (from the background note).**
  - Southampton, parts of Hampshire and Portsmouth bus data are the **2010** data re-issued (the 2011 extraction failed).
  - The Bedfordshire subnet (Bedford, Central Bedfordshire, Luton, Thurrock) is the week of 10 to 16 October, not 3 to 9 October.
  - Services crossing traveline regions can be duplicated (de-duplication was done only inside the SE, EM, EA and London regions). A
    stop's departures per hour could be overstated where the same trip appears twice. The highly serviced test needs at least one
    departure in each hour, so duplicates inflate counts but not the yes/no test; **inferred**.
  - Many bus times at stops between timing points are interpolated by local authorities.
  - The date is October, not the census date (March 2011). This is closer than 2026, but not the same day.
- **Effort.** Medium to large. A new reader for ATCO-CIF (or TransXChange, for which `time_table/transxchange.py` already exists for
  Northern Ireland) is needed, plus a calendar for the sample week instead of the GTFS calendar, a bus stop hours table, and the 2011
  NaPTAN joined to the existing stop filter. The rail file has 53,975 journeys and 2,575 locations, small enough to parse in one pass.
- **Expected effect.** Large and the right direction: it replaces the 2026 timetable (and the truncated BODS feed, TASK-18) with the
  2011 one. The size cannot be given without building it.
- **Recommendation.** Yes. Propose it as the first follow-up. It needs the user's decision because it changes the method's input.

## (b) Archived NaPTAN and timetables 2010 to 2012

- **NPTDR copies on the Internet Archive.** Verified in the CDX index: the October 2011 members were captured on 9 October 2012, for
  example `https://web.archive.org/web/20121009214629if_/http://data.dft.gov.uk/NPTDR/October-2011/Single%20Zips/NaPTANcsv.zip`
  returns HTTP 200, 19,185,085 bytes (the same size as the UKGWA copy). `nptdr2011cif.zip` is also indexed (status 200). Captures of the
  index pages themselves are mostly 404, so use the zip URLs. This is a second route to the same files as (a).
- **DfT historic NaPTAN files.** <https://beta-naptan.dft.gov.uk/article/historic-naptan-files-available> lists NaPTAN for 2004 to 2011
  and 2014 to 2025 (not 2012 or 2013), and NPTG 2004 to 2011. There are **no download links**: they are supplied on request by email
  to the NaPTAN team. Licence: OGL v3.0 (stated on the page). Not requested here.
- **data.gov.uk NaPTAN page** (<https://www.data.gov.uk/dataset/ff93ffc1-6656-47d8-9155-85ea0b8f2251/national-public-transport-access-nodes-naptan>)
  gives only the live API; no archive.
- **Bus timetables 2010 to 2012 outside NPTDR.** Not found. The BODS feed starts in 2020. Traveline National Dataset, the NPTDR successor,
  has no public 2011 archive that was found.
- **Recommendation.** Use the NPTDR copy from the UKGWA, note the Internet Archive URL as a fallback in `data_sources.md`. No separate
  effort beyond (a).

## (c) NaPTAN creation dates and the 2011 stop list

The raw `data/stops/stops_20261210.csv` has `CreationDateTime` and `ModificationDateTime`. `Stops.feather` drops them (the config
keeps only seven columns). Read one file at a time under the memory cap (peak 0.75 GB).

**Stops kept by `filter_stops`** (status active, pending or new, and the 11 bus/rail/tram types): 386,230 of 436,006 rows.

- 128,811 of them (33 %) have **no creation date**. A further 46,130 were created after 2011-12-31 (all active); 340,100 on or before (including the 128,811 with none counted as not late).

| StopType | Kept | Created after 2011 | Not an active stop in the Oct 2011 NaPTAN |
|---|---|---|---|
| BCT (bus, on street) | 371,756 | 43,352 | 41,321 |
| BCS (bus station bay) | 3,736 | 638 | 699 |
| BCE, BCQ, BST (entrance, queue, other) | 295 | 16 | 73 |
| RSE (rail entrance) | 3,731 | 1,229 | 1,850 |
| RLY (rail station) | 2,671 | 80 | 81 |
| RPL (rail platform) | 3 | 3 | 3 |
| PLT, TMU, MET (tram and metro) | 4,038 | 812 | 1,300 |
| **All** | **386,230** | **46,130** | **45,327** |

**The creation date is not a good test.** Of the 46,130 stops "created after 2011", 22,156 have an ATCO code that was an active stop in
the October 2011 NaPTAN (so the date was reset by a re-import or re-issue), and 21,353 stops created before 2012 (or with no date) are
not in the 2011 file as active. **Inferred:** `CreationDateTime` records when the record was made in the current system, not when the stop opened. The 2011 NaPTAN itself is a
direct test.

**The 2011 NaPTAN** (October 2011, file dates 10 to 11 Oct 2011, from the NPTDR zip): 406,873 stops; status ACT 382,216, DEL 24,610,
PEN 47. Big types: BCT 391,974, BCS 3,917, RSE 2,899, RLY 2,628, PLT 1,253, TMU 1,234, MET 820.

**Were the inactive stops inactive in 2011? Mostly no.** Today's NaPTAN has 47,695 inactive stops (47,521 of the kept types), which the
pipeline drops. Of the kept types, **26,988 (57 %) were active in the October 2011 file.** So the 2026 "inactive" filter removes
about 27,000 stops that did exist in 2011. (The 2026 timetable has no trips for them, so this does not change today's result, but it
matters for a 2011 timetable run: a 2011 run needs the 2011 stop list, not the 2026 status.) NaPTAN `inactive` is about the stop today.

**Sensitivity on the served percentage** (measured, England and Wales only; my own reproduction using the highly serviced bus and rail
files, 2011 population-weighted OA centroids and mid-2011 OA population, 500 m and 1000 m buffers; Scotland and Northern Ireland not done).
The highly serviced stop list is the 2026 one, so this only removes stops from it.

| Case | People served | % of 56,170,927 |
|---|---|---|
| Baseline (88,107 bus + 2,183 rail) | 38,919,433 | 69.29 |
| Drop bus stops with CreationDateTime after 2011 (10,462 stops; none dropped if no date) | 36,572,571 | 65.11 (-4.18) |
| Keep only bus stops that were active in the 2011 NaPTAN (drops 4,315) | 38,716,621 | 68.93 (-0.36) |
| Drop the 48 rail stations not open in 2011-12 (see d) | 38,881,943 | 69.22 (-0.07) |
| Both of the last two | 38,675,319 | 68.85 (-0.44) |
| Creation-date drop plus the 48 rail | 36,504,652 | 64.99 (-4.30) |
| Rail only (2,183 stations) | 15,224,108 | 27.10 |

Reading: the creation-date rule over-removes (it drops 8,363 bus stops that were in the 2011 NaPTAN). The better stop-existence test
costs 0.4 points. Neither is a replacement for a 2011 timetable: a stop that existed in 2011 may not have had a 2011 service
that was at least hourly. **Not measured:** that is what (a) does.

Incidental: 19 ferry-type stops (FER 4, FBT 15) are in `bus_highly_serviced_stops.feather`. The method rule says ferries are never
counted. I excluded them above. They need a separate check (proposed as a follow-up).

**Recommendation.** Do not adopt a creation-date filter. Use the 2011 NaPTAN stop list when (a) is built.

## (d) 2011 rail station list (ORR)

- **Source.** ORR, Estimates of station usage, **Table 1415** (time series of entries and exits by station, April 1997 to March 2026),
  from the ORR data portal: <https://dataportal.orr.gov.uk/media/1908/table-1415-time-series-of-passenger-entries-and-exits-and-interchanges-by-station.ods>.
  Verified: HTTP 200, 1,567,543 bytes (ODS), sheet `1415a` lists 2,598 stations by three-letter code (the same as CRS) with the column
  "Apr 2011 to Mar 2012". `[z]` means not applicable (the station was not open) and `[x]` data not available. Licence: not checked in this session (ORR publishes open
  data; state the licence before redistribution). The older 2011-12 file
  (`orr.gov.uk/__data/assets/excel_doc/0003/5988/station_usage_estimates_1112.xls`) now returns 404; the methodology report links were also dead.
- **Result for the 2,183 stations in `train_highly_serviced_stops.feather`:**
  - **2,121** have a 2011-12 usage figure (open in 2011-12).
  - **48** are `[z]`: not open in 2011-12. Examples: Cambridge North, Edinburgh Gateway, Galashiels, Kirkstall Forge, Lea Bridge,
    Headbolt Lane, Brent Cross West, Ashington, Bedlington, Blyth Bebside, Horden, Ilkeston, Kenilworth.
  - **3** are `[x]`: three Heathrow stations. They were open in 2011, so they count as open (**inferred**).
  - **11** are not in ORR's list (BGY, BNR, CMS, EBL, KIH, MOV, APN, OKI, PIR, SEB, STZ). **Not classified.** They look like Tyne and
    Wear Metro, Midland Metro and a few other non-national-rail codes. Their open date was not checked.
- **Effect on served %** (England and Wales): dropping the 48 gives 69.22 % against 69.29 %, a fall of 0.07 points (36,000 people).
  Dropping the 11 as well gives 69.21 %. Station openings are a small effect.
- **Effort.** Small. A filter against a code list. It would be superseded by the NPTDR rail file (e), which lists only 2011 stations.
- **Recommendation.** Yes as a cheap interim filter and as a check on (a), but not worth a separate release.

## (e) 2011 rail timetable archive

- **In NPTDR.** `National Files/nationa_rail_ATCORAIL.zip` (sic), 4 MB, the member
  `NationalRail_National__ATCORAIL.CIF` (23 MB unpacked), header `ATCO-CIF0510 For initial analysis ATCORAIL20111024100405`.
  Verified: 2,575 location records (`QB`), 53,975 journeys (`QS`, `QO`, `QT`), 512,323 intermediate calls (`QI`), stops coded 9100xxxx
  (NaPTAN rail codes). The `QS` records carry a validity period (the first ones 2011-05-22 to 2011-12-04). The same file set has
  national metro (44,482 journeys) and coach files.
- **Other 2011 rail archives.** **Not found.** The current RDG/ATOC feed has no history; `data.atoc.org` is closed (see `data_sources.md`).
  A search found only forum reports that a historical CIF archive can be had from Network Rail by Freedom of Information request.
  Network Rail's working timetable archive is PDF, not data. Not pursued.
- **Caveats.** The file is named "for initial analysis"; it is a derived extract, not the full RDG file. Whether it covers every
  weekday service, and how it treats Saturday/Sunday and bank-holiday validity, has not been checked.
- **Effort.** Medium: a CIF reader (the NPTDR format, not the RDG CIF the project already parses).
- **Recommendation.** Yes, as part of (a).

## Proposed follow-up tasks (for the user to choose; none is started)

1. **NPTDR 2011 stops and timetables ingest.** Fetch the 2011 NaPTAN CSV and the National bus, coach, rail and metro ATCO-CIF
   (about 175 MB of zips, by range request from the `if_` URL), write a reader, and a 2011 run behind a config switch so the 2026 run
   stays reproducible. First check the Admin-Area files against the national files (the national bus file omits Southampton,
   Hampshire and Portsmouth, which are in a separate 2010 folder). Method decision needed: use the week 3 to 9 October, a Wednesday, and say so.
2. **Use the 2011 NaPTAN stop list** (a subset of 1) as the stop and status source in the 2011 run, and stop using the 2026 `Status`.
3. **2011 station filter from ORR** as a QA check against the NPTDR rail file (small).
4. **Ferry stops in the highly serviced bus file** (19 FER/FBT stops): find where the filter lets them through.
5. **Fallback data request** to DfT for historic NaPTAN/NPTG if NPTDR proves unusable (email address on the DfT page).
6. **Scotland and Northern Ireland.** NPTDR covers Scotland (traveline S, ATCO 601 to 690) but not Northern Ireland, for which no 2011
   timetable was found. NI would stay 2026 data and be flagged as such.

## Checks run

Everything above was done on 2026-12-19 from scratch copies in a temporary folder. Nothing was written under `data/`. The real-data
step read `stops_20261210.csv`, the two highly serviced feathers, `ew_df.geojson` and the 2011 centroids, one file at a time, under
`systemd-run --user --scope -p MemoryMax=10G -p MemorySwapMax=0`; peak memory 0.75 GB.
