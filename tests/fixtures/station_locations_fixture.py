"""Tiny synthetic NaPTAN extracts for tests/test_station_locations.py.

Shapes copied from real NaPTAN (checked once on data/stops, 2026-12-10): rail stations
are StopType RLY with ATCOCode '9100' + TIPLOC (no CRS, NaptanCode empty); entrances are
RSE with '0100...' codes; RPL are rail platforms (e.g. 9100ZZTYALS1). The CRS lives only
in the NaPTAN 910 XML (AnnotatedRailRef/CrsRef), parsed by parse_rail_refs into a frame with
AtcoCode, TiplocCode, CrsCode (the builder only uses AtcoCode and CrsCode).
All coordinates here are invented but plausible.
"""
import numpy as np
import pandas as pd

STOPS_COLUMNS = ["ATCOCode", "CommonName", "StopType", "Status", "Latitude", "Longitude",
                 "Easting", "Northing"]
REFS_COLUMNS = ["AtcoCode", "TiplocCode", "CrsCode", "StationName"]

_STOPS = [
    # ATCOCode, name, type, status, lat, lon
    ("9100ABRGVNY", "Abergavenny Rail Station", "RLY", "active", 51.8168, -3.0033),
    ("9100CRDFCEN", "Cardiff Central Rail Station", "RLY", "active", 51.4757, -3.1790),
    # entrance to Cardiff Central: must not be used, even though refs map it to CDF
    ("0100CRDFCEN0", "Cardiff Central Rail Station", "RSE", "active", 51.4760, -3.1800),
    # Kings Cross: an inactive row sorting BEFORE the active one must not win
    ("9100KGXOLD", "Kings Cross old", "RLY", "inactive", 51.5000, -0.1000),
    ("9100KNGX", "London Kings Cross Rail Station", "RLY", "active", 51.5309, -0.1233),
    # Two active rows, one CRS (WAT): lowest ATCOCode (WATRLMN) wins
    ("9100WATRLOO", "London Waterloo Rail Station", "RLY", "active", 51.5036, -0.1143),
    ("9100WATRLMN", "London Waterloo Main", "RLY", "active", 51.5033, -0.1145),
    ("9100EDINBUR", "Edinburgh Rail Station", "RLY", "active", 55.9520, -3.1895),
    ("9100OLDSTN", "Closed Station", "RLY", "inactive", 52.0000, -1.0000),
    # inactive-only CRS with two rows: lowest ATCOCode (CLSDAA) wins
    ("9100CLSDBB", "Closed two B", "RLY", "inactive", 52.2000, -1.2000),
    ("9100CLSDAA", "Closed two A", "RLY", "inactive", 52.1000, -1.1000),
    ("9100NOCOORD", "No coordinates", "RLY", "active", np.nan, np.nan),
    ("9100NOREF", "No rail reference", "RLY", "active", 52.5000, -1.5000),
    ("9100NOCRS", "Blank CRS", "RLY", "active", 52.6000, -1.6000),
    ("9100OFFGB", "Null island", "RLY", "active", 0.0, 0.0),
    ("9100LOWER", "Lower-case CRS", "RLY", "active", 53.0000, -2.0000),
    ("9100ZZTYALS1", "Platform", "RPL", "active", 52.9000, -1.9000),
    ("010000150", "Bus stop", "BCT", "active", 51.4484, -2.5777),
]
_REFS = [
    # AtcoCode, tiploc, crs, name
    ("9100ABRGVNY", "ABRGVNY", "AGV", "Abergavenny"),
    ("9100CRDFCEN", "CRDFCEN", "CDF", "Cardiff Central"),
    ("0100CRDFCEN0", "CRDFCEN", "CDF", "Cardiff Central"),
    ("9100KGXOLD", "KGXOLD", "KGX", "Kings Cross"),
    ("9100KNGX", "KNGX", "KGX", "Kings Cross"),
    ("9100WATRLOO", "WATRLOO", "WAT", "Waterloo"),
    ("9100WATRLMN", "WATRLMN", "WAT", "Waterloo"),
    ("9100EDINBUR", "EDINBUR", "EDB", "Edinburgh"),
    ("9100OLDSTN", "OLDSTN", "OLD", "Closed"),
    ("9100CLSDBB", "CLSDBB", "CLS", "Closed two"),
    ("9100CLSDAA", "CLSDAA", "CLS", "Closed two"),
    ("9100NOCOORD", "NOCOORD", "NCD", "No coords"),
    ("9100NOCRS", "NOCRS", np.nan, "Blank CRS"),
    ("9100OFFGB", "OFFGB", "OFF", "Null island"),
    ("9100LOWER", "LOWER", " lwr ", "Lower"),
    ("9100ZZTYALS1", "ZZTYALS1", "TYA", "Platform"),
]

# station_code -> (latitude, longitude) the builder must output
EXPECTED = {
    "AGV": (51.8168, -3.0033),
    "CDF": (51.4757, -3.1790),
    "EDB": (55.9520, -3.1895),
    "KGX": (51.5309, -0.1233),
    "LWR": (53.0000, -2.0000),
    "OLD": (52.0000, -1.0000),  # closed since 2011 but inactive-only: still output
    "CLS": (52.1000, -1.1000),  # inactive-only, two rows: lowest ATCOCode
    "WAT": (51.5033, -0.1145),
}


def stops_df() -> pd.DataFrame:
    df = pd.DataFrame(_STOPS, columns=["ATCOCode", "CommonName", "StopType", "Status",
                                       "Latitude", "Longitude"])
    df["Easting"] = 400000
    df["Northing"] = 300000
    return df[STOPS_COLUMNS]


def rail_refs_df() -> pd.DataFrame:
    df = pd.DataFrame(_REFS, columns=["AtcoCode", "TiplocCode", "CrsCode", "StationName"])
    return df[REFS_COLUMNS]
