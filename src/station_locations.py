"""Build station_locations.csv (station_code = CRS, latitude, longitude) for the train pipeline.

NaPTAN rail stops (StopType RLY) carry only a TIPLOC in their ATCOCode; the CRS code comes from
the NaPTAN XML for ATCO area 910 (see ``parse_rail_refs``), and the coordinates from the NaPTAN
stops CSV.
"""
import xml.etree.ElementTree as ET

import pandas as pd

OUTPUT_COLUMNS = ["station_code", "latitude", "longitude"]
NAPTAN_NS = "{http://www.naptan.org.uk/}"
LAT_RANGE = (49.8, 60.9)
LON_RANGE = (-8.7, 1.8)


def build_station_locations(stops_df: pd.DataFrame, rail_refs_df: pd.DataFrame) -> pd.DataFrame:
    """Join RLY stops to their CRS codes; one GB-located row per CRS, sorted by CRS.

    Active rows are preferred (lowest ATCOCode); a CRS with only inactive rows still gets the
    lowest-ATCOCode inactive one.
    """
    for col in ("Latitude", "Longitude"):
        if col not in stops_df.columns:
            raise ValueError(f"stops_df has no {col} column")
    stops = stops_df[stops_df["StopType"] == "RLY"]
    stops = stops[["ATCOCode", "Status", "Latitude", "Longitude"]].copy()
    stops["inactive"] = stops["Status"] != "active"
    stops["Latitude"] = pd.to_numeric(stops["Latitude"], errors="coerce")
    stops["Longitude"] = pd.to_numeric(stops["Longitude"], errors="coerce")
    stops = stops[stops["Latitude"].between(*LAT_RANGE) & stops["Longitude"].between(*LON_RANGE)]

    refs = rail_refs_df[["AtcoCode", "CrsCode"]].copy()
    refs["CrsCode"] = refs["CrsCode"].fillna("").astype(str).str.strip().str.upper()
    refs = refs[refs["CrsCode"] != ""]

    merged = stops.merge(refs, left_on="ATCOCode", right_on="AtcoCode")
    merged = (merged.sort_values(["CrsCode", "inactive", "ATCOCode"])
              .drop_duplicates("CrsCode", keep="first"))
    out = merged.rename(columns={"CrsCode": "station_code", "Latitude": "latitude",
                                 "Longitude": "longitude"})[OUTPUT_COLUMNS]
    return out.reset_index(drop=True)


def parse_rail_refs(xml_path) -> pd.DataFrame:
    """Stream the NaPTAN 910 XML into rows of AtcoCode, TiplocCode, CrsCode.

    StopPoints without a non-empty CrsRef give no row.
    """
    rows = []
    root = None
    with open(xml_path, "rb") as f:
        for event, el in ET.iterparse(f, events=("start", "end")):
            if root is None:
                root = el
            if event == "start":
                continue
            if el.tag != f"{NAPTAN_NS}StopPoint":
                continue
            ref = el.find(f"{NAPTAN_NS}StopClassification/{NAPTAN_NS}OffStreet/"
                          f"{NAPTAN_NS}Rail/{NAPTAN_NS}AnnotatedRailRef")
            if ref is not None:
                crs = (ref.findtext(f"{NAPTAN_NS}CrsRef") or "").strip()
                if crs:
                    rows.append([(el.findtext(f"{NAPTAN_NS}AtcoCode") or "").strip(),
                                 (ref.findtext(f"{NAPTAN_NS}TiplocRef") or "").strip(), crs])
            el.clear()
            root.clear()  # drop processed StopPoints so memory stays flat
    return pd.DataFrame(rows, columns=["AtcoCode", "TiplocCode", "CrsCode"])
