# M4 gate: raw reviewer output (Qwen3.8 Max via OpenCode, 2026-12-18)

Three runs, each on its own pack. Unedited except scratch paths. Triage: [M4.md](M4.md). Run 2 ended at its F15 with no verdict section.

## Run 1: src/time_table/transxchange.py (NI highly serviced logic)




$ python3 - <<'PY'
import ast, datetime as dt, re, textwrap
src = open('<scratch>/adv-m4c/transxchange.py').read()
tree = ast.parse(src)
want = {'parse_iso_duration','_offsets','_hms','_seconds','_runs_on','_parse_profile','_in_org','_ranges','_counts','_wait','_parse_section'}
ns = {'re':re,'dt':dt,'_DURATION':re.compile(
    r"^P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$"),
    '_COUNTING':("pickUp","pickUpAndSetDown"),
    '_WEEKDAYS':["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
    '_DAY_GROUPS':{"MondayToFriday":range(0,5),"MondayToSaturday":range(0,6),"MondayToSunday":range(0,7),
                   "Weekend":(5,6),"NotSaturday":(0,1,2,3,4,6),"NotSunday":range(0,6)},
    '_ALL_DAYS':frozenset(range(7)),
    'Optional':object,'List':list,'Tuple':tuple,'Set':set,'Dict':dict,'Iterator':object}
for n in tree.body:
    if isinstance(n, ast.FunctionDef) and n.name in want:
        exec(compile(ast.Module([n],[]), '<x>', 'exec'), ns)
print("2026-12-16 weekday:", dt.date(2026,12,16).strftime('%A'), dt.date(2026,12,16).weekday())

# --- offsets: same physical stop, dwell given BOTH as To/WaitTime of link i and From/WaitTime of link i+1
off = ns['_offsets']; hms = ns['_hms']
def link(f,t,run,fw=0,tw=0): return (f,True,fw,run,t,True,tw)
# 30-stop journey, 2 min between stops, 1 min dwell recorded on BOTH sides of every link
links=[link(f"S{i}",f"S{i+1}",120,60,60) for i in range(30)]
o=off(links)
print("both-sides dwell  -> first/mid/last:", hms(o[0][1]), hms(o[15][1]), hms(o[-1][1]), "n stops", len(o))
links2=[link(f"S{i}",f"S{i+1}",120,0,60) for i in range(30)]   # To/WaitTime only
o2=off(links2); print("To-only dwell     -> first/mid/last:", hms(o2[0][1]), hms(o2[15][1]), hms(o2[-1][1])
links3=[link(f"S{i}",f"S{i+1}",120,60,0) for i in range(30)]   # From/WaitTime only
o3=off(links3); print("From-only dwell   -> first/mid/last:", hms(o3[0][1]), hms(o3[15][1]), hms(o3[-1][1])
print()
print("_hms(90000) =", hms(90000), " -> int(t[:2]) =", int(hms(90000)[:2]))
print("_seconds('24:10:00') =", ns['_seconds']('24:10:00'))
for d in ["PT1H5M30S","PT2M","P0D","PT0S","-PT1M","P","PT","PT1H5M","P1DT2H","PT.5S","PT60"]:
    try: print("  dur",repr(d),"->",ns['parse_iso_duration'](d))
    except Exception as e: print("  dur",repr(d),"-> RAISES",type(e).__name__,e)
PY
File "<stdin>", line 26
    o2=off(links2); print("To-only dwell     -> first/mid/last:", hms(o2[0][1]), hms(o2[15][1]), hms(o2[-1][1])
                                                                                                 ^^^^^^^^^^^^^^
SyntaxError: invalid syntax. Perhaps you forgot a comma?

$ python3 - <<'PY'
import ast, datetime as dt, re
src = open('<scratch>/adv-m4c/transxchange.py').read()
tree = ast.parse(src)
want = {'parse_iso_duration','_offsets','_hms','_seconds','_runs_on','_parse_profile','_in_org'}
ns = {'re':re,'dt':dt,'_DURATION':re.compile(
    r"^P(?:(\d+(?:\.\d+)?)D)?(?:T(?:(\d+(?:\.\d+)?)H)?(?:(\d+(?:\.\d+)?)M)?(?:(\d+(?:\.\d+)?)S)?)?$"),
    '_COUNTING':("pickUp","pickUpAndSetDown"),
    '_WEEKDAYS':["Monday","Tuesday","Wednesday","Thursday","Friday","Saturday","Sunday"],
    '_DAY_GROUPS':{"MondayToFriday":range(0,5),"MondayToSaturday":range(0,6),"MondayToSunday":range(0,7),
                   "Weekend":(5,6),"NotSaturday":(0,1,2,3,4,6),"NotSunday":range(0,6)},
    '_ALL_DAYS':frozenset(range(7)),
    'Optional':object,'List':list,'Tuple':tuple,'Set':set,'Dict':dict,'Iterator':object}
for n in tree.body:
    if isinstance(n, ast.FunctionDef) and n.name in want:
        exec(compile(ast.Module([n],[]), '<x>', 'exec'), ns)
d16 = dt.date(2026,12,16)
print("2026-12-16 =", d16.strftime('%A'), "weekday idx", d16.weekday())

off = ns['_offsets']; hms = ns['_hms']
def link(f,t,run,fw=0,tw=0): return (f,True,fw,run,t,True,tw)
for label, fw, tw in (("both-sides",60,60), ("To-only",0,60), ("From-only",60,0), ("no dwell",0,0)):
    links=[link("S%d"%i,"S%d"%(i+1),120,fw,tw) for i in range(30)]
    o=off(links)
    print("%-11s -> stop0 %s | stop15 %s | stop30 %s | n=%d" % (label, hms(o[0][1]), hms(o[15][1]), hms(o[-1][1]), len(o)))
print()
print("_hms(90000) =", hms(90000), "-> hour extracted =", int(hms(90000)[:2]))
print("_seconds('24:10:00') =", ns['_seconds']('24:10:00'))
for d in ["PT1H5M30S","PT2M","P0D","PT0S","-PT1M","P","PT","PT1H5M","P1DT2H","PT60","pt2m"]:
    try: print("  dur %-10r -> %s" % (d, ns['parse_iso_duration'](d)))
    except Exception as e: print("  dur %-10r -> RAISES %s: %s" % (d, type(e).__name__, e))
print()
runs = ns['_runs_on']
prof_all = (frozenset(range(7)), [], [], [], [])
print("undefined ServicedOrganisationRef ->", end=" ")
try:
    runs((frozenset(range(7)),[],[],[],[("Holidays","SCHOOL_X")]), d16, {})
except Exception as e: print("RAISES %s: %s" % (type(e).__name__, e))
PY
2026-12-16 = Wednesday weekday idx 2
both-sides  -> stop0 00:00:00 | stop15 01:00:00 | stop30 01:59:00 | n=31
To-only     -> stop0 00:00:00 | stop15 00:45:00 | stop30 01:30:00 | n=31
From-only   -> stop0 00:00:00 | stop15 00:45:00 | stop30 01:29:00 | n=31
no dwell    -> stop0 00:00:00 | stop15 00:30:00 | stop30 01:00:00 | n=31

_hms(90000) = 25:00:00 -> hour extracted = 25
_seconds('24:10:00') = 87000
  dur 'PT1H5M30S' -> 3930
  dur 'PT2M'     -> 120
  dur 'P0D'      -> 0
  dur 'PT0S'     -> 0
  dur '-PT1M'    -> RAISES ValueError: not an ISO 8601 duration: '-PT1M'
  dur 'P'        -> RAISES ValueError: not an ISO 8601 duration: 'P'
  dur 'PT'       -> RAISES ValueError: not an ISO 8601 duration: 'PT'
  dur 'PT1H5M'   -> 3900
  dur 'P1DT2H'   -> 93600
  dur 'PT60'     -> RAISES ValueError: not an ISO 8601 duration: 'PT60'
  dur 'pt2m'     -> RAISES ValueError: not an ISO 8601 duration: 'pt2m'

undefined ServicedOrganisationRef -> RAISES ValueError: ServicedOrganisationRef 'SCHOOL_X' is not defined in ServicedOrganisations

$ python3 - <<'PY'
try:
    import pandas as pd
    s = pd.Series([650010001, 650010002, None])
    print("dtype", s.dtype, "-> astype(str):", list(s.astype(str).str.strip()))
except ImportError as e: print("pandas NOT INSTALLED:", e)
try:
    from pyproj import Transformer
    tr = Transformer.from_crs(4326, 27700, always_xy=True)
    print("Belfast City Hall lon/lat ->", [round(v) for v in tr.transform(-5.930, 54.596)])
    print("Irish-Grid E/N fed as lon/lat ->", [round(v,1) for v in tr.transform(334000.0, 374000.0)])
    print("lat/lon swapped ->", [round(v,1) for v in tr.transform(54.596, -5.930)])
    print("pipeline:", tr.description if hasattr(tr,'description') else '')
except ImportError as e: print("pyproj NOT INSTALLED:", e)
PY
dtype float64 -> astype(str): ['650010001.0', '650010002.0', 'nan']
pyproj NOT INSTALLED: No module named 'pyproj'

## 2. ATTACK ON THE PLAN AND RESULTS

Only `transxchange.py` is in the pack, so only BRIEF decision 2 is answerable; decision 4 is answerable for the one CRS line that exists here. Verified facts I established by executing the pack's own functions in isolation: `2026-12-16` is a **Wednesday**; `_offsets` drifts (numbers below); `_in_org` raises on an undefined `ServicedOrganisationRef`; `pandas.Series([650010001, None]).astype(str)` → `'650010001.0'`. pyproj is not installed here, so no transform was numerically checked.

**Steelman / attack on the four design decisions in this file**
- *Pool (stop, hour) across all files before the hourly test (343, 351-352).* FOR: a stop made hourly by two operators combined genuinely is hourly. AGAINST: pooling hides per-file failure — a file that yields zero journeys is indistinguishable from a quiet operator (353).
- *TXC `StopPoint` Location first, bus CSV fallback (243-252, 367-368).* FOR: self-contained, no NaPTAN dependency. AGAINST: the fallback source passed for **rail** is the *bus* CSV (409), so a rail ref with no TXC Location has no fallback at all and is dropped with a WARNING (384-386).
- *Separate `ni_rail_timetable_date` override (400-406).* FOR: the NIR OperatingPeriod ends before the shared date, so the bus date would raise. AGAINST: nothing asserts the rail date is the same weekday, or that the rail timetable is still 2026-current; NI can be published as a weekday-bus/weekend-rail or mixed-vintage composite.
- *Rail = zip name starting `nir-` (421-434).* FOR: zero metadata needed. AGAINST: see F1.

**F1 — BLOCKER, HIGH confidence, VERIFIED.** `_find_xml` extracts every zip member into one shared `xml_dir` keyed by `os.path.basename(member)` and skips extraction when the destination exists, but appends `dest` to the bus/rail list unconditionally (428-434). Failure: the bus zip and the rail zip each contain a member with the same basename (e.g. `translink.xml`), or `xml/` holds last month's extraction. Outcome: the rail list points at the **bus** XML. Either the bus file's OperatingPeriod does not cover `ni_rail_timetable_date` → `OperatingPeriodError`, or it does → bus-only stop refs are written to `ni_train_highly_serviced_stops.feather` (463-466) and receive the **1000 m high-capacity buffer** downstream. NI served is then wrong in both directions and the UK table inherits it, with no error anywhere. Second outcome of the same lines: a stale XML is silently reused, so a re-run after a fresh Translink download publishes the *old* timetable while the docs claim current data. Smallest fix: extract into `xml/<zip-stem>/<basename>` and always overwrite.

**F2 — BLOCKER (as a missing gate), HIGH confidence, VERIFIED.** Every route to a silently empty or near-empty NI result is logged, never asserted or persisted: zero running journeys per file (353, `n_journeys` only counts *emitted* journeys, 295), rail call gets no `reports` at all (409 vs 387-390), unlocatable highly-serviced refs only WARNING (384-386), empty `rows` still transforms and writes a 0-row feather (391-394, 463-466). Failure: half the bus zips have OperatingPeriods that miss `timetable_date` → each logs `0 running journeys` at INFO → NI served collapses → the run exits 0 and writes feathers. This is the single most plausible mechanical explanation of "NI 35 % vs E&W 70 %" and nothing in the pack would stop publication. The author's "verified" list (populations reconcile, 0.2 % of census) validates the *denominator* only; it is fully consistent with a completely wrong NI numerator. Smallest fix: fail (or write an explicit red flag into `join_coverage.csv`) when any file yields 0 running journeys, when the rail frame is empty, or when `missing` is non-empty.

**F3 — MAJOR, MEDIUM confidence, VERIFIED arithmetic / INFERRED data prevalence.** `_offsets` adds the dwell at every intermediate stop **twice** whenever a link carries both `From/WaitTime` and `To/WaitTime`: `cur += f_wait` (190-191) then the previous iteration's `cur += run + t_wait` (194). Running the pack's own function on a 30-link journey, 2 min running time, 1 min dwell: both-sides → last stop `01:59:00`; To-only → `01:30:00`; From-only → `01:29:00`. A 30-minute lateness drift on a 60-minute journey. Failure: on long NI routes (Belfast–Londonderry, cross-border) every stop after the first few is shifted into a later clock hour; stops whose true last departure is 19:55 compute as 20:2x, fall outside `early <= h < late` (351), and the stop loses hour 19 → not highly serviced → population marked unserved. Systematic **undercount**, worst on exactly the long routes that carry the most coverage. Smallest fix: pick one convention (add `f_wait` only, or `t_wait` only) and log how many links in the real files populate both.

**F4 — MAJOR, MEDIUM confidence, VERIFIED code / NOT IN PACK helper.** NI pre-filters hours (351) and then feeds `highly_serviced_ids` **fabricated** times `f"{h:02d}:00:00"` (355-358), while E&W presumably passes real times. The exclusive upper bound is therefore hard-coded on the NI side only. Failure: if the shared helper treats the window as inclusive of `late` (hours 06…20), or derives required hours from the data, NI stops can never satisfy hour 20 because line 351 deleted it — NI is computed by a *different rule* from E&W and the UK table (decision 3) mixes two definitions. Need: `time_table/time_table_utils.py:highly_serviced_ids` and `config.yaml` (`early_timetable_hour`, `late_timetable_hour`, `ni_rail_timetable_date`) — NOT IN PACK. Smallest fix: pass unfiltered departures and let the helper own the window; assert `late == 20`.

**F5 — MAJOR, MEDIUM-HIGH confidence, VERIFIED.** Line 284 requires `pat in patterns`; a `VehicleJourney` that defines inline `VehicleJourneyTimingLink` instead of a `JourneyPatternRef` is skipped, and because `n_journeys` increments only at 295 the INFO summary (353) cannot show the loss. Failure: any Translink service published in the inline form contributes zero departures → stops on it are unserved. Same line also silently skips journeys whose `ServiceRef` is absent from `services` or whose `DepartureTime` is blank. Smallest fix: count and warn on skipped-running-service journeys separately from emitted ones.

**F6 — MAJOR, MEDIUM confidence, VERIFIED.** StopPoint location extraction reads only direct-child `Longitude`/`Latitude` of the first `Location` (246-252, with `_child`'s direct-child scan at 73-82). TransXChange 2.4 also permits `<Translation>` and `<Easting>/<Northing>` forms. Failure: `loc` is found but both `_text` calls return None → the ref is never entered in `locations` (251-252) → rail refs (absent from the bus CSV) drop out at 374-376 → `ni_train_highly_serviced_stops` is empty or near-empty → NI loses every 1000 m rail buffer around Belfast/Larne/Derry. The diagnostic exists (382-383, `%d from the TXC StopPoints`) and is asserted by nothing. Smallest fix: handle `Translation`/`Easting`-`Northing`, and fail if the rail call locates 0 stops.

**F7 — MAJOR, MEDIUM confidence, VERIFIED pandas behaviour.** Line 360 `bus_stops_df[_BUS_STOP_COL].astype(str).str.strip()`. If `PTI_REF_GIS` is inferred numeric (one blank cell anywhere in the column does it), every key becomes `'650010001.0'` and `csv_locations` (362-365) matches nothing, while `pd.notna` guards still pass. Failure: the entire CSV fallback is dead; every ref not in the TXC StopPoints is dropped at 374-376 with only a WARNING. Read at 452 with `encoding="cp1252"`, i.e. a legacy export where a stray blank is likely. Smallest fix: `pd.read_csv(..., dtype={"PTI_REF_GIS": str})` and assert the join hit-rate.

**F8 — MAJOR, HIGH confidence, VERIFIED.** The coverage record's numerator/denominator are wrong for the published number: `bus_refs` is *every* non-`9000` ref with any departure (388) and the numerator is those with a location (389-390). The refs that actually change the indicator are `ids` (372) and the ones that hurt are `missing` (375). Failure: 99 % coverage reported green while 40 highly-serviced stops are dropped; and rail has no coverage row at all (409). Smallest fix: record `len(ids)` vs `len(rows)` vs `missing`, for bus and rail separately.

**F9 — MAJOR, LOW-MEDIUM confidence, VERIFIED code.** `services[code] = (covers, profile)` keyed on `ServiceCode` (261, 270-271): a file with two `Service` elements sharing a code (legal in TXC — different operators, periods or revisions) keeps only the last. Failure: journeys of the overwritten service are tested against the wrong OperatingPeriod/profile → dropped (undercount) or admitted on a day they do not run (overcount). `patterns`/`pattern_offsets` are likewise globally keyed by JourneyPattern `id` (274, 288) across services in the same file. Smallest fix: key on `(ServiceCode, id(elem))` or detect duplicates and warn.

**F10 — MAJOR (run-killing), MEDIUM confidence, VERIFIED.** `_in_org` raises `ValueError` for an undefined ref (145-146) and `orgs` is per-file (220, 253-257). Failure: one school-holiday profile referencing an organisation defined in another Translink file (or after the journeys in document order) aborts the whole NI run — or, if that file is the rail one, is misread as "no rail data". Smallest fix: treat an undefined ref as non-matching with a WARNING, and pool `orgs` across files.

**F11 — MAJOR, MEDIUM confidence, VERIFIED.** `sections.get(sid, [])` (291) swallows an unresolved `JourneyPatternSectionRefs`, and `sections[elem.get("id")]` (259) keys on a possibly-None id. Failure: a pattern whose first section is missing gets offsets computed **from 0 for the remaining section** (288-292), so its stops are timed far too early — a stop genuinely served at 21:10 is recorded at 07:10 and wrongly counted as highly serviced. Silent overcount, no warning. Smallest fix: raise or warn when a referenced section id is absent or a pattern resolves to zero links.

**F12 — MINOR, HIGH confidence, VERIFIED.** `_parse_profile` (119-140) ignores `BankHolidayOperation` entirely, and defaults `days` to all seven when there is no `RegularDayType` (121). No impact on 2026-12-16 (Wednesday, verified, not a UK bank holiday), but the moment the configured weekday moves the numbers move silently. Smallest fix: handle `BankHolidayOperation`, and warn on a profile with no `RegularDayType`.

**F13 — MINOR, HIGH confidence, VERIFIED.** No validation of the transformed coordinates (391-394): nothing asserts the Easting/Northing lie inside Northern Ireland. Any lat/lon swap, any Irish-Grid/TM65 pair reaching a `4326→27700` transformer, or a pyproj install without the OSTN15 grid, produces stops hundreds of km from their output areas and therefore zero buffer hits — indistinguishable in the output from "NI has poor service". Smallest fix: assert `1e5 < Easting < 4.5e5` and `2.5e5 < Northing < 5.6e5`, fail otherwise.

**F14 — MINOR, VERIFIED.** The final stop is recorded at `cur` *after* `cur += run + t_wait` (194-196), i.e. arrival plus its own dwell, whereas intermediate stops are recorded at their departure. Same 30-link run: From-only last stop `01:29:00` vs To-only `01:30:00`. Bounded by one dwell; only matters at an hour boundary.

**F15 — MINOR, VERIFIED.** `sorted(ids)` (372) raises `TypeError` if any `StopPointRef` is empty, since `_text` returns None and `_offsets` does not guard it (180-182). Loud, so cheap: skip None refs in `_parse_section`.

**Attacks on the stated verification.** "642 unit tests, 11 real-data tests pass" cannot catch F1-F11 unless a test asserts: per-file `stats["journeys"] > 0`; the `n_txc`/`n_csv` split (382); `missing == []`; rail frame non-empty; NI hours-window equality with the E&W helper; output coordinates inside NI bounds; no ATCOCode appearing in both bus and rail frames (408-410). None of those are persisted anywhere — they are log strings. Tests written against the same `_offsets`/`_hms` conventions would be tautological for F3 and F4. "Nation populations sum to the UK total exactly" says nothing about the served numerator. "NI served is 35 %" is presented as a question; on this code it should be treated as a defect signal until F1-F8 are excluded.

**Answers to the five decisions**
1. **NOT IN PACK.** No Scotland/NI OA-SA→council/LA join, scaling, aggregation or breakdown code was supplied. Needed: the Scotland and NI population/lookup modules plus the breakdown builders, and a per-nation OA count reconciliation (OA count in, OA count joined, OA count dropped, population dropped).
2. **Ruling: not fit to publish as-is.** The hourly test itself (343, 351-352, 358) is the right shape, but the operating-day/calendar handling has four silent-loss paths (F5, F9, F10, F11), the stop-location join has three (F6, F7, and the missing rail fallback at 409), and the departure-time arithmetic can drift by tens of minutes (F3). Yes — this can systematically undercount, and F2/F3/F6/F7 are each individually sufficient to produce a 35 %-style figure without any error being raised.
3. **NOT IN PACK.** `uk_table.py` was not supplied. Note that any UK/nation aggregation is downstream of F1-F8, so a correct `uk_table.py` would still publish a wrong NI row.
4. **Partially in pack.** The only CRS operation here is `Transformer.from_crs(4326, 27700, always_xy=True)` with `(lon, lat)` argument order (392-393), which is the correct call and correct order; buffer units are metres in EPSG:27700, consistent with the method. **TM65 / Irish Grid → 27700 is NOT IN PACK** — no such transform appears in this file, so if NI source coordinates are on the Irish Grid they reach a 4326 transformer, and F13 is the only thing that would reveal it (it does not exist).
5. Skipped by the brief; **NOT IN PACK**.

**Count:** 15 findings, so the "fewer than 8" clause does not apply. I stopped at 15 because the remaining candidates (per-file `locations` overwrite at 345-348, `drop_duplicates("_ref")` arbitrary coordinate choice at 361, feathers written to `--ni-dir` while reports go to `config["data_output"]` at 460-464, `_RAIL_PREFIX` used only for reporting at 388) are either cosmetic or unverifiable without the pipeline that consumes them.

## 7. VERDICT

**STOP AND RE-PLAN.** The NI pipeline has at least eight independent paths that silently drop stops, journeys or whole files while still exiting 0 and writing feathers (F1, F2, F5, F6, F7, F9, F10, F11), so a 35 % NI result cannot be distinguished from a broken run — instrument and gate the yield per file, per stop-source and per mode before any M4 number is produced, let alone aggregated into the UK table.

## Run 2: SDG_scotland.py, SDG_northern_ireland.py, uk_table.py




## 2. ATTACK ON THE AUTHOR'S PLAN AND RESULTS

What I verified arithmetically from `real_data_totals.md`: nation populations sum exactly to 63,285,124; served sums exactly to 43,383,398; 69.72 / 67.64 / 35.05 / 68.55 % are the correct quotients; all four census deltas (+0.169/+0.085/+0.190/+0.163 %) are correct. That is the *only* thing in the pack I could confirm end-to-end. Everything below is about why that confirmation is nearly worthless.

**F1 — NI does not apply the stated method rule (population-weighted centroid). BLOCKER. HIGH. VERIFIED.**
Evidence: `SDG_northern_ireland.py:9-11` "The centroid of a small area is the geographically weighted X_COORD / Y_COORD … NISRA publishes no 2011 population weighted centroids"; implemented at `:76-78`. BRIEF.md:9 requires "their output area's **population-weighted** centroid".
Failure scenario: NI has ~890 SAs for 1.81 m people (~2,000/SA) vs ~150/OA in E&W. An SA covering a village plus 20 km² of farmland has its *geographic* centroid in the farmland, 2 km from the village's stops; all 2,000 residents are recorded unserved though they live 300 m from a bus stop. Across rural NI (≈40 % of the population, vs ≈20 % in E&W) this depresses served % by an unknown, probably large, margin. This is the most plausible in-pack contributor to 35 % vs 70 %, and it is *not* the TransXChange logic the author asked me to skip. Consequence: UK 68.55 % is a weighted blend of two different served-definitions, so it is not one indicator.
Smallest fix: do not "fix" the centroid — bracket it. Recompute NI with (a) polygon centroid, (b) "any part of the SA intersects a buffer" as an upper bound, (c) population-weighted proxy from NISRA census SA population × dwelling/ADDRESS-point data if available. Publish the interval and label NI non-comparable. Until then, withhold the UK row.

**F2 — "nation populations sum exactly / within 0.2 % of census" is a tautology, not a verification. BLOCKER. HIGH. VERIFIED.**
Evidence: Scotland `scale_to_mid2011` sets `factor = mid[code] / census_total` per council (`SDG_scotland.py:161-177`), so council totals equal mid-2011 *by construction*; NI sets `df["pop_count"] = estimate` directly (`SDG_northern_ireland.py:138`). The nation total is therefore Σ mid-2011 / Σ SAPE whatever the joins do.
Failure scenario: OA `S1200012345` is attached to the wrong council by `read_oa_la`, or 3,000 OAs are missing from the census pop file. Council census sums shift, factors absorb the difference exactly, every council total still equals mid-2011, Scotland still totals 5,299,900, the census check still passes — but the served/unserved split inside those councils is wrong and per-LA percentages are wrong. **No check in the pack can detect this.** And the one check that could (`scripts/qa_checks.py --census`, per-LA) was not run: `real_data_totals.md:13` "not rerun: it needs a census reference CSV that is not in the repo". BRIEF.md:18 admits "Nobody has hand-checked individual output areas yet."
Smallest fix: (i) restore/commit the per-LA census reference and run it for all 32 councils + 11 LGDs; (ii) hand-recompute 3 OAs per nation from source CSVs; (iii) add an assertion that `len(sc_df) == expected OA count` (Scotland 2011: 340,006) and `len(ni_df) == 890`.

**F3 — Scotland has no `validate=` on any merge, and dedups the OA→council lookup first-wins. MAJOR. HIGH (code), MEDIUM (that data triggers it). VERIFIED/INFERRED.**
Evidence: `SDG_scotland.py:104` `oa_la.drop_duplicates(subset="oa11cd")` — while the docstrings at `:83` and `:137-138` state the file "may repeat an OA". Merges at `:99, :107, :117, :119, :120` have no `validate`. Contrast NI, which uses `validate="one_to_one"` at `:119, :123, :128`.
Failure scenario A: an OA appears twice with *different* `council_code`; the first in file order wins arbitrarily, its people land in the wrong council, and per F2 nothing detects it.
Failure scenario B: `age.set_index(age.columns[1])` (`:114`) has a duplicated OA row (repeated header block, a "All Scotland" row, a restated table). `binned.reset_index()` then merges 1→2, that OA is **double counted**, the council census sum inflates, the factor shrinks, the council total is still exactly mid-2011 — and the served/unserved weighting is corrupted silently. Same for `centroids.drop_duplicates(subset="code")` (`:98`) and `disability.drop_duplicates(subset="OA11CD")` (`:119`, `SDG_northern_ireland.py:151`).
Smallest fix: replace `drop_duplicates` with `assert oa_la.groupby("oa11cd")["council_code"].nunique().max() == 1` (raise naming offenders), add `validate="m:1"` to every merge, and assert `df["OA11CD"].is_unique` before scaling.

**F4 — Scotland's two most critical inputs are read "if exists" with no non-empty or coverage assertion. MAJOR. HIGH (absence of guard). VERIFIED.**
Evidence: `SDG_scotland.py:202-204`: `stops_df = di.read_file_if_exists(args.stops, …)`, `pwc = di.read_file_if_exists(args.pwc, gpd.read_file)`. The behaviour of `read_file_if_exists` is NOT IN PACK (`data_ingest.py`). Missing centroids produce only `logger.warning("%d OAs have no centroid and count as unserved", …)` (`:100-102`). NI, by contrast, *raises* on a missing feather (`SDG_northern_ireland.py:360-364`) and on a missing centroid (`:73-75`).
Failure scenario: the PWC shapefile is a partial download or the wrong nation/year. 150,000 Glasgow/Edinburgh OAs get NaN geometry, are counted unserved, their population is still scaled up, and Scotland's served % silently drops several points. The only trace is one log line in a 65-second run. Worse: if `read_file_if_exists` returns empty for a missing stops feather, Scotland reports 0 % served without an exception.
Smallest fix: raise if `stops_df` or `pwc` is empty; raise if the centroid coverage of `pop`'s OAs is < 99.9 %; assert `pwc.crs.to_epsg() == 27700` after `to_crs`.

**F5 — NI stop coordinates are trusted, never bounded-checked; Irish Grid vs ITM vs BNG is assumed, not verified. MAJOR. MEDIUM. INFERRED (files NOT IN PACK).**
Evidence: `SDG_northern_ireland.py:51` `_IRISH_GRID = "EPSG:29900"`; rail read at `:203-208` assumes the Translink file's `Easting`/`Northing` are TM65 Irish Grid and keeps only `Type == "R"`. Bus coords converted from WGS84 at `:199-200`. Neither `load_stops` nor `_stop_points` (`:215-238`) asserts the transformed points lie inside NI.
Failure scenario: Translink publishes ITM (EPSG:2157, false easting 600,000). Belfast would read ≈E733000 instead of ≈E333000; the 29900→27700 transform throws every rail station ~400 km east into GB/the sea. All 1000 m high-capacity buffers vanish, NI served % falls, and **nothing errors** — the printout at `:210-211` still says "N rail (high capacity)". A near-catastrophic centroid-CRS error is partly ruled out by NI being 35 % rather than ~0 %, but a stops-only error is not.
Smallest fix: after both transforms, assert eastings/northings lie in the NI BNG footprint and that ≥95 % of rail points fall inside the SA2011 union; log how many fall outside.

**F6 — NI bus rows with unparseable coordinates are dropped silently and uncounted. MAJOR. HIGH (that no count is logged). VERIFIED.**
Evidence: `SDG_northern_ireland.py:197-201`: `bus.apply(pd.to_numeric, errors="coerce").dropna()`; the print at `:210` reports only survivors. The file is cp1252 (`:182`).
Failure scenario: a re-export writes lat/lon with comma decimals or a trailing `N/S` suffix; 30 % of NI's ~7,000 bus stops coerce to NaN and vanish. NI served % drops systematically — exactly the symptom in decision 2 — and the only output is a smaller "Stops read" number nobody has a baseline for.
Smallest fix: log and warn on `len(bus) - len(bus.dropna())`; abort above a threshold.

**F7 — Ordering / hidden dependency: NI's number is gated on the component the pack excludes, and the diagnostic that would settle it is not recorded. MAJOR. HIGH. VERIFIED.**
Evidence: BRIEF.md:15 skips decision 2 (`transxchange.py`), yet with `use_highly_serviced: true` NI's low- *and* high-capacity stops come **only** from that module's feathers (`SDG_northern_ireland.py:222-228`); the carefully converted Translink stop CSV is then dead code for the headline. `_stop_points` prints `n_low`/`n_high` (`:233-235`), but `real_data_totals.md` records **no NI stop counts** — only the GB-wide 88,107.
Failure scenario: transxchange.py's calendar handling fails most NI rail stations on the 19:00-19:59 hour (NI evening frequencies are thin). NI loses nearly all 1000 m buffers. The reviewer is asked to rule on "NI aggregation" while the dominant term is invisible.
Smallest fix, and it does not require reviewing transxchange.py: record `n_low`/`n_high` for NI and Scotland in `real_data_totals.md`, and cross-join `bus_hss.ATCOCode` to `bus_stops_ni.csv` to compare feather coordinates against the independently converted Lat/Lon — report the distance distribution (median/p99). Any p99 > 50 m indicts transxchange.py's stop-location join. Also state whether non-Translink NI operators are in the feed at all (NOT IN PACK); if not, that is a documented scope limitation, not a code bug.

**F8 — NI can publish a negative "Non-disabled" population; the disability sum-check is deliberately disabled. MAJOR. HIGH. VERIFIED.**
Evidence: `SDG_northern_ireland.py:157` `df["disab_not_ltd"] = df["pop_count"] - df["disab_ltd_lot"] - df["disab_ltd_little"]`, with the only guard at `:132-135` covering `census_total == 0 & estimate > 0`. `uk_table.py:33-35`: "Disability Status is not checked: its census base differs, FIX-02".
Failure scenario: per-SA scaling factor is estimate/census-total, but the disability table's own SA base may differ; where QS303NI's limited-counts scaled exceed SAPE, `disab_not_ltd` < 0 and `_summarise` emits a negative count and a Disabled % > 100 for that LGD. Because FIX-02 suppresses the check, it ships. Meanwhile Scotland leaves disability unscaled-relative-to-its-own-base (`SDG_scotland.py:8-9`), so NI's disability rows sum to the total and Scotland's may not — two different conventions inside one UK table.
Smallest fix: assert `(df["disab_not_ltd"] >= 0).all()` in NI; re-enable the Disability check in `uk_table.py:35` with a per-nation tolerance, or omit Disability from the UK table with an explicit note.

**F9 — `uk_table.py` never harmonises Year or Series; both fail silently. MAJOR. MEDIUM. VERIFIED (absence), INFERRED (trigger).**
Evidence: `_clean` (`:45-71`) validates columns, Unit Measure and breakdown labels — **not** `Year` values and **not** `Series` values. `_count_totals` groups by `BREAKDOWN + ["Series"]` (`:100`) where `BREAKDOWN` includes Year, then fabricates missing Series columns as all-NaN (`:102-104`). NI writes `final["Year"] = str(config["calculation_year"])` (`:341`) while `SAPE_YEAR` is hardcoded 2011 "whatever calculation_year says" (`:48-49`); Scotland/E&W Year is NOT IN PACK. `config.yaml` is NOT IN PACK.
Failure scenario A: `calculation_year` is the run year (2026) for one nation and 2011 for another. The groupby splits them: UK 2011 rows silently exclude that nation (no NaN, just a smaller sum) and a bogus extra year appears with that nation alone. Failure scenario B: a nation's file uses `"served"` lower-case; `wide["Served"]` becomes all-NaN and the UK Served rows are blank while counts look fine.
Smallest fix: in `combine_nations`, assert every cleaned table has the identical single-element `set(df["Year"])`, and assert `set(df["Series"]) <= {"", "Served", "Unserved"}`; also assert `uk.loc[total_row,"pop"] == Σ nations` explicitly rather than by construction.

**F10 — The UK table ships with no urban/rural figures at all, and NI's absence removes the key diagnostic. MAJOR. HIGH. VERIFIED.**
Evidence: `SDG_northern_ireland.py:342` `final["Urban/Rural"] = ""`; `uk_table.py:176-181` `uk = pd.DataFrame(0.0, …)` then `uk = uk + wide.reindex(all_breakdowns)` with "no fillna: a breakdown a nation lacks … makes the UK value NaN".
Failure scenario: every UK row with Urban/Rural ∈ {Urban, Rural} is NaN, because NI has no such index tuple. A statistics team receiving `SDG_11.2.1_UK_2011.csv` finds the headline SDG breakdown empty with no explanation column. And because NI has no urban/rural split, the author cannot compute the single number that would test F1 (NI urban served % vs NI rural served %).
Smallest fix: emit UK urban/rural as "UK excluding Northern Ireland" with an explicit coverage note and a `Observation Status` flag, rather than NaN; and derive an NI urban/rural proxy from NISRA settlement classification so the diagnostic exists.

**F11 — Scotland/E&W urban-rural definitions are assumed harmonised; nothing in the pack shows it. MAJOR. MEDIUM. INFERRED, partly NOT IN PACK.**
Evidence: `uk_table.py:32` hardcodes `"Urban/Rural": ["Urban", "Rural"]` and `:66-70` *raises* on any other label, so Scotland's 6-fold (or 8-fold) classification must be collapsed to binary somewhere upstream — in `read_urb_rur_class_scotland` or `ew.calculate`, neither in the pack.
Failure scenario: the Scottish classification's urban threshold is settlement size 3,000; the ONS England/Wales convention is 10,000. "Accessible Small Town" (3k-10k) is Urban in one and Rural in the other. UK Urban and UK Rural rows then mix two definitions, and the Scotland/E&W urban-rural comparison in the same table is invalid.
Smallest fix: state the collapse rule in the docstring of `SDG_scotland.py`, cite the classification source and threshold, and confirm it matches E&W; if it cannot match, suppress UK urban/rural (see F10).

**F12 — The headline is not reproducible, and the evidence document is unfinished. MAJOR. HIGH. VERIFIED.**
Evidence: `real_data_totals.md:14-18` — 88,107 highly serviced bus stops today, 89,122 in the file moved aside on 2026-12-12, 89,127 in the FIX-08 PR text; "feed contents are not frozen"; E&W fell 0.33 and Scotland 0.17 points "with no code change". Line 12: "README and ROADMAP still quote 70.05 % / 67.81 %: update after the review". Line 13 ends mid-sentence ("and the 36-LA"); line 19 is a dangling fragment ("Rerunning `pytest -m data` (full, no `-x`).") — so the real-data test result BRIEF.md:17 claims ("11 real-data tests pass") is not actually recorded here. Also two different tolerances are quoted for the same check: BRIEF.md:17 "0.2 %" vs `real_data_totals.md:10` "0.5 %".
Failure scenario: a stats team asks "which run produced 68.55 %?" There is no pinned feed hash, no run manifest, and the repo's own README contradicts the pack. Three mutually inconsistent stop counts for one artifact means at least two of the three published statements is wrong.
Smallest fix: finish lines 13 and 19, record the BODS zip SHA-256 and per-nation stop counts in a run manifest, restate one tolerance, and update README/ROADMAP in the same commit as M4 — not "after the review".

**F13 — Published counts are fractional persons. MINOR→MAJOR (publication). HIGH. VERIFIED.**
Evidence: `SDG_northern_ireland.py:94` "Scaled counts are floats, not rounded"; `SDG_scotland.py:155` "Counts stay floats"; `uk_table.py:_rows` (`:115-136`) writes `values.to_numpy()` unrounded; `SUM_TOLERANCE = 0.5 # persons` (`:36`) shows the author knows floats flow through.
Failure scenario: `SDG_11.2.1_UK_2011.csv` contains `43383398.123456` in a column whose Unit Measure is "individual". Also, small cells (e.g. NI 90+ served in Fermanagh) become non-integer, which is neither a rounding policy nor a disclosure policy.
Smallest fix: round counts to integers at output and recompute percentages from the rounded counts so Served + Unserved == Total exactly; document the rounding rule.

**F14 — The one real sum-check has an escape hatch. MINOR-MAJOR (test weakness). HIGH. VERIFIED.**
Evidence: `uk_table.py:85` `if not set(KNOWN_LABELS[col]) <= set(grp[col]) - {""}: continue`.
Failure scenario: `_bin_ages` (`SDG_scotland.py:71-74`) reindexes to `ew.AGE_BINS` with `fill_value=0`, so a config `scot_age_lst` that omits the top band yields a **zero** "90+" row rather than a missing one — that passes the presence test but understates Age parts and *is* caught. However if a whole bin is absent from the output (NI's `_la_results:300` drops rows; a nation omitting "female"), the check silently `continue`s and never runs. The guard disappears exactly when the data is broken. Duplicate labels in `scot_age_lst` would also double-count an age band (`age_df[age_cols]` with a repeated column) with no uniqueness assertion.
Smallest fix: invert the default — raise when the expected category set is absent for a nation that is supposed to have that breakdown; assert `len(set(age_cols)) == len(age_cols)`.

**F15 — Buffer values and CRS are unverifiable from the pack; NI's capacity counts are derived from the buffer numbers themselves. MINOR. HIGH. VERIFIED.**

## Run 3: shared changes diff (data_ingest, E&W, time_table_utils, config, main)




$ ls -la <scratch>/adv-m4e/ && wc -l <scratch>/adv-m4e/other_changes.diff
total 64
drwxr-xr-x. 2 user user    80 Dec 18 13:56 .
drwx------. 7 user user   760 Dec 18 13:56 ..
-rw-r--r--. 1 user user  2616 Dec 18 13:56 BRIEF.md
-rw-r--r--. 1 user user 60155 Dec 18 13:56 other_changes.diff
1376 <scratch>/adv-m4e/other_changes.diff

→ Read other_changes.diff [offset=1227, limit=150]
# Section 1 — Independent plan (short)

1. Re-run E&W end-to-end with the new shared code (TIPLOC slice, pickup filter, crs rename) and publish the delta vs the M3 output before any UK table is built. Entry: pack applied. Exit: signed-off delta note. ~2h. Fails if: no M3 baseline output retained.
2. Explain the 32% `bus_trips_to_stop_times` loss (config.yaml, diff:56) by operator before accepting 0.65 as a floor. ~3h. Fails if: feed snapshot from 2026-12-12 not archived.
3. Wire `countries` and a UK-table step into main.py so the milestone is one reproducible command. ~2h.
4. Add join-coverage thresholds for the NI population joins (ni_oa_to_sa, ni_sa_to_lgd, estimates, census tables). ~2h.
5. DEFER: grab_zip retry hardening, encoding detection polish — unrelated to indicator correctness.

# Section 2 — Attack

**F1. The shipped config cannot produce the milestone. MAJOR, HIGH, VERIFIED.**
Evidence: `+countries: ['eng_wales']  # Scotland inputs are available; NI is not yet` (other_changes.diff:10). The same diff adds full NI inputs (diff:25–33), an NI rail date decided "2026-12-12" (diff:42), and NI thresholds annotated "observed 1.0, real run 2026-12-12" (diff:66). The comment "NI is not yet [available]" directly contradicts the pack's own evidence that NI ran on real data four days earlier, and Scotland is admitted available yet not listed. main.py gains `scotland`/`northern_ireland` branches (diff:964–971) but nothing runs them, and no UK-table step appears anywhere in the pack.
Failure scenario: the statistics team clones the repo at M4, runs `python src/main.py`, and gets only `EW_results.csv`. The Scotland/NI/UK numbers in the brief were produced by unshipped, unrecorded invocations — not reproducible, therefore not publishable.
Smallest fix: `countries: ['eng_wales', 'scotland', 'northern_ireland']` plus an explicit uk_table step in main.py; delete the stale comment.

**F2. Decisions 1–4 mostly cannot be ruled on from this pack — the review scope is mis-scoped. BLOCKER (for sign-off), HIGH, VERIFIED (absence).**
SDG_scotland.py, SDG_northern_ireland.py, uk_table.py, transxchange.py, join_coverage.py, data_transform.py are not in the pack. The pack contains only the *readers* the nation scripts consume. So: whether the OA/SA→council/LGD joins are correct, whether scaling to mid-2011 conserves totals, whether breakdowns sum, whether NI's hourly test undercounts, whether UK rows aggregate, and whether the TM65→27700 transform is right are all unanswerable here. `join_coverage.py` itself — the module that supposedly raises `JoinCoverageError` — is absent, so even the enforcement semantics (unique values vs rows; raise vs warn) are unverified.
Smallest fix: re-issue the pack with the four nation scripts and join_coverage.py, or accept that M4 sign-off is deferred.

**F3. A 32% unexplained trip loss is being institutionalised as normal. MAJOR, HIGH (numbers VERIFIED; bias direction INFERRED).**
Evidence: `bus_trips_to_stop_times: 0.65  # ... (observed 0.6803, real run 2026-12-12)` (diff:56). In a complete GTFS feed, every trip in trips.txt has stop_times rows; coverage should be ~1.0. The new `seen_trip_ids` plumbing (diff:1284–1285) measures trips "that have any row in the file, before the hour filter" — so 32% of trips running on the date have *zero* stop_times rows, not merely none in 06:00–19:59.
Failure scenario: if the missing trips belong to particular operators (a merged BODS feed where some operators' stop_times didn't make it into the file), every stop served predominantly by those operators is systematically classified not-highly-serviced → served % biased *down*, nation by nation, invisibly. This is exactly the "systematic undercount" mechanism the brief fears for NI, and it is live in E&W too. Setting the floor at 0.65 (3pp below the single observation) both normalises the loss and guarantees a hard pipeline failure on any day the feed shifts slightly.
Steelman: FOR — a threshold from a real run beats an invented one. AGAINST — a threshold is not an explanation; 0.68 vs 0.65 is a 3pp margin on one snapshot.
Smallest fix: group the 32% by operator/feed before setting any threshold; raise to ~0.95 once explained, or fix the feed merge.

**F4. Three shared-code changes silently retro-change the M2/M3 E&W deliverable; nothing in the pack re-runs or diffs E&W. MAJOR, MEDIUM-HIGH, change VERIFIED / impact INFERRED.**
Evidence: (a) TIPLOC slice `line[2:10]`→`line[2:9]` for LO/LI/LT (diff:1211, 1217, 1223) — per CIF the TIPLOC is 7 chars with a separate suffix char, so suffixed TIPLOCs previously failed the MSN/NaPTAN merge and were silently dropped (`rail_mca_to_msn_tiploc` observed 0.9907 is consistent with a ~1% silent loss, diff:57); they now join, growing the E&W highly-serviced rail set. (b) New `pickup_type` filter (diff:1287–1288) drops set-down-only calls, shrinking the E&W bus set. (c) `crs_code→station_code` rename in eng_wales_pre_process ("Train stations have a CRS code, not a NaPTAN code", diff:992–994) implies the previous E&W train-stops merge was keyed wrong.
Failure scenario: the UK table combines a *new-logic* Scotland/NI with a *stale* M3 E&W row (or vice versa) → UK percentages internally inconsistent, and the previously "done" E&W headline number changes without a documented delta. Hidden ordering dependency: uk_table must consume E&W regenerated *after* these changes; the pack shows no such step.
Smallest fix: re-run E&W, publish old-vs-new served counts per LA, and note the causes.

**F5. NI population joins have zero coverage enforcement — precisely where the brief fears silent drops. MAJOR, MEDIUM, VERIFIED (absence).**
Evidence: the `join_coverage` block (diff:54–66) has five E&W OA joins at 1.0 and one NI entry (`ni_bus_stop_locations`). Nothing for ni_oa_to_sa, ni_sa_to_lgd, ni_population_estimates, ni_age, ni_disability, ni_usual_pop, despite all being new config inputs (diff:25–30). NI urban/rural isn't even an input (contrast `sc_urban_rural`, diff:23).
Failure scenario: an SA code format mismatch (e.g. estimates file uses "N92..." LGD codes on some rows, or SA codes with/without prefixes) drops SAs from the NI merge; NI total shrinks; nothing raises. The brief's "nation populations sum to the UK total exactly" would catch a *total* mismatch, but not a dropped SA offset by scaling (scaling to a fixed MYE total *masks* dropped areas — the survivors absorb the missing population, and breakdowns stop summing to the total).
Smallest fix: add 1.0 thresholds for every NI population join, recorded in the nation script.

**F6. NI census populations parsed with `errors="coerce"` — silent NaN drop. MINOR, HIGH, VERIFIED.**
Evidence: `df[col] = pd.to_numeric(df[col], errors="coerce")` in read_ni_usual_pop (diff:891). The Scotland readers use `_dash_to_zero_int`, which raises on junk (diff:633–645); the NI reader coerces. No Males+Females==All check.
Failure scenario: NISRA republishes KS101NI with "x"/".." disclosure cells → NaN → pandas `.sum()` skips them → a few SAs contribute zero people, breakdowns stop summing, no error anywhere.
Smallest fix: `if df[cols[1:]].isna().any().any(): raise`.

**F7. No uniqueness asserts on the scaling-anchor tables. MINOR, MEDIUM, VERIFIED.**
read_nrs_mid2011 (diff:763–780) and read_ni_population_estimates (diff:895–910) return code→total frames with no `is_unique` check, while read_ni_oa_to_sa does raise on duplicates (diff:933–935). If "Table 1" carries an age dimension (multiple rows per council at Year=2011, Sex=Persons), the Scotland merge multiplies each council's population by the number of matching rows.
Smallest fix: assert `df["code"].is_unique` / `df["Area_Code"].is_unique`.

**F8. NI rail is tested on a different day than the fixed method rule. MINOR, HIGH, VERIFIED.**
Evidence: `ni_rail_timetable_date: '2026-12-02'  # ... NIR file ends 13 Dec` (diff:42) vs the brief's fixed "one configured weekday (2026-12-16)" and `timetable_date: '2026-12-16'` (diff:40). Not in pack: whether NI *bus* also uses 16 Dec, or whether the NI TXC feed even covers 16 Dec.
Failure scenario: NI rail highly-serviced set reflects early-December schedules, NI bus mid-December, E&W/Scotland 16 Dec → cross-nation comparison in the UK table is not like-for-like. Defensible as a documented deviation, but it must appear in the published methodology note, and the brief's "fixed rule" text is now wrong.
Smallest fix: document per-nation test dates in the output metadata; verify the NI bus date.

**F9. MCA field semantics: the TIPLOC fix proves the slicing convention was wrong somewhere, and the neighbouring slices were never re-verified. MINOR, LOW-MEDIUM, INFERRED.**
Evidence: diff:1209–1224 — only the TIPLOC slices changed; `departure_time = line[15:19]` for both LI and LT and `activity_type = line[42:54]` / `line[25:37]` / `line[29:41]` are untouched. Per the Rail Data Dictionary, LI scheduled departure is chars 15–18 (0-based [14:18]), and LT has *no* departure field (arrival chars 11–14, activity 15–26) — so LT "departures" would be parsed out of the activity text. Also, train_highly_serviced_stops counts a call as a departure "if its CIF activity includes T, TB or U" (diff:1342), which, if LT records parse, counts terminating *arrivals* as boardable departures and inflates highly-serviced stations. I cannot confirm the exact spec offsets from the pack — NOT IN PACK.
Smallest fix: validate one LO/LI/LT triple from a real MCA file against the dictionary character-by-character, and state whether LT records are excluded from the departure test.

**F10. `resolve_stp_schedules`: the docstring changed, the code didn't (in this pack). MINOR, MEDIUM, VERIFIED (docstring-only hunk).**
Evidence: diff:1231–1235 replaces "O replaces the P…, N counts on its own" with "the lowest-ranked of O, N and P wins (O over N over P)". Either the old doc was wrong or the behaviour changed in code not shown. If the implementation still lets P and N both count, duplicate schedules are harmless for an hourly-presence test — but if C does *not* remove every schedule for the UID, cancelled trains count as departures → overcount.
Smallest fix: show a test for {C+P}, {O+P}, {N+P} on one UID/date; none is in the pack.

**F11. `_count` emits mixed int/float strings into the published CSVs. MINOR, HIGH, VERIFIED.**
Evidence: diff:121–127, 139–149, 158–160. Scotland's scaled populations are fractional by design; "Total"/"Served" cells will read e.g. `1234` for E&W and `1234.567891` for Scotland. uk_table.py (not in pack) must parse and sum these; any int()/float() inconsistency there breaks the "sum to UK exactly" property, and a statistics team cannot publish fractional persons without a stated rounding rule.
Smallest fix: fix a publication rounding convention (e.g. round to nearest person at output, keep fractions internally) and assert nation sums equal the UK row after rounding.

**F12. Thresholds calibrated on one snapshot hard-fail future runs. MINOR, HIGH, VERIFIED.**
`bus_stop_times_to_naptan: 0.995` vs observed 0.9994, `rail_msn_to_station_locations: 0.97` vs 0.9767 (diff:55–58). A Christmas-period feed or one small operator with non-NaPTAN stop_ids trips `JoinCoverageError` and stops the whole pipeline — and since jc is not in pack, whether it raises or warns is unverifiable. Also, every "observed" value is dated 2026-12-12, four days *before* the configured test date 2026-12-16; nothing in the pack proves the feeds used actually contained 16-Dec schedules (the NIR note at diff:42 proves at least one feed did not reach it).

**F13. Scope creep: the grab_zip retry/streaming rewrite (diff:280–390) is unrelated to M4's indicator correctness, cannot have been exercised under the "no network" constraint, and ships untested in this milestone.** One line only: defer it or evidence it separately.

**Security/privacy:** nothing material — aggregate statistics, no personal data; the `.part`-then-rename download is an improvement, not a risk.

**Claims stronger than the evidence (brief lines 17–18):** "nation populations sum to the UK total exactly" checks denominators only — not served counts, not breakdown-sums-to-total, not that Scotland sums to the *MYE* anchor (0.2%-of-census is a different target than mid-2011 estimates). "642 unit tests pass" — no test is in the pack; for fixed-offset binary parsing (F9) and STP precedence (F10), tests written against the implementation prove nothing about the spec. "11 real-data tests" ran on data whose coverage observations predate the configured timetable date (F12).

## Answers to the five decisions

1. **Scotland/NI joins, scaling, aggregation:** Cannot be cleared. Readers in pack are plausible but carry F5 (no NI join enforcement), F6 (silent coerce), F7 (no uniqueness on the scaling anchors), and F9-of-data-ingest: `read_ni_oa_to_sa` collapses each SA to "its first 2001 output area" (diff:913–936) — if that OA's centroid is used to locate the SA for the served test, a whole SA's population is pinned to an arbitrary point that can sit on the wrong side of a buffer. Purpose NOT IN PACK. Breakdown-sums-to-total: NOT IN PACK.
2. **NI TXC logic:** NOT IN PACK (transxchange.py absent) — no ruling. Pack-side facts: stop *locations* are fully covered (observed 1.0, diff:66), so the 35% is not a location-join failure; the NI rail day is 2026-12-02, not the rule's date (F8). Before believing a bug, compute E&W's *rural-only* served % as a comparator — if it is ~30–40%, NI's 35% may be genuine geography, not logic.
3. **uk_table.py:** NOT IN PACK. Hazards it must survive: F11's mixed-type strings, percentages recomputed from summed counts (never averaged), and E&W regenerated post-F4 rather than lifted from M3.
4. **CRS/buffers:** E&W verified in pack — buffers in metres over EPSG:27700 Easting/Northing (diff:38–39, 95–98), consistent with the rules. NI transform NOT IN PACK; config asserts "X_COORD/Y_COORD, TM65 Irish Grid" (diff:31). Check: 6-digit coords → EPSG:29902, 7-digit → ITM EPSG:2157; buffers must be applied after reprojection, in metres. NI's non-zero 35% weakly suggests no gross CRS error, but a degrees-vs-metres buffer bug would hide inside it.
5. **The brief's decision 5 is factually wrong:** it says "the shared data_ingest and E&W changes are not included" — they are the bulk of the pack (diff:67–955). Ruling on them: F3, F4, F6, F11, F12 apply. The genuinely missing shared piece is `join_coverage.py` itself.

# Section 7 — Verdict

**PROCEED WITH CHANGES** — the shared readers are mostly loud-failing and the method is untouched, but M4 cannot be signed as publishable while the shipped config produces only E&W (F1), a 32% unexplained GTFS trip loss is enshrined as a 0.65 floor (F3), and the same diff silently retro-changes the E&W baseline with no delta (F4).
