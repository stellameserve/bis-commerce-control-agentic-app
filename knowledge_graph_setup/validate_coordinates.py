"""Check every coordinate in the workbook falls on land inside the country it claims.

Point-in-polygon against the same Living Atlas service load_to_enterprise.py
attaches country polygons from, so a pass here means a node draws inside the
polygon it is related to -- not offshore and not over a border.

Taiwan is absent from WOR_Country, so TWN points are tested against WOR_Admin
ISO_CODE 'CNTW', exactly as the loader splices it.

    python validate_coordinates.py

Exits non-zero and lists every offending point if anything fails.
"""

import json
import sys
from pathlib import Path

import requests
from openpyxl import load_workbook

WORKBOOK = Path(__file__).parent / "semiconductor_bis_knowledge_graph.xlsx"

COUNTRY_LAYER = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/"
                 "services/WOR_Boundaries_2024/FeatureServer/1")
ADMIN_LAYER = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/"
               "services/WOR_Boundaries_2024/FeatureServer/2")

COMPANY_SHEETS = ["Foundry", "IDM", "FablessCompany", "OSAT",
                  "EquipmentSupplier", "MaterialsSupplier"]

session = requests.Session()
_cache = {}


def _query(layer, lat, lon, out_field):
    params = {
        "f": "json",
        "where": "1=1",
        "geometry": json.dumps({"x": lon, "y": lat,
                                "spatialReference": {"wkid": 4326}}),
        "geometryType": "esriGeometryPoint",
        "inSR": 4326,
        "spatialRel": "esriSpatialRelIntersects",
        "outFields": out_field,
        "returnGeometry": "false",
    }
    resp = session.post(layer + "/query", data=params, timeout=60)
    resp.raise_for_status()
    payload = resp.json()
    if "error" in payload:
        raise RuntimeError(payload["error"])
    return [f["attributes"].get(out_field) for f in payload.get("features", [])]


def hits_at(lat, lon):
    """(country ISO3 codes, admin ISO codes) whose polygon contains the point."""
    key = (round(lat, 5), round(lon, 5))
    if key not in _cache:
        _cache[key] = (_query(COUNTRY_LAYER, lat, lon, "ISO_3DIGIT"),
                       _query(ADMIN_LAYER, lat, lon, "ISO_CODE"))
    return _cache[key]


def collect(wb):
    """(sheet, entity id, name, expected ISO3, lat, lon) for every located row."""
    points = []

    for row in _rows(wb, "Country"):
        points.append(("Country", row["entity_id"], row["name"], row["iso3"],
                       row["latitude_y"], row["longitude_x"]))
    for row in _rows(wb, "Cluster"):
        points.append(("Cluster", row["entity_id"], row["name"], row["iso3"],
                       row["latitude_y"], row["longitude_x"]))
    for row in _rows(wb, "LogisticsNode"):
        points.append(("LogisticsNode", row["entity_id"], row["name"], row["iso3"],
                       row["latitude_y"], row["longitude_x"]))
    for row in _rows(wb, "Site"):
        points.append(("Site", row["entity_id"], row["name"],
                       row["country_id"][4:], row["latitude_y"], row["longitude_x"]))
    for sheet in COMPANY_SHEETS:
        for row in _rows(wb, sheet):
            points.append((sheet, row["entity_id"], row["name"],
                           row["hq_country_id"][4:],
                           row["latitude_y"], row["longitude_x"]))
    return points


def _rows(wb, sheet):
    values = list(wb[sheet].iter_rows(values_only=True))
    headers = [h for h in values[0] if h is not None]
    return [dict(zip(headers, r)) for r in values[1:] if r[0] is not None]


def cluster_country(wb):
    return {r["entity_id"]: r["country_id"] for r in _rows(wb, "Cluster")}


def main():
    wb = load_workbook(WORKBOOK, data_only=True)

    # A site must agree with its own cluster about which country it is in.
    clusters = cluster_country(wb)
    mismatched = [(s["entity_id"], s["cluster_id"], s["country_id"])
                  for s in _rows(wb, "Site")
                  if clusters[s["cluster_id"]] != s["country_id"]]

    points = collect(wb)
    print(f"Checking {len(points)} coordinates against WOR_Boundaries_2024 ...")

    failures = []
    for sheet, eid, name, iso3, lat, lon in points:
        countries, admins = hits_at(lat, lon)
        if iso3 == "TWN":
            ok = "CNTW" in admins
        else:
            ok = iso3 in countries
        if not ok:
            found = countries or admins or ["open water"]
            failures.append((sheet, eid, name, iso3, lat, lon, ", ".join(map(str, found))))

    for sheet, eid, name, iso3, lat, lon, found in failures:
        print(f"  FAIL {sheet:<16} {eid:<10} {name[:44]:<44} "
              f"declared {iso3} at {lat},{lon} -> {found}")
    for eid, cid, country in mismatched:
        print(f"  FAIL Site {eid} sits in {country} but its cluster {cid} does not")

    if failures or mismatched:
        print(f"\n{len(failures) + len(mismatched)} coordinate(s) wrong.")
        return 1
    print("\nAll coordinates land inside the country they are related to.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
