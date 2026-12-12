"""Rebuild the ./data folder the pipeline expects.

The project's Google Cloud bucket (11-2-1-all-data) no longer exists, so this
script recreates its contents from three places, in order of preference:

1. **Git history.** Several original input files were committed in 2020-21
   before the data moved to the bucket. These are exactly the files the code
   was written against, so they are restored first.
2. **Public downloads.** ONS Open Geography Portal layers (via the ArcGIS
   query API) and the ONS output-area population estimates (2002-2012).
3. **Manual downloads.** Anything that needs a login or has no stable link is
   listed at the end with where to get it. See data_sources.md.

The ``ni`` step downloads the Northern Ireland inputs (census tables, SAPE, lookups, SA2011
shapefile, Translink stop lists); ``ni_timetable`` downloads the Translink timetables and is
not in the default steps because the zips are large.

NaPTAN stops and the bus timetables (BODS GTFS) are not downloaded here: the
pipeline does that itself. The ``stations`` step only adds the NaPTAN rail (ATCO
area 910) XML and builds station_locations.csv from it and the newest stops CSV.

Usage (from the repo root, in a full clone with history):
    python scripts/fetch_data.py            # fetch everything automatic
    python scripts/fetch_data.py --check    # only report what is present/missing
    python scripts/fetch_data.py --only git,geo,pop,stations,ni,ni_timetable

Each step skips files that already exist, so it is safe to re-run.
"""

from __future__ import annotations

import argparse
import io
import re
import subprocess
import sys
import time
import zipfile
from pathlib import Path

import requests

REPO = Path(__file__).resolve().parent.parent
DATA = REPO / "data"
UA = {"User-Agent": "SDG_11.2.1 data fetcher (open-source research project)"}

# ---------------------------------------------------------------------------
# 1. Files recoverable from git history: (path in history, path the code reads)
# ---------------------------------------------------------------------------
_PWC = "data/pop_weighted_centroids/Output_Areas__December_2011__Population_Weighted_Centroids"
GIT_FILES = [
    ("data/Output_Areas__December_2011__Boundaries_EW_BGC.csv",
     "data/Output_Areas__December_2011__Boundaries_EW_BGC.csv"),
    ("data/RUC11_OA11_EW.csv", "data/RUC11_OA11_EW.csv"),
    ("data/nomis_QS303.csv", "data/disability_status/nomis_QS303.csv"),
] + [
    (f"{_PWC}.{ext}",
     f"data/pop_weighted_centroids/2011/Output_Areas__December_2011__Population_Weighted_Centroids.{ext}")
    for ext in ("shp", "shx", "dbf", "prj", "cpg")
]

# ---------------------------------------------------------------------------
# 2a. ONS Open Geography Portal layers (ArcGIS FeatureServer query API)
# ---------------------------------------------------------------------------
_AGS = "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services"
GEO_LAYERS = [
    {   # used by eng_wales_pre_process.py (calculation_year 2011)
        "name": "Local Authority Districts (December 2011) Boundaries EW BGC",
        "url": f"{_AGS}/Local_Authority_Districts_December_2011_GCB_EW_2022/FeatureServer/0",
        "out": "data/LA_shp/2011/LAD_Dec_2011_EW_BGC.shp",
        "rename": {"lad11cd": "LAD11CD", "lad11nm": "LAD11NM"},
        "keep": ["LAD11CD", "LAD11NM"],
    },
    {   # used by SDG_northern_ireland.py (boundary_year 2021); no longer by SDG_scotland.py
        "name": "Local Authority Districts (December 2021) Boundaries UK BGC",
        "url": f"{_AGS}/Local_Authority_Districts_December_2021_UK_BGC_2022/FeatureServer/0",
        "out": "data/LA_shp/2021/LAD_Dec_2021_UK_BGC.shp",
        "keep": ["LAD21CD", "LAD21NM"],
    },
    {   # used by eng_wales_pre_process.py (ew_oa_lookup_year 2011): OA11CD + LAD11NM
        "name": "Output Area (2011) to LSOA to MSOA to LAD (December 2011) Exact Fit Lookup in EW",
        "url": f"{_AGS}/OA11_LSOA11_MSOA11_LAD11_EW_LUv2_b3fe7c68f4b2420185eaff6284d4c125/FeatureServer/0",
        "out": "data/oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv",
        "table": True,
    },
]

# 2b. ONS CSV collections (zip download), file to extract -> where the code reads it
ONS_ZIPS = [
    {   # no longer used by SDG_scotland.py (it reads the NRS 2011 OA index instead)
        "name": "Postcode to OA (2011) to LSOA to MSOA to LAD (November 2021) Best Fit Lookup in the UK",
        "url": "https://www.arcgis.com/sharing/rest/content/items/d0ee7c6dcc444c92a7b700cbb17f9ec7/data",
        "member": r"PCD_OA_LSOA_MSOA_LAD_NOV21_UK_LU\.csv$",
        "out": "data/oa_la_mapping/scotland/2021/PCD_OA_LSOA_MSOA_LAD_NOV21_UK_LU.csv",
    },
]

# ---------------------------------------------------------------------------
# 2c. ONS census output area population estimates, mid-2002 to mid-2012,
#     one zip per region. Read by pop_estimates_pre_process.py from
#     data/population_estimates/2002-2012/*.xls
# ---------------------------------------------------------------------------
_ONS_DS = ("https://www.ons.gov.uk/peoplepopulationandcommunity/"
           "populationandmigration/populationestimates/datasets/")
POP_REGIONS = {
    "North East": "censusoutputareaestimatesinthenortheastregionofengland",
    "North West": "censusoutputareaestimatesinthenorthwestregionofengland",
    "Yorkshire and The Humber": "censusoutputareaestimatesintheyorkshireandthehumberregionofengland",
    "East Midlands": "censusoutputareaestimatesintheeastmidlandsregionofengland",
    "West Midlands": "censusoutputareaestimatesinthewestmidlandsregionofengland",
    "East": "censusoutputareaestimatesintheeastregionofengland",
    "London": "censusoutputareaestimatesinthelondonregionofengland",
    "South East": "censusoutputareaestimatesinthesoutheastregionofengland",
    "South West": "censusoutputareaestimatesinthesouthwestregionofengland",
    "Wales": "censusoutputareaestimatesinwales",
}
POP_DIR = "data/population_estimates/2002-2012"

# 2d. station_locations.csv (station_code = CRS) from the NaPTAN rail XML + the stops CSV
NAPTAN_RAIL_URL = "https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes=910&dataFormat=xml"
NAPTAN_RAIL_XML = "data/stops/naptan_rail_910.xml"
STATION_LOCATIONS = "data/england_train_timetable/station_locations.csv"

# 2e. Translink (Northern Ireland) TransXChange timetables, OpenDataNI, Open Government Licence.
#     Zips are downloaded as-is; extract the XML into data/ni_timetable/xml for transxchange.py.
NI_TIMETABLE_RAW = "data/ni_timetable/raw"
NI_TIMETABLE_URLS = [
    "https://admin.opendatani.gov.uk/dataset/c1acee5b-a400-46bd-a795-9bf7637ff879/resource/"
    "291cbb54-7bb3-4df7-8599-0c8f49a20be6/download/combined-ulsterbus-and-goldliner-txc-11th-nov-26.zip",
    "https://admin.opendatani.gov.uk/dataset/6d9677cf-8d03-4851-985c-16f73f7dd5fb/resource/"
    "f2c58049-7ca9-4576-b3bd-1b3d8a8674e0/download/metro-and-glider-txc-11th-nov-26.zip",
    "https://admin.opendatani.gov.uk/dataset/e41b1057-b0bd-4419-95eb-77057c8ad6b0/resource/"
    "ff8c5dd8-dcfd-4141-a270-df242f114215/download/nir-and-enterprise-10-sept-26.zip",
]

# 2f. Northern Ireland inputs, all public direct URLs (NISRA, OpenDataNI; Open Government Licence).
#     "out" is what config.yaml / the code reads. The SA2011 shapefile is a zip: every member is
#     extracted beside "out". The stop lists are the current Translink lists, not 2011.
_NISRA = "https://www.nisra.gov.uk"
_ODNI = "https://admin.opendatani.gov.uk/dataset"
NI_DOWNLOADS = [
    {"name": "Census 2011 KS101NI usual residents",
     "url": f"{_NISRA}/system/files/statistics/census-2011-ks101ni.xlsx",
     "out": "data/ni_raw/census-2011-ks101ni.xlsx"},
    {"name": "Census 2011 QS103NI age",
     "url": f"{_NISRA}/system/files/statistics/census-2011-qs103ni.xlsx",
     "out": "data/census-2011-qs103ni.xlsx"},
    {"name": "Census 2011 QS303NI disability",
     "url": f"{_NISRA}/system/files/statistics/census-2011-qs303ni.xlsx",
     "out": "data/ni_raw/census-2011-qs303ni.xlsx"},
    {"name": "Small area population estimates (SAPE20, sheet Flat)",
     "url": f"{_NISRA}/system/files/statistics/SAPE20-SA-Totals.xlsx",
     "out": "data/ni_raw/SAPE20-SA-Totals.xlsx"},
    {"name": "11DC lookup (SA2011 to LGD2014)",
     "url": f"{_NISRA}/files/nisra/publications/11DC_Lookup_1_0.xls",
     "out": "data/ni_raw/11DC_Lookup_1_0.xls"},
    {"name": "2001 OA to 2011 SA lookup",
     "url": f"{_NISRA}/files/nisra/publications/Look-up%20Tables_0.xlsx",
     "out": "data/ni_raw/Look-up_Tables_0.xlsx"},  # no space: report() lines are split on spaces
    {"name": "SA2011 shapefile (X_COORD/Y_COORD, TM65 Irish Grid)",
     "url": f"{_NISRA}/files/nisra/publications/SA2011_Esri_Shapefile_0.zip",
     "out": "data/ni_raw/SA2011_shapefile/SA2011.shp"},
    {"name": "Translink bus stop list",
     "url": f"{_ODNI}/495c6964-e8d2-4bf1-9942-8d950b3a0ceb/resource/"
            "fe217aa6-b015-4a2e-99e3-a8e7230b707a/download/translink-bus-stop-list.csv",
     "out": "data/stops/NI/bus_stops_ni.csv"},
    {"name": "Translink stations (Type R = rail)",
     "url": f"{_ODNI}/76fb7478-cc19-4254-af3c-b269596bc711/resource/"
            "30592a73-9641-4ce0-b5b7-db2b0f14bac2/download/translink-stationsni.csv",
     "out": "data/stops/NI/train_stops_ni.csv"},
]

# ---------------------------------------------------------------------------
# 3. Manual downloads (no stable direct link, or a login is needed)
# ---------------------------------------------------------------------------
# Each entry: (label, repo-relative paths (globs allowed), where to get them). Shown by report()
# only; never part of missing_inputs(), so a run is not blocked by them.
MANUAL = [
    ("Rail Delivery Group timetable feed (CIF)",
     ["data/england_train_timetable/RJTTF*MSN.txt", "data/england_train_timetable/RJTTF*MCA.txt"],
     "Rail Delivery Group timetable feed, Rail Data Marketplace, https://raildata.org.uk/, product 'Timetable - Full Refresh - Weekly' (free account). "
     "Set train_msn_filename / train_mca_filename in config.yaml to the release you download."),
    ("Scotland's Census 2011, output area tables",
     ["data/KS101SC.csv", "data/QS103_scotland_age.csv", "data/disability_status/QS303_scotland.csv"],
     "Scotland's Census 2011, output area tables KS101SC, QS103SC, QS303SC: "
     "https://www.scotlandscensus.gov.uk/search-the-census"),
    ("Scottish Government Urban Rural Classification 2013-2014",
     ["data/urban_rural/scotland/oa2011_urban_rural_2013_2014.csv"],
     "Scottish Government Urban Rural Classification 2013-2014, output area lookup (gov.scot / statistics.gov.scot)."),
    ("NRS 2011 output area population weighted centroids",
     ["data/pop_weighted_centroids/scotland/2011/OutputArea2011_PWC.shp"],
     "National Records of Scotland, 2011 output area population weighted centroids (NRS geography products)."),
    ("NRS 2011 Census Indexes (OA to council area)",
     ["data/oa_la_mapping/scotland/2011/indexes/OA_TO_HIGHER_AREAS.csv",
      "data/oa_la_mapping/scotland/2011/indexes/COUNCIL AREA 2011 LOOKUP.csv"],
     "National Records of Scotland, 2011 Census Indexes CSV files (NRS web archive); unzip into indexes/."),
    ("NRS mid-year population estimates time series",
     ["data/population_estimates/scotland/nrs-mye-time-series.xlsx"],
     "https://www.nrscotland.gov.uk/media/kmepnkhq/mid-year-population-estimates-time-series-data.xlsx"),
    ("NaPTAN rail station locations (built by the stations step)",
     ["data/england_train_timetable/station_locations.csv"],
     "Not a download: built by `python scripts/fetch_data.py --only stations` from the NaPTAN rail XML "
     "and the newest data/stops/stops_<date>.csv."),
]


# ---------------------------------------------------------------------------
def _get(url: str, **kw) -> requests.Response:
    """GET with retries; backs off on HTTP 429 (ONS rate-limits quickly)."""
    for attempt in range(6):
        r = requests.get(url, headers=UA, timeout=300, **kw)
        if r.status_code == 429:
            wait = 30 * (attempt + 1)
            print(f"    rate limited, waiting {wait} s")
            time.sleep(wait)
            continue
        r.raise_for_status()
        return r
    r.raise_for_status()
    return r


def fetch_git() -> None:
    print("\n[git] restoring original files from git history")
    for hist, out in GIT_FILES:
        dest = REPO / out
        if dest.exists():
            print(f"  ok   {out}")
            continue
        sha = subprocess.run(
            ["git", "-C", str(REPO), "log", "--all", "-1", "--format=%H",
             "--diff-filter=AM", "--", hist],
            capture_output=True, text=True, check=True).stdout.strip()
        if not sha:
            print(f"  MISS {hist} not in history (shallow clone?)")
            continue
        blob = subprocess.run(["git", "-C", str(REPO), "show", f"{sha}:{hist}"],
                              capture_output=True, check=True).stdout
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(blob)
        print(f"  got  {out}  ({len(blob)/1e6:.1f} MB, from {sha[:7]})")


def _arcgis_features(url: str, geometry: bool) -> list[dict]:
    meta = _get(url, params={"f": "json"}).json()
    page = int(meta.get("maxRecordCount") or 1000)
    feats, offset = [], 0
    while True:
        params = {"where": "1=1", "outFields": "*", "f": "geojson" if geometry else "json",
                  "resultOffset": offset, "resultRecordCount": page,
                  "orderByFields": "OBJECTID" if any(
                      f["name"] == "OBJECTID" for f in meta.get("fields", [])) else ""}
        if geometry:
            params["outSR"] = 27700
        else:
            params["returnGeometry"] = "false"
        data = _get(f"{url}/query", params=params).json()
        batch = data.get("features", [])
        feats += batch
        print(f"    {len(feats)} records", end="\r")
        if len(batch) < page and not data.get("exceededTransferLimit"):
            break
        offset += len(batch)
    print()
    return feats


def fetch_geo() -> None:
    import geopandas as gpd
    import pandas as pd

    print("\n[geo] ONS Open Geography Portal")
    for layer in GEO_LAYERS:
        dest = REPO / layer["out"]
        if dest.exists():
            print(f"  ok   {layer['out']}")
            continue
        print(f"  get  {layer['name']}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if layer.get("table"):
            feats = _arcgis_features(layer["url"], geometry=False)
            df = pd.DataFrame([f["attributes"] for f in feats]).drop(
                columns=["ObjectId", "OBJECTID"], errors="ignore")
            df.to_csv(dest, index=False)
        else:
            feats = _arcgis_features(layer["url"], geometry=True)
            gdf = gpd.GeoDataFrame.from_features(feats, crs="EPSG:27700")
            gdf = gdf.rename(columns=layer.get("rename", {}))
            gdf = gdf[layer["keep"] + ["geometry"]]
            gdf.to_file(dest)
        print(f"  got  {layer['out']}")

    for item in ONS_ZIPS:
        dest = REPO / item["out"]
        if dest.exists():
            print(f"  ok   {item['out']}")
            continue
        print(f"  get  {item['name']}")
        z = zipfile.ZipFile(io.BytesIO(_get(item["url"]).content))
        member = next(n for n in z.namelist() if re.search(item["member"], n))
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(z.read(member))
        print(f"  got  {item['out']}")


def fetch_pop() -> None:
    print("\n[pop] ONS census output area population estimates, mid-2002 to mid-2012")
    out_dir = REPO / POP_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    for region, slug in POP_REGIONS.items():
        page = _get(_ONS_DS + slug).text
        links = sorted(set(re.findall(r'/file\?uri=[^"]+mid2002tomid2012[^"]+\.zip', page)))
        if not links:
            print(f"  MISS {region}: no mid-2002 to mid-2012 file on {_ONS_DS + slug}")
            continue
        z = zipfile.ZipFile(io.BytesIO(_get("https://www.ons.gov.uk" + links[0]).content))
        for name in z.namelist():
            if name.lower().endswith((".xls", ".xlsx")):
                dest = out_dir / Path(name).name
                if dest.exists():
                    print(f"  ok   {dest.relative_to(REPO)}")
                else:
                    dest.write_bytes(z.read(name))
                    print(f"  got  {dest.relative_to(REPO)}")
        time.sleep(10)  # ONS returns 429 if pages are fetched quickly


def fetch_ni_timetable() -> None:
    print("\n[ni_timetable] Translink TransXChange timetables (OpenDataNI, Open Government Licence)")
    out_dir = REPO / NI_TIMETABLE_RAW
    out_dir.mkdir(parents=True, exist_ok=True)
    for url in NI_TIMETABLE_URLS:
        dest = out_dir / url.rsplit("/", 1)[-1]
        if dest.exists():
            print(f"  ok   {dest.relative_to(REPO)}")
            continue
        part = dest.with_name(dest.name + ".part")
        part.write_bytes(_get(url).content)
        part.replace(dest)
        print(f"  got  {dest.relative_to(REPO)}")


def fetch_ni() -> None:
    print("\n[ni] NISRA and OpenDataNI inputs")
    for item in NI_DOWNLOADS:
        dest = REPO / item["out"]
        if dest.exists():
            print(f"  ok   {item['out']}")
            continue
        print(f"  get  {item['name']}")
        body = _get(item["url"]).content
        dest.parent.mkdir(parents=True, exist_ok=True)
        if item["url"].endswith(".zip"):
            z = zipfile.ZipFile(io.BytesIO(body))
            for name in z.namelist():
                if not name.endswith("/"):
                    (dest.parent / Path(name).name).write_bytes(z.read(name))
        else:
            part = dest.with_name(dest.name + ".part")
            part.write_bytes(body)
            part.replace(dest)
        print(f"  got  {item['out']}")


def fetch_stations(stops_csv, rail_xml, out) -> Path:
    """Build station_locations.csv (station_code = CRS, latitude, longitude) and return its path."""
    import pandas as pd

    sys.path.insert(0, str(REPO / "src"))
    import station_locations as sl

    stops = pd.read_csv(stops_csv, low_memory=False,
                        usecols=["ATCOCode", "StopType", "Status", "Latitude", "Longitude"])
    df = sl.build_station_locations(stops, sl.parse_rail_refs(rail_xml))
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    return out


def fetch_stations_step() -> None:
    print("\n[stations] station_locations.csv from NaPTAN rail (ATCO area 910)")
    dest = REPO / STATION_LOCATIONS
    if dest.exists():
        print(f"  ok   {STATION_LOCATIONS}")
        return
    xml = REPO / NAPTAN_RAIL_XML
    if not xml.exists():
        xml.parent.mkdir(parents=True, exist_ok=True)
        part = xml.with_name(xml.name + ".part")
        part.write_bytes(_get(NAPTAN_RAIL_URL).content)
        part.replace(xml)
        print(f"  got  {NAPTAN_RAIL_XML}")
    stops = sorted((REPO / "data" / "stops").glob("stops_*.csv"))
    if not stops:
        print("  MISS data/stops/stops_<date>.csv (run the pipeline once to download NaPTAN stops)")
        return
    fetch_stations(stops[-1], xml, dest)
    print(f"  got  {STATION_LOCATIONS}  (from {stops[-1].name})")


def _expected_paths() -> list[str]:
    return ([o for _, o in GIT_FILES] + [l["out"] for l in GEO_LAYERS]
            + [i["out"] for i in ONS_ZIPS] + [d["out"] for d in NI_DOWNLOADS]
            + [STATION_LOCATIONS]
            + [f"{NI_TIMETABLE_RAW}/{u.rsplit('/', 1)[-1]}" for u in NI_TIMETABLE_URLS])


def _pop_regions_present() -> int:
    return len(list((REPO / POP_DIR).glob("*.xls*"))) if (REPO / POP_DIR).exists() else 0


def _manual_present(path: str) -> bool:
    """A manual path is present if it exists, or if a glob in it matches at least one file."""
    return any(REPO.glob(path))


def missing_inputs() -> list[str]:
    """Automatic inputs not yet on disk, as repo-relative paths (the MISS lines of report())."""
    missing = [p for p in _expected_paths() if not (REPO / p).exists()]
    if _pop_regions_present() < len(POP_REGIONS):
        missing.append(f"{POP_DIR}/")
    return missing


def report() -> None:
    print("\n[check] expected inputs")
    for p in _expected_paths():
        print(f"  {'ok  ' if (REPO / p).exists() else 'MISS'} {p}")
    n = _pop_regions_present()
    print(f"  {'ok  ' if n >= len(POP_REGIONS) else 'MISS'} {POP_DIR}/ ({n} of {len(POP_REGIONS)} regions)")
    print("\n[manual] download these yourself (details in data_sources.md):")
    for label, paths, where in MANUAL:
        print(f"  {label}")
        for path in paths:
            print(f"  {'ok  ' if _manual_present(path) else 'MISS'} {path}")
        print(f"      {where}")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--check", action="store_true", help="only report what is present")
    ap.add_argument("--only", default="git,geo,pop,stations,ni",
                    help="comma list of: git, geo, pop, stations, ni, ni_timetable")
    args = ap.parse_args()
    if not args.check:
        steps = {"git": fetch_git, "geo": fetch_geo, "pop": fetch_pop,
                 "stations": fetch_stations_step, "ni": fetch_ni,
                 "ni_timetable": fetch_ni_timetable}
        for s in args.only.split(","):
            steps[s.strip()]()
    report()
    return 0


if __name__ == "__main__":
    sys.exit(main())
