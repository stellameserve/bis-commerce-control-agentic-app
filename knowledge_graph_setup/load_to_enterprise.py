"""Create a hosted ArcGIS Knowledge Graph in Enterprise and load the workbook.

Usage:
    python load_to_enterprise.py --portal https://your.portal.com/portal --user youruser

You are prompted for your password directly in the terminal. Alternatively use a
stored profile:  --profile myprofile   (see arcgis.gis.GIS profile docs)

What it does, in order:
    1. Connects to your Enterprise portal.
    2. Creates a KnowledgeGraph service.
    3. Builds the data model: 13 entity types, 10 relationship types.
    4. Loads every entity and relationship from the workbook.
    5. Attaches real country polygons from the Living Atlas World Country Boundary
       service, splicing Taiwan and erasing it from China.
    6. Runs the nine QueryLibrary questions as a smoke test.

Entity IDs are deterministic uuid5 values derived from the coded IDs in the
workbook, so relationships resolve without a round trip and re-runs are stable.
"""

import argparse
import getpass
import json
import sys
import uuid
from pathlib import Path

import requests
from openpyxl import load_workbook

from arcgis.gis import GIS
from arcgis.graph import KnowledgeGraph

WORKBOOK = Path(__file__).parent / "semiconductor_bis_knowledge_graph.xlsx"

# Stable namespace so a given coded ID always maps to the same UUID.
NS = uuid.UUID("6f2a1d54-0c3b-4e97-9a11-2b7c8d4e5f60")

COUNTRY_LAYER = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/"
                 "services/WOR_Boundaries_2024/FeatureServer/1")
ADMIN_LAYER = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/"
               "services/WOR_Boundaries_2024/FeatureServer/2")

STR = "esriFieldTypeString"
INT = "esriFieldTypeInteger"
BIG = "esriFieldTypeBigInteger"
DBL = "esriFieldTypeDouble"
SML = "esriFieldTypeSmallInteger"
GEO = "esriFieldTypeGeometry"

# Column name -> field type. Anything unlisted defaults to string.
FIELD_TYPES = {
    "latitude_y": DBL, "longitude_x": DBL,
    "process_node_nm": INT, "wafer_size_mm": INT,
    "monthly_wafer_starts_300mm_equiv": BIG,
    "is_leading_edge": SML, "is_cross_border": SML,
    "commissioned_year": INT, "founded_year": INT,
    "tier": INT, "quantity": BIG,
}

# sheet -> (entity type name, geometry type or None)
ENTITY_SHEETS = [
    ("Country", "Country", "esriGeometryPolygon"),
    ("Cluster", "Cluster", "esriGeometryPoint"),
    ("Foundry", "Foundry", None),
    ("IDM", "IDM", None),
    ("FablessCompany", "FablessCompany", None),
    ("OSAT", "OSAT", None),
    ("EquipmentSupplier", "EquipmentSupplier", None),
    ("MaterialsSupplier", "MaterialsSupplier", None),
    ("Site", "Site", "esriGeometryPoint"),
    ("Product", "Product", None),
    ("ExportControlClassification", "ExportControlClassification", None),
    ("PolicyDesignation", "PolicyDesignation", None),
    ("LogisticsNode", "LogisticsNode", "esriGeometryPoint"),
]

REL_TYPES = [
    ("OPERATES", [("Foundry", "Site"), ("IDM", "Site"), ("FablessCompany", "Site"),
                  ("OSAT", "Site"), ("EquipmentSupplier", "Site"),
                  ("MaterialsSupplier", "Site")]),
    ("LOCATED_IN", [("Site", "Cluster"), ("Cluster", "Country")]),
    ("PRODUCES", [("Site", "Product")]),
    ("REQUIRES", [("Site", "Product")]),
    ("CUSTOMER_OF", [("FablessCompany", "Foundry")]),
    ("OUTSOURCES_TO", [("Foundry", "OSAT"), ("IDM", "OSAT")]),
    ("CLASSIFIED_AS", [("Product", "ExportControlClassification")]),
    ("DESIGNATED_AS", [("Country", "PolicyDesignation")]),
    ("SHIPS_TO", [("Site", "Site")]),
    ("SHIPS_VIA", [("Site", "LogisticsNode")]),
]

# Properties unique to SHIPS_TO. Relationship types are non-spatial in ArcGIS
# Knowledge, so the flow is drawn from its two Site endpoints.
SHIPMENT_PROPS = {
    "shipment_id": STR, "product_id": STR, "month": STR, "quantity": BIG,
    "quantity_unit": STR, "transport_mode": STR, "transit_node_id": STR,
    "is_cross_border": SML, "valid_from": STR, "data_status": STR,
}

BATCH = 400


def eid(coded_id):
    return str(uuid.uuid5(NS, coded_id))


def read_sheet(wb, name):
    ws = wb[name]
    rows = list(ws.iter_rows(values_only=True))
    headers = [h for h in rows[0] if h is not None]
    return headers, [dict(zip(headers, r)) for r in rows[1:] if r[0] is not None]


def coerce(value, ftype):
    if value is None or value == "":
        return None
    if ftype in (INT, BIG, SML):
        if isinstance(value, bool):
            return 1 if value else 0
        return int(value)
    if ftype == DBL:
        return float(value)
    return str(value)


# --------------------------------------------------------------------------
# Living Atlas country geometry
# --------------------------------------------------------------------------
def _query_rings(url, where, timeout=180):
    params = {"where": where, "outFields": "OBJECTID", "returnGeometry": "true",
              "outSR": 4326, "f": "json"}
    r = requests.get(url, params=params, timeout=timeout)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise RuntimeError(data["error"])
    return data


def _drop_small_rings(rings, min_deg):
    """Drop islands whose bounding box is smaller than min_deg on both axes.

    Country outlines carry thousands of sub-kilometre islets that bloat the
    payload without being visible at any scale this demo uses. The largest
    ring is always kept.
    """
    def extent(ring):
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return max(xs) - min(xs), max(ys) - min(ys)

    kept = [r for r in rings if max(extent(r)) >= min_deg]
    if not kept and rings:
        kept = [max(rings, key=lambda r: max(extent(r)))]
    return kept


def fetch_country_polygons(iso3_list, generalize_deg=0.05, min_part_deg=0.25,
                           verbose=True):
    """Return {iso3: polygon JSON}.

    Dissolves the layer's LAND_TYPE multiparts, splices Taiwan in from
    WOR_Admin, and erases Taiwan from China with a true geometric difference.
    """
    import arcpy

    wanted = [i for i in iso3_list if i != "TWN"]
    where = "ISO_3DIGIT IN ({})".format(",".join(f"'{i}'" for i in wanted))
    params = {"where": where, "outFields": "ISO_3DIGIT", "returnGeometry": "true",
              "outSR": 4326, "f": "json"}
    r = requests.get(f"{COUNTRY_LAYER}/query", params=params, timeout=300)
    r.raise_for_status()
    data = r.json()
    if "error" in data:
        raise RuntimeError(data["error"])

    # Concatenating rings across rows dissolves the multiparts: they are
    # disjoint land masses of the same country.
    merged = {}
    for f in data["features"]:
        iso = f["attributes"]["ISO_3DIGIT"]
        merged.setdefault(iso, []).extend(f["geometry"].get("rings", []))

    shapes = {iso: arcpy.AsShape({"rings": rings,
                                  "spatialReference": {"wkid": 4326}}, True)
              for iso, rings in merged.items() if rings}

    if "TWN" in iso3_list:
        tw = _query_rings(f"{ADMIN_LAYER}/query", "ISO_CODE = 'CNTW'")
        trings = []
        for f in tw.get("features", []):
            trings.extend(f["geometry"].get("rings", []))
        if trings:
            tw_shape = arcpy.AsShape({"rings": trings,
                                      "spatialReference": {"wkid": 4326}}, True)
            shapes["TWN"] = tw_shape
            if "CHN" in shapes:
                before = shapes["CHN"].getArea("GEODESIC", "SQUAREKILOMETERS")
                shapes["CHN"] = shapes["CHN"].difference(tw_shape)
                after = shapes["CHN"].getArea("GEODESIC", "SQUAREKILOMETERS")
                if verbose:
                    print(f"  Erased Taiwan from CHN: {before:,.0f} -> "
                          f"{after:,.0f} sq km "
                          f"(removed {before - after:,.0f}).")
        elif verbose:
            print("  WARNING: Taiwan not found in WOR_Admin; TWN will have no geometry.")

    out = {}
    for iso, shape in shapes.items():
        if generalize_deg:
            shape = shape.generalize(generalize_deg)
        geom = json.loads(shape.JSON)
        if min_part_deg:
            geom["rings"] = _drop_small_rings(geom["rings"], min_part_deg)
        out[iso] = geom

    if verbose:
        rings_total = sum(len(p["rings"]) for p in out.values())
        size_mb = sum(len(json.dumps(p)) for p in out.values()) / 1024 / 1024
        print(f"  Dissolved {len(data['features'])} rows into {len(out)} countries "
              f"({rings_total:,} rings, {size_mb:.2f} MB after generalizing at "
              f"{generalize_deg} deg and dropping parts under {min_part_deg} deg).")

    return out


# --------------------------------------------------------------------------
def build_data_model(kg, wb):
    entity_types, prop_specs = [], {}

    for sheet, type_name, geom in ENTITY_SHEETS:
        headers, _ = read_sheet(wb, sheet)
        props = []
        for h in headers:
            # entity_id must be declared, not skipped: Q10 and Q11 filter on it.
            props.append({"name": h, "alias": h.replace("_", " ").title(),
                          "fieldType": FIELD_TYPES.get(h, STR), "nullable": True,
                          "editable": True, "visible": True})
        if geom:
            props.append({"name": "shape", "alias": "Shape", "fieldType": GEO,
                          "geometryType": geom, "nullable": True,
                          "editable": True, "visible": True})
        entity_types.append({"name": type_name, "alias": type_name,
                             "role": "esriGraphNamedObjectRegular",
                             "strict": False, "properties": props})
        prop_specs[type_name] = {p["name"]: p["fieldType"] for p in props}

    rel_props = [
        {"name": "relationship_id", "alias": "Relationship Id", "fieldType": STR},
        {"name": "quantity", "alias": "Quantity", "fieldType": BIG},
        {"name": "quantity_unit", "alias": "Quantity Unit", "fieldType": STR},
        {"name": "valid_from", "alias": "Valid From", "fieldType": STR},
        {"name": "valid_to", "alias": "Valid To", "fieldType": STR},
        {"name": "data_status", "alias": "Data Status", "fieldType": STR},
        {"name": "notes", "alias": "Notes", "fieldType": STR},
    ]
    for p in rel_props:
        p.update({"nullable": True, "editable": True, "visible": True})

    relationship_types = []
    for name, ends in REL_TYPES:
        props = list(rel_props)
        if name == "SHIPS_TO":
            existing = {p["name"] for p in props}
            props += [{"name": k, "alias": k.replace("_", " ").title(), "fieldType": v,
                       "nullable": True, "editable": True, "visible": True}
                      for k, v in SHIPMENT_PROPS.items() if k not in existing]
        relationship_types.append(
            {"name": name, "alias": name, "role": "esriGraphNamedObjectRegular",
             "strict": False, "properties": props,
             "observed_end_points": [{"originEntityType": o, "destinationEntityType": d}
                                     for o, d in ends]})

    print("Creating data model "
          f"({len(entity_types)} entity types, {len(relationship_types)} relationship types)...")
    kg.named_object_type_adds(entity_types=entity_types,
                              relationship_types=relationship_types)
    return prop_specs


def load_entities(kg, wb, prop_specs, polygons):
    total = 0
    for sheet, type_name, geom in ENTITY_SHEETS:
        _, rows = read_sheet(wb, sheet)
        adds = []
        for row in rows:
            coded = row["entity_id"]
            props = {}
            for k, v in row.items():
                if k == "entity_id":
                    continue
                val = coerce(v, prop_specs[type_name].get(k, STR))
                if val is not None:
                    props[k] = val
            props["entity_id"] = coded
            if geom == "esriGeometryPoint" and row.get("longitude_x") is not None:
                props["shape"] = {"x": float(row["longitude_x"]),
                                  "y": float(row["latitude_y"]),
                                  "spatialReference": {"wkid": 4326}}
            elif geom == "esriGeometryPolygon":
                poly = polygons.get(row.get("iso3"))
                if poly:
                    props["shape"] = poly
            adds.append({"_objectType": "entity", "typeName": type_name,
                         "id": eid(coded), "properties": props})

        for i in range(0, len(adds), BATCH):
            kg.apply_edits(adds=adds[i:i + BATCH])
        total += len(adds)
        print(f"  {type_name:<30} {len(adds):>5}")
    print(f"  {'TOTAL ENTITIES':<30} {total:>5}")


def load_relationships(kg, wb):
    _, rows = read_sheet(wb, "Relationships")
    adds = []
    for row in rows:
        props = {k: row.get(k) for k in
                 ("relationship_id", "quantity_unit", "valid_from",
                  "valid_to", "data_status", "notes")}
        props = {k: v for k, v in props.items() if v not in (None, "")}
        if row.get("quantity") is not None:
            props["quantity"] = int(row["quantity"])
        adds.append({
            "_objectType": "relationship",
            "typeName": row["relationship_type"],
            "id": eid(row["relationship_id"]),
            "originEntityId": eid(row["source_id"]),
            "destinationEntityId": eid(row["target_id"]),
            "properties": props,
        })
    for i in range(0, len(adds), BATCH):
        kg.apply_edits(adds=adds[i:i + BATCH])
        print(f"  relationships {min(i + BATCH, len(adds)):>5} / {len(adds)}")


def load_shipments(kg, wb):
    """Load the Shipment sheet as SHIPS_TO edges between two Site entities.

    Parallel edges are expected: a lane running six months is six rows.
    """
    _, rows = read_sheet(wb, "Shipment")
    adds = []
    for row in rows:
        props = {}
        for k, ftype in SHIPMENT_PROPS.items():
            val = coerce(row.get(k), ftype)
            if val is not None:
                props[k] = val
        adds.append({
            "_objectType": "relationship",
            "typeName": "SHIPS_TO",
            "id": eid(row["shipment_id"]),
            "originEntityId": eid(row["source_id"]),
            "destinationEntityId": eid(row["target_id"]),
            "properties": props,
        })
    for i in range(0, len(adds), BATCH):
        kg.apply_edits(adds=adds[i:i + BATCH])
        print(f"  SHIPS_TO      {min(i + BATCH, len(adds)):>5} / {len(adds)}")


def smoke_test(kg, wb):
    _, rows = read_sheet(wb, "QueryLibrary")
    print("\nSmoke test:")
    for row in rows:
        q = row["opencypher"]
        if "$" in q:
            print(f"  {row['query_id']}  SKIPPED (needs a parameter)")
            continue
        try:
            res = kg.query(q)
            print(f"  {row['query_id']}  {len(res):>4} rows   {row['question']}")
            if row["query_id"] == "Q4":
                for r in res[:6]:
                    print(f"        chokepoint: {r}")
        except Exception as exc:
            print(f"  {row['query_id']}  FAILED: {exc}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--portal", help="Enterprise portal URL, e.g. https://host/portal")
    ap.add_argument("--user")
    ap.add_argument("--profile", help="Use a stored GIS profile instead of user/password")
    ap.add_argument("--name", default="SemiconductorSupplyChainBIS",
                    help="Knowledge graph service name")
    ap.add_argument("--skip-geometry", action="store_true",
                    help="Skip fetching Living Atlas country polygons")
    ap.add_argument("--generalize", type=float, default=0.05,
                    help="Polygon generalization tolerance in degrees. "
                         "0 disables. Default 0.05 (~5 km).")
    ap.add_argument("--min-part", type=float, default=0.25,
                    help="Drop island parts smaller than this in degrees. "
                         "0 disables. Default 0.25 (~25 km).")
    args = ap.parse_args()

    if not WORKBOOK.exists():
        sys.exit(f"Workbook not found: {WORKBOOK}. Run build_workbook.py first.")

    if args.profile:
        gis = GIS(profile=args.profile)
    else:
        if not args.portal or not args.user:
            sys.exit("Provide --portal and --user, or --profile.")
        pwd = getpass.getpass(f"Password for {args.user}: ")
        gis = GIS(args.portal, args.user, pwd)
    print(f"Connected to {gis.properties.portalName} as {gis.users.me.username}")

    wb = load_workbook(WORKBOOK, data_only=True)

    print(f"Creating knowledge graph service '{args.name}'...")
    item = gis.content.create_service(
        name=args.name,
        service_type="KnowledgeGraph",
        create_params={
            "name": args.name,
            "type": "KnowledgeGraph",
            "capabilities": "Query,Editing",
            "jsonProperties": {"supportsProvenance": False},
        },
    )
    print(f"  service: {item.url}")
    kg = KnowledgeGraph(item.url, gis=gis)

    prop_specs = build_data_model(kg, wb)

    polygons = {}
    if not args.skip_geometry:
        print("Fetching Living Atlas country polygons...")
        _, countries = read_sheet(wb, "Country")
        polygons = fetch_country_polygons([c["iso3"] for c in countries],
                                          generalize_deg=args.generalize,
                                          min_part_deg=args.min_part)

    print("Loading entities...")
    load_entities(kg, wb, prop_specs, polygons)
    print("Loading relationships...")
    load_relationships(kg, wb)
    load_shipments(kg, wb)

    smoke_test(kg, wb)
    print(f"\nDone. Open the item in Portal and create an investigation from:\n  {item.url}")


if __name__ == "__main__":
    main()
