# Data sources

The project's Google Cloud bucket (`11-2-1-all-data`) has been **deleted**, so the
`data/` folder has to be rebuilt. `scripts/fetch_data.py` does most of it:

```bash
python scripts/fetch_data.py           # restore + download everything automatic
python scripts/fetch_data.py --check   # list what is present / missing
```

`config.yaml` is set to `cloud_local: "local"`: every path below is relative to the
repo root, exactly as the code reads it. `data/` is git-ignored.

Checked 2026-12-09; rail timetable rows updated 2026-12-11; NI inputs automatic 2026-12-12.

## Downloaded by the pipeline itself

| Path | Source | Used by |
|---|---|---|
| `data/stops/` (NaPTAN, refreshed if older than 7 days) | DfT NaPTAN API, `naptan_api` in config | all |
| `data/nptdr_2011/extracted/October-2011/Single Zips/NaPTANcsv.zip` (NaPTAN CSV, October 2011) | DfT NPTDR October 2011 snapshot (OGL), <https://webarchive.nationalarchives.gov.uk/ukgwa/20200811183150if_/http://data.dft.gov.uk.s3.amazonaws.com/nptdr/October-2011.zip>, saved as `data/nptdr_2011/raw/October-2011.zip` (1,272,022,135 bytes) | Read only when `input_vintage: '2011'` (the 2011 network, TASK-30); `scripts/build_nptdr_stops_2011.py` turns it into `data/nptdr_2011/stops/Stops.feather` for the 2011 run (TASK-28, TASK-30) |
| `data/nptdr_2011/extracted/October-2011/National Files/national_bus_excluding_SouthamptonHantsPoortsmouth_ATCOPT.zip` (ATCO-CIF, 1.6 GB unpacked, week of 3 to 9 October 2011) | DfT NPTDR October 2011 snapshot (OGL), same download as above | Read only when `input_vintage: '2011'` (the 2011 network, TASK-30); `scripts/build_nptdr_2011_timetables.py` (TASK-29) builds `data/nptdr_2011/bus_highly_serviced_stops.feather` for Wednesday 2011-10-05 |
| `data/nptdr_2011/extracted/October-2011/National Files/nationa_rail_ATCORAIL.zip` (ATCO-CIF, 23 MB unpacked, file name as published) | DfT NPTDR October 2011 snapshot (OGL), same download as above | Read only when `input_vintage: '2011'` (the 2011 network, TASK-30); `scripts/build_nptdr_2011_timetables.py` (TASK-29) builds `data/nptdr_2011/train_highly_serviced_stops.feather` |
| `data/england_bus_timetable/raw/regional/*.zip` (GTFS, 11 regional zips covering Great Britain: east_anglia, east_midlands, london, north_east, north_west, south_east, south_west, west_midlands, yorkshire, wales, scotland) | DfT Bus Open Data Service, `eng_bus_timetable_region_url` in config with `{region}` filled from `eng_bus_timetable_regions`. Used when `bus_feed: regional` (the default). Downloaded if missing or more than 7 days old, each checked to be a zip (an unknown region returns a 34-byte JSON body with HTTP 200). Downloaded 19 December 2026; services from 19 December 2026 onward | `time_table/bods_regional.py`, `time_table/SDG_bus_timetable.py` |
| `data/england_bus_timetable/raw/itm_all_gtfs.zip` (GTFS, whole of Great Britain, national file) | DfT Bus Open Data Service, `eng_bus_timetable_data` in config. Used only when `bus_feed: national`. Truncated at about 6.44 GB, so trips are incomplete (TASK-18) | Not read unless `bus_feed: national` (`time_table/SDG_bus_timetable.py`) |

The bus test date is `bus_timetable_date` (Wednesday 13 January 2027), which overrides `timetable_date`
for the Great Britain bus step only. Other config keys for the bus step: `bus_feed` (`regional` or
`national`), `eng_bus_timetable_regions`, `eng_bus_timetable_region_url` and `eng_bus_timetable_zip_dir`.

## Automatic: `scripts/fetch_data.py`

| Path | Source | How | Used by |
|---|---|---|---|
| `data/Output_Areas__December_2011__Boundaries_EW_BGC.csv` | ONS, OA (Dec 2011) boundaries EW BGC, attributes | git history | `eng_wales_pre_process.py` |
| `data/RUC11_OA11_EW.csv` | ONS, Rural Urban Classification (2011) of OAs in EW | git history | `eng_wales_pre_process.py` |
| `data/disability_status/nomis_QS303.csv` | Nomis, Census 2011 QS303EW (long-term health problem or disability), OA level | git history | `eng_wales_pre_process.py` |
| `data/pop_weighted_centroids/2011/*.shp` | ONS, OA (Dec 2011) population weighted centroids | git history | `eng_wales_pre_process.py` |
| `data/LA_shp/2011/LAD_Dec_2011_EW_BGC.shp` | ONS Open Geography Portal, LAD (Dec 2011) Boundaries EW BGC | ArcGIS query API | `eng_wales_pre_process.py` |
| `data/LA_shp/2021/LAD_Dec_2021_UK_BGC.shp` | ONS Open Geography Portal, LAD (Dec 2021) Boundaries UK BGC | ArcGIS query API | `SDG_northern_ireland.py` (no longer read by `SDG_scotland.py`) |
| `data/oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv` | ONS, OA (2011) to LSOA to MSOA to LAD (Dec 2011) lookup EW | ArcGIS query API | `eng_wales_pre_process.py` |
| `data/oa_la_mapping/scotland/2021/PCD_OA_LSOA_MSOA_LAD_NOV21_UK_LU.csv` | ONS, Postcode to OA (2011) … LAD (Nov 2021) lookup UK | ONS zip download | none (no longer read by `SDG_scotland.py`) |
| `data/population_estimates/2002-2012/*.xls` | ONS, Census output area population estimates mid-2002 to mid-2012, one file per English region + Wales | found on each region's ONS dataset page | `pre_processing/pop_estimates_pre_process.py` |
| `data/ni_raw/census-2011-ks101ni.xlsx` | NISRA Census 2011 KS101NI (usual residents), sheet `SA` (4,537 small areas) | direct download | `SDG_northern_ireland.py` |
| `data/census-2011-qs103ni.xlsx` | NISRA Census 2011 QS103NI (age), sheet `SA` | direct download | `SDG_northern_ireland.py` |
| `data/ni_raw/census-2011-qs303ni.xlsx` | NISRA Census 2011 QS303NI (disability), sheet `SA` | direct download | `SDG_northern_ireland.py` |
| `data/ni_raw/SAPE20-SA-Totals.xlsx` | NISRA small area population estimates, sheet `Flat` (Year 2011 is the population base) | direct download | `SDG_northern_ireland.py` |
| `data/ni_raw/11DC_Lookup_1_0.xls` | NISRA, SA2011 to 11 LGDs lookup, sheet `SA2011_2_LGD2014` | direct download | `SDG_northern_ireland.py` |
| `data/ni_raw/Look-up_Tables_0.xlsx` | NISRA, 2001 OA to 2011 SA lookup (originally `Look-up Tables_0.xlsx`; saved without the space) | direct download | not read by the NI calculation |
| `data/ni_raw/SA2011_shapefile/SA2011.shp` | NISRA SA2011 Esri shapefile (zip, all members extracted). `X_COORD` / `Y_COORD` are geographically weighted centroids in TM65 Irish Grid, converted to EPSG:27700; NISRA publishes no 2011 population weighted centroids | direct download | `SDG_northern_ireland.py` |
| `data/stops/NI/bus_stops_ni.csv` | OpenDataNI, Translink bus stop list (current, not 2011; cp1252) | direct download | `SDG_northern_ireland.py`, `time_table/transxchange.py` |
| `data/stops/NI/train_stops_ni.csv` | OpenDataNI, Translink stations (Type `R` is rail; current, not 2011) | direct download | `SDG_northern_ireland.py` |
| `data/ni_timetable/raw/combined-ulsterbus-and-goldliner-txc-11th-nov-26.zip` | OpenDataNI, Translink Ulsterbus and Goldliner bus timetables (TransXChange 2.4 XML, windows-1252) | direct download | `time_table/transxchange.py` |
| `data/ni_timetable/raw/metro-and-glider-txc-11th-nov-26.zip` | OpenDataNI, Translink Metro and Glider bus timetables (TransXChange 2.4 XML, windows-1252) | direct download | `time_table/transxchange.py` |
| `data/ni_timetable/raw/nir-and-enterprise-10-sept-26.zip` | OpenDataNI, Translink NI Railways and Enterprise rail timetables (TransXChange 2.4 XML, windows-1252) | direct download | `time_table/transxchange.py` |

The 2011 boundary/lookup files restored from git history are the exact files the code
was written against. All four OA files have 181,408 output areas.

The three Translink zips are kept as downloaded. `time_table/transxchange.py` reads them from
`data/ni_timetable/raw/` and extracts the XML to `data/ni_timetable/xml/` if that folder is empty.
The bus zips are dated 12 November 2026 and run to 30 June 2027. The rail zip is dated 10 September
2026; its services run 10 September to 13 December 2026. See
[Northern Ireland timetables: licence and attribution](#northern-ireland-timetables-licence-and-attribution).

## Manual

These need a login, or have no stable direct link. Paths are where the code expects them.

| Path | Source | Notes |
|---|---|---|
| `data/england_train_timetable/RJTTF*MSN.txt`, `data/england_train_timetable/RJTTF*MCA.txt` | Rail Delivery Group timetable (CIF), product "Timetable - Full Refresh - Weekly", from the Rail Data Marketplace, <https://raildata.org.uk/> | Free account; approval takes 1 to 2 working days. Release RJTTF045 (generated 8 December 2026). Set `train_msn_filename` / `train_mca_filename` in config to the names of the files you download. data.atoc.org and opendata.nationalrail.co.uk are closed. Licence terms below. |
| `data/england_train_timetable/station_locations.csv` | NaPTAN rail XML (ATCO area 910, <https://naptan.api.dft.gov.uk/v1/access-nodes?atcoAreaCodes=910&dataFormat=xml>) for the CRS codes, plus the NaPTAN stops CSV `data/stops/stops_<date>.csv` for coordinates | Columns `station_code, latitude, longitude`; `station_code` is the 3-letter CRS (the train pipeline joins it to the MSN `crs_code`). Built by `python scripts/fetch_data.py --only stations`. |
| `data/KS101SC.csv` | Scotland's Census 2011, KS101SC (usual resident population), OA level | Download `Output Area std.zip` from <https://www.scotlandscensus.gov.uk/documents/2011-census-table-data-output-area-2011/> ("Download standard data files"), then save the KS101SC table from the zip to this path. Read with `skiprows: 4`, `skipfooter: 4`. |
| `data/QS103_scotland_age.csv` | Scotland's Census 2011, QS103SC (age by single year), OA level | Same zip as KS101SC. Read with `skiprows: 4`, `skipfooter: 4`. |
| `data/disability_status/QS303_scotland.csv` | Scotland's Census 2011, QS303SC (long-term health problem or disability), OA level | Same zip as KS101SC. Read with `skiprows: 4`, `skipfooter: 4`. |
| `data/urban_rural/scotland/oa2011_urban_rural_2013_2014.csv` | Scottish Government Urban Rural Classification 2013–2014, OA 2011 lookup | NRS web archive: <https://webarchive.nrscotland.gov.uk/20241128123015/https://www.nrscotland.gov.uk/statistics-and-data/geography/our-products/census-datasets/2011-census/2011-indexes> (open in a browser; a Cloudflare check blocks scripts). Take `OA2011_to_UrbRur1314.xlsx` and save it as CSV, renaming `OutputArea2011Code` to `OA2011` and `UrbanRural6Fold2013_14Code` to `UR6_2013_2014`. These are the only two columns the code reads. |
| `data/pop_weighted_centroids/scotland/2011/OutputArea2011_PWC.shp` | National Records of Scotland, 2011 OA population weighted centroids | NRS web archive: <https://webarchive.nrscotland.gov.uk/20241128123015/https://www.nrscotland.gov.uk/statistics-and-data/geography/our-products/census-datasets/2011-census/2011-boundaries> (open in a browser; a Cloudflare check blocks scripts). |
| `data/oa_la_mapping/scotland/2011/indexes/OA_TO_HIGHER_AREAS.csv` and `data/oa_la_mapping/scotland/2011/indexes/COUNCIL AREA 2011 LOOKUP.csv` | NRS 2011 Census Indexes: OA to council area (2011 codes), and council area names | NRS web archive: <https://webarchive.nrscotland.gov.uk/20241128123015/https://www.nrscotland.gov.uk/statistics-and-data/geography/our-products/census-datasets/2011-census/2011-indexes>, "2011 Census Indexes – CSV files" (open in a browser; a Cloudflare check blocks scripts). Save the zip to `data/oa_la_mapping/scotland/2011/` and unzip it into `indexes/`. Both files are latin-1 (`ISO-8859-1`). Used by `SDG_scotland.py` (`--oa-la`, `--council-names`). |
| `data/population_estimates/scotland/nrs-mye-time-series.xlsx` (sheet `Table 1`) | NRS Mid-Year Population Estimates time series workbook, published 14 July 2026. Table 1, Year 2011, Persons | <https://www.nrscotland.gov.uk/media/kmepnkhq/mid-year-population-estimates-time-series-data.xlsx> (direct download). Mid-2011 to mid-2021 are the figures revised after Census 2022. Config `sc_mid2011` reads it with `skiprows: 4`. Used by `SDG_scotland.py`. |

## Rail timetable: licence and attribution

The rail timetable is licensed through the Rail Data Marketplace. The terms are:

- **Research and analysis use only.**
- **No redistribution.** Raw timetable files must not be redistributed. Only registered Rail Data
  Marketplace users may hold them. Do not commit them to the repository or back them up outside the
  UK and Europe.
- **Use within the UK and Europe only.**
- **Attribution.** Credit the Rail Delivery Group as the source, with this line:
  "Contains timetable data from the Rail Delivery Group (Rail Data Marketplace)."
- **No endorsement.** Do not imply that the Rail Delivery Group endorses the results.
- **Not misleading.** Outputs must not be presented in a misleading way.
- **Report defects.** Report any data defects to the publisher.

Get the full terms from the Rail Data Marketplace before you use the data. Any published output that
uses the timetable must carry the attribution line above.

## Northern Ireland timetables: licence and attribution

Translink's bus and rail timetables for Northern Ireland are published on OpenDataNI under the
[Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
The licence allows the data to be copied, adapted and used, including commercially, with attribution.

- **Attribution.** Credit the source with this line:
  "Contains public sector information licensed under the Open Government Licence v3.0. Timetable data from Translink, published on OpenDataNI."

The Translink files are not subject to the Rail Data Marketplace terms above. Those apply only to the
Great Britain rail timetable.

## Scotland: licence and attribution

The NRS 2011 Census Indexes and the NRS Mid-Year Population Estimates time series are published
under the [Open Government Licence v3.0](https://www.nationalarchives.gov.uk/doc/open-government-licence/version/3/).
The licence allows the data to be copied, adapted and used, including commercially, with attribution.

- **Attribution.** Credit the source with this line:
  "Contains public sector information licensed under the Open Government Licence v3.0. Source: National Records of Scotland."

## Not inputs (regenerated by the pipeline)

`data/eng_wales_preprocessed/*`, `data/england_*_timetable/*highly_serviced_stops*`,
`data/whole_nation_<year>.feather`, `data/population_estimates/<year>/pop_estimate_*`,
`data/data_output/*`. These were also in the bucket; run the pre-processing and
timetable scripts to rebuild them. The population estimate workbook is built by
`pop_estimates_pre_process.py`; see the "Population estimates (2011)" section of
`docs/for_developers.md`. The England & Wales outputs are written by `eng_wales_pre_process.py`; see "England & Wales pre-processing" in the same file.
