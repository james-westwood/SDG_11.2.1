"""Tiny synthetic inputs for src/pre_processing/eng_wales_pre_process.py (TASK-04).

``write_inputs(data_dir)`` writes, in the layout of the real ``data/`` folder:

* LA_shp/2011/LAD_Dec_2011_EW_BGC.shp  (LAD11CD, LAD11NM, geometry; 3 E/W LADs, plus one
  Scottish LAD with no OAs that the E/W filter must drop)
* oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv (OA11CD, ..., LAD11CD, LAD11NM, ...)
* Output_Areas__December_2011__Boundaries_EW_BGC.csv (OBJECTID, OA11CD, LAD11CD, ...)
* population_estimates/2011/pop_estimate_2011.xlsx (TASK-03 layout)
* pop_weighted_centroids/2011/*.shp (OBJECTID, OA11CD, geometry; EPSG:27700)
* disability_status/nomis_QS303.csv (5 preamble lines, blank line, header, rows, footer)
* RUC11_OA11_EW.csv

4 OAs in 2 LADs plus a third LAD (3 LADs overall): see OAS. The lookup CSV spells the name
of E06000002 as " MIDDLESBROUGH " (case and padding differ from the shapefile's
"Middlesbrough"); a join on names must not drop that OA.
"""
from pathlib import Path

import geopandas as gpd
import openpyxl
import pandas as pd
import yaml
from shapely.geometry import Point, box

AGES = [str(a) for a in range(90)] + ["90+"]

# oa, lad code, canonical lad name, lookup-csv lad name, RUC11CD, expected urb_rur_class,
# centroid (x, y), disability (lot, little, not limited)
OAS = [
    dict(oa="E00000001", lad="E06000001", lad_nm="Hartlepool", lookup_nm="Hartlepool",
         ruc="A1", urb="urban", xy=(447000.5, 531000.25), dis=(18, 18, 158)),
    dict(oa="E00000002", lad="E06000001", lad_nm="Hartlepool", lookup_nm="Hartlepool",
         ruc="D1", urb="rural", xy=(448100.0, 532200.75), dis=(7, 25, 218)),
    dict(oa="E00000003", lad="E06000002", lad_nm="Middlesbrough", lookup_nm=" MIDDLESBROUGH ",
         ruc="C2", urb="urban", xy=(450300.5, 520400.5), dis=(10, 20, 337)),
    dict(oa="W00000001", lad="W06000001", lad_nm="Isle of Anglesey", lookup_nm="Isle of Anglesey",
         ruc="E1", urb="rural", xy=(240000.0, 380000.0), dis=(0, 3, 90)),
]
EXTRA_LAD = ("S12000033", "Aberdeen City")  # in the shapefile, no OAs


def male(i: int, age: str) -> int:
    a = 90 if age == "90+" else int(age)
    return (i + 1) + a % 3


def female(i: int, age: str) -> int:
    a = 90 if age == "90+" else int(age)
    return 2 * (i + 1) + a % 2


def person(i: int, age: str) -> int:
    return male(i, age) + female(i, age)


def load_config() -> dict:
    root = Path(__file__).resolve().parents[2]
    with open(root / "config.yaml", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _write_pop(path: Path) -> None:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for name, fn in (("Persons", person), ("Males", male), ("Females", female)):
        ws = wb.create_sheet(f"Mid-2011 {name}")
        for _ in range(4):
            ws.append([])
        ws.append(["OA11CD", "All Ages"] + AGES)
        # reversed order on purpose: the join must be by OA11CD, not by position
        for i in reversed(range(len(OAS))):
            vals = [fn(i, a) for a in AGES]
            ws.append([OAS[i]["oa"], sum(vals)] + vals)
    wb.save(path)


def write_inputs(data_dir) -> Path:
    d = Path(data_dir)
    for sub in ("LA_shp/2011", "oa_la_mapping/2011", "population_estimates/2011",
                "pop_weighted_centroids/2011", "disability_status"):
        (d / sub).mkdir(parents=True, exist_ok=True)

    lads = [("E06000001", "Hartlepool"), ("E06000002", "Middlesbrough"),
            ("W06000001", "Isle of Anglesey"), EXTRA_LAD]
    gpd.GeoDataFrame(
        {"LAD11CD": [c for c, _ in lads], "LAD11NM": [n for _, n in lads]},
        geometry=[box(100000 * k, 0, 100000 * k + 90000, 90000) for k in range(len(lads))],
        crs="EPSG:27700").to_file(d / "LA_shp/2011/LAD_Dec_2011_EW_BGC.shp")

    pd.DataFrame({"OA11CD": [o["oa"] for o in OAS], "LSOA11CD": "X", "LSOA11NM": "X",
                  "MSOA11CD": "X", "MSOA11NM": "X",
                  "LAD11CD": [o["lad"] for o in OAS],
                  "LAD11NM": [o["lookup_nm"] for o in OAS],
                  "LAD11NMW": ""}
                 ).to_csv(d / "oa_la_mapping/2011/OA11_LSOA11_MSOA11_LAD11_EW_LU.csv", index=False)

    pd.DataFrame({"OBJECTID": range(1, 5), "OA11CD": [o["oa"] for o in OAS],
                  "LAD11CD": [o["lad"] for o in OAS], "Shape__Area": 1.0,
                  "Shape__Length": 1.0}
                 ).to_csv(d / "Output_Areas__December_2011__Boundaries_EW_BGC.csv",
                          index=False, encoding="utf-8-sig")

    _write_pop(d / "population_estimates/2011/pop_estimate_2011.xlsx")

    gpd.GeoDataFrame({"OBJECTID": range(1, 5), "OA11CD": [o["oa"] for o in reversed(OAS)]},
                     geometry=[Point(*o["xy"]) for o in reversed(OAS)], crs="EPSG:27700"
                     ).to_file(d / "pop_weighted_centroids/2011/"
                               "Output_Areas__December_2011__Population_Weighted_Centroids.shp")

    q = d / "disability_status/nomis_QS303.csv"
    lines = ['"QS303UK - Long-term health problem or disability"',
             '"ONS Crown Copyright Reserved [from Nomis on 12 February 2021]"',
             '"Population :","All usual residents"', '"Units      :","Persons"',
             '"Date       :","2011"', "",
             '"2011 output area","mnemonic","All categories: Long-term health problem or disability",'
             '"Day-to-day activities limited a lot","Day-to-day activities limited a little",'
             '"Day-to-day activities not limited"', ""]
    for o in OAS:
        lot, little, none = o["dis"]
        lines.append(f'"{o["oa"]}","{o["oa"]}",{lot + little + none},{lot},{little},{none}')
    lines += ['"",""', '"","Footer text, some counts will"', '"",""']
    q.write_text("\n".join(lines) + "\n", encoding="utf-8")

    pd.DataFrame({"OA11CD": [o["oa"] for o in OAS], "RUC11CD": [o["ruc"] for o in OAS],
                  "RUC11": "x", "BOUND_CHGIND": "U", "ASSIGN_CHGIND": "NA",
                  "ASSIGN_CHREASON": "NA"}).to_csv(d / "RUC11_OA11_EW.csv", index=False)
    return d
