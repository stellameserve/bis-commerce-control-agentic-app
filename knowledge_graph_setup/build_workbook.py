"""Generate the synthetic BIS semiconductor supply-chain knowledge graph workbook.

Deterministic: a fixed seed means re-running produces a byte-identical dataset.
Change SEED or the scale constants to regenerate at a different size.

All company, product and policy names are invented. All geography is real.
"""

import math
import random
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SEED = 20260923
DATA_STATUS = "SYNTHETIC_DEMO"
OUT = Path(__file__).parent / "semiconductor_bis_knowledge_graph.xlsx"

rng = random.Random(SEED)

# --------------------------------------------------------------------------
# Geography (real). ISO3 codes join to Living Atlas WOR_Country layer 1.
# TWN is absent from that layer and must be spliced from WOR_Admin (ISO_CODE
# 'CNTW') and erased from the CHN polygon -- see load_to_enterprise.py.
#
# Every coordinate in this file is a land point inside the country it is
# attributed to. validate_coordinates.py checks that claim against the same
# Living Atlas service the loader uses; run it after changing any number here.
# --------------------------------------------------------------------------
COUNTRIES = [
    # iso3, name, continent, lat, lon, splice_note
    # lat/lon is a label point on land, not the geometric centroid: several of
    # these countries are archipelagos or crescents whose centroid is at sea.
    ("USA", "United States", "North America", 39.83, -98.58, ""),
    ("TWN", "Taiwan", "Asia", 23.70, 120.96,
     "Absent from WOR_Country; spliced from WOR_Admin ISO_CODE=CNTW and erased from CHN."),
    ("KOR", "South Korea", "Asia", 36.50, 127.90, ""),
    ("JPN", "Japan", "Asia", 36.20, 138.30, ""),
    ("CHN", "China", "Asia", 35.86, 104.20,
     "Taiwan geometry erased from this polygon to prevent spatial double-counting."),
    ("NLD", "Netherlands", "Europe", 52.15, 5.38, ""),
    ("DEU", "Germany", "Europe", 51.17, 10.45, ""),
    ("IRL", "Ireland", "Europe", 53.10, -8.00, ""),
    ("ISR", "Israel", "Asia", 31.30, 34.85, ""),
    ("SGP", "Singapore", "Asia", 1.35, 103.82, ""),
    ("MYS", "Malaysia", "Asia", 4.20, 102.00, ""),
    ("PHL", "Philippines", "Asia", 15.50, 120.95, ""),
    ("VNM", "Vietnam", "Asia", 14.06, 108.28, ""),
    ("IND", "India", "Asia", 20.59, 78.96, ""),
    ("BEL", "Belgium", "Europe", 50.50, 4.47, ""),
    ("RUS", "Russian Federation", "Asia", 61.52, 105.32, ""),
    ("COD", "Congo DRC", "Africa", -4.04, 21.76, ""),
    ("ZAF", "South Africa", "Africa", -30.56, 22.94, ""),
    ("KAZ", "Kazakhstan", "Asia", 48.02, 66.92, ""),
    ("CHL", "Chile", "South America", -35.68, -71.54, ""),
]

# spread_deg is the radius of the disc that sites in this cluster are placed in.
# It is deliberately small, and smaller still on coasts and islands, so that the
# whole disc stays on land inside the cluster's own country. Do not widen one
# without re-running validate_coordinates.py.
CLUSTERS = [
    # code, name, iso3, lat, lon, spread_deg
    ("HSC", "Hsinchu Science Park Cluster", "TWN", 24.7830, 120.9970, 0.030),
    ("TCH", "Taichung Semiconductor Cluster", "TWN", 24.2100, 120.6100, 0.030),
    ("TNN", "Tainan Science Park Cluster", "TWN", 23.1000, 120.2800, 0.030),
    ("KAO", "Kaohsiung Advanced Packaging Cluster", "TWN", 22.6800, 120.3200, 0.025),
    ("PHX", "Phoenix-Chandler Semiconductor Cluster", "USA", 33.3000, -111.9300, 0.050),
    ("HIL", "Hillsboro Silicon Forest Cluster", "USA", 45.5300, -122.9700, 0.040),
    ("AUS", "Austin-Taylor Semiconductor Cluster", "USA", 30.5700, -97.4100, 0.050),
    ("MAL", "Malta-Capital Region Cluster", "USA", 42.9500, -73.7900, 0.040),
    ("NEA", "New Albany Silicon Heartland Cluster", "USA", 40.0800, -82.8000, 0.040),
    ("BOI", "Boise Memory Cluster", "USA", 43.6200, -116.2000, 0.040),
    ("SCL", "Santa Clara Valley Design Cluster", "USA", 37.3500, -121.9600, 0.035),
    ("SDG", "San Diego Wireless Design Cluster", "USA", 32.9000, -117.1800, 0.035),
    ("DAL", "Dallas-Richardson Semiconductor Cluster", "USA", 32.9500, -96.7300, 0.040),
    ("HOU", "Houston Industrial Gas Cluster", "USA", 29.7500, -95.3600, 0.040),
    ("SPU", "Spruce Pine High-Purity Quartz District", "USA", 35.9200, -82.0600, 0.030),
    ("HWA", "Hwaseong-Pyeongtaek Semiconductor Cluster", "KOR", 37.0800, 127.0500, 0.035),
    ("ICH", "Icheon Memory Cluster", "KOR", 37.2800, 127.4400, 0.035),
    ("CHE", "Cheongju Memory Cluster", "KOR", 36.6400, 127.4900, 0.035),
    ("KUM", "Kumamoto Semiconductor Cluster", "JPN", 32.8800, 130.8100, 0.030),
    ("YKK", "Yokkaichi Materials Cluster", "JPN", 34.9500, 136.5900, 0.022),
    ("KIT", "Kitakami Semiconductor Cluster", "JPN", 39.2900, 141.1100, 0.030),
    ("TOK", "Kanto Materials and Equipment Cluster", "JPN", 35.6900, 139.6900, 0.035),
    ("SHA", "Shanghai Semiconductor Cluster", "CHN", 31.2050, 121.6000, 0.030),
    ("WUX", "Wuxi Assembly and Test Cluster", "CHN", 31.4900, 120.3800, 0.030),
    ("SHE", "Shenzhen Electronics Cluster", "CHN", 22.6200, 114.0600, 0.030),
    ("EIN", "Brainport Eindhoven Cluster", "NLD", 51.4200, 5.4100, 0.035),
    ("DRS", "Dresden Silicon Saxony Cluster", "DEU", 51.1300, 13.7500, 0.030),
    ("LEI", "Leixlip Semiconductor Cluster", "IRL", 53.3600, -6.4900, 0.030),
    ("KGT", "Kiryat Gat Semiconductor Cluster", "ISR", 31.6100, 34.7700, 0.025),
    ("SGP", "Singapore Wafer Fabrication Park", "SGP", 1.3660, 103.9440, 0.012),
    ("PEN", "Penang Assembly and Test Cluster", "MYS", 5.3300, 100.2900, 0.015),
    ("KUL", "Kulim High-Tech Park", "MYS", 5.3800, 100.5600, 0.025),
    ("LAG", "Laguna Assembly Cluster", "PHL", 14.2300, 121.0600, 0.025),
    ("BNH", "Bac Ninh Electronics Cluster", "VNM", 21.1800, 106.0800, 0.030),
    ("BLR", "Bengaluru Design Cluster", "IND", 12.9700, 77.5900, 0.040),
    ("ANT", "Antwerp Specialty Gas Cluster", "BEL", 51.2200, 4.4300, 0.025),
    ("MOS", "Moscow Rare Gas Industrial Zone", "RUS", 55.7600, 37.6200, 0.040),
    ("KOL", "Kolwezi Cobalt District", "COD", -10.7200, 25.4700, 0.030),
    ("JHB", "Johannesburg Platinum Group Metals District", "ZAF", -26.2000, 28.0500, 0.040),
    ("ATA", "Almaty Rare Metals District", "KAZ", 43.2400, 76.8900, 0.040),
    ("ANF", "Antofagasta Copper District", "CHL", -23.6200, -70.3700, 0.016),
]

CLUSTER_BY_CODE = {c[0]: c for c in CLUSTERS}

# --------------------------------------------------------------------------
# Companies. Invented names, coded IDs, real home clusters.
# --------------------------------------------------------------------------
FOUNDRIES = [
    ("FDY-01", "Meridian Semiconductor Works", "HSC", 1994, "50000+"),
    ("FDY-02", "Calderon Microelectronics", "TNN", 2001, "20000-50000"),
    ("FDY-03", "Northgate Silicon Manufacturing", "PHX", 1988, "20000-50000"),
    ("FDY-04", "Aetherion Foundry Group", "HWA", 2005, "50000+"),
    ("FDY-05", "Vantar Wafer Services", "HSC", 1997, "10000-20000"),
    ("FDY-06", "Brightpath Semiconductor", "MAL", 2009, "10000-20000"),
    ("FDY-07", "Silverquay Microfab", "SGP", 2003, "5000-10000"),
    ("FDY-08", "Orinthal Process Technologies", "DRS", 1999, "5000-10000"),
]

IDMS = [
    ("IDM-01", "Kestrelline Integrated Devices", "PHX", 1972, "50000+"),
    ("IDM-02", "Halvorsen Memory Systems", "ICH", 1985, "50000+"),
    ("IDM-03", "Tanager Semiconductor", "BOI", 1979, "20000-50000"),
    ("IDM-04", "Lumeneth Device Works", "KUM", 1991, "10000-20000"),
    ("IDM-05", "Ravensmoor Microsystems", "DRS", 1996, "10000-20000"),
]

FABLESS = [
    ("FBL-01", "Cobaltine Compute", "SCL", 1998, "10000-20000"),
    ("FBL-02", "Aurelith Systems", "AUS", 2004, "10000-20000"),
    ("FBL-03", "Pellucid Silicon", "SDG", 1990, "20000-50000"),
    ("FBL-04", "Thornwell Design Group", "SCL", 2007, "5000-10000"),
    ("FBL-05", "Quillon Microdesign", "DAL", 1986, "5000-10000"),
    ("FBL-06", "Vesperline Technologies", "SCL", 2012, "1000-5000"),
    ("FBL-07", "Marrowgate Semiconductor", "HSC", 2002, "5000-10000"),
    ("FBL-08", "Solstice Logic", "SDG", 2010, "1000-5000"),
    ("FBL-09", "Emberlyn Processors", "LEI", 2008, "1000-5000"),
    ("FBL-10", "Nyxara Compute Labs", "BLR", 2015, "1000-5000"),
    ("FBL-11", "Driftwood Silicon", "KGT", 2000, "1000-5000"),
    ("FBL-12", "Sablecrest Devices", "SHA", 2011, "5000-10000"),
]

OSATS = [
    ("OSA-01", "Kaolinth Assembly Group", "KAO", 1984, "50000+"),
    ("OSA-02", "Redfern Packaging Technologies", "PHX", 1993, "20000-50000"),
    ("OSA-03", "Wuxing Test Services", "WUX", 2000, "20000-50000"),
    ("OSA-04", "Palmetto Advanced Packaging", "PEN", 1989, "10000-20000"),
    ("OSA-05", "Lanternfish Microassembly", "LAG", 1995, "10000-20000"),
    ("OSA-06", "Coralstone Test Solutions", "BNH", 2013, "5000-10000"),
]

EQUIPMENT = [
    ("EQP-01", "Veldhoven Photonics Systems", "EIN", 1984, "20000-50000"),
    ("EQP-02", "Halcyon Lithography", "EIN", 1997, "5000-10000"),
    ("EQP-03", "Cindermark Process Equipment", "SCL", 1967, "20000-50000"),
    ("EQP-04", "Orrery Metrology Systems", "SCL", 1975, "10000-20000"),
    ("EQP-05", "Kaneshiro Process Tools", "TOK", 1963, "10000-20000"),
    ("EQP-06", "Sable Ridge Deposition", "HIL", 1988, "5000-10000"),
    ("EQP-07", "Fennimore Etch Systems", "HIL", 1980, "10000-20000"),
    ("EQP-08", "Ashgrove Ion Systems", "DAL", 1992, "1000-5000"),
    ("EQP-09", "Tessellate Inspection", "KGT", 2001, "1000-5000"),
    ("EQP-10", "Brightmoor Clean Systems", "YKK", 1986, "1000-5000"),
]

MATERIALS = [
    ("MAT-01", "Shirakawa Wafer Industries", "TOK", 1952, "10000-20000"),
    ("MAT-02", "Grenadine Silicon Materials", "KIT", 1968, "5000-10000"),
    ("MAT-03", "Meridian Wafer Technologies", "HSC", 1981, "5000-10000"),
    ("MAT-04", "Ostragen Crystal Works", "DRS", 1994, "1000-5000"),
    ("MAT-05", "Ambervale Photoresist", "YKK", 1971, "1000-5000"),
    ("MAT-06", "Kirinuma Chemical Systems", "TOK", 1959, "5000-10000"),
    ("MAT-07", "Pallasade Specialty Gases", "ANT", 1977, "5000-10000"),
    ("MAT-08", "Thornfield Industrial Gases", "HOU", 1965, "10000-20000"),
    ("MAT-09", "Quarrystone Quartz", "SPU", 1948, "500-1000"),
    ("MAT-10", "Nordvik Rare Gases", "MOS", 1990, "1000-5000"),
    ("MAT-11", "Cobaltis Refining", "KOL", 2003, "5000-10000"),
    ("MAT-12", "Sterling Slurry Technologies", "SCL", 1989, "1000-5000"),
    ("MAT-13", "Ashlend Substrate Materials", "KUM", 1983, "5000-10000"),
    ("MAT-14", "Verdantis Mask Blanks", "TOK", 1974, "500-1000"),
]

COMPANY_SHEETS = [
    ("Foundry", FOUNDRIES, "Foundry"),
    ("IDM", IDMS, "IDM"),
    ("FablessCompany", FABLESS, "Fabless Company"),
    ("OSAT", OSATS, "OSAT"),
    ("EquipmentSupplier", EQUIPMENT, "Equipment Supplier"),
    ("MaterialsSupplier", MATERIALS, "Materials Supplier"),
]

ALL_COMPANIES = {}
for _sheet, _rows, _role in COMPANY_SHEETS:
    for _r in _rows:
        ALL_COMPANIES[_r[0]] = {"name": _r[1], "cluster": _r[2], "role": _role}

# --------------------------------------------------------------------------
# Products. tier drives the REQUIRES/PRODUCES backbone.
# --------------------------------------------------------------------------
PRODUCTS = [
    # id, name, tier, category, unit, eccn
    ("PRD-01", "High-Purity Quartz Crucible", 0, "Raw material", "units/month", "EAR99"),
    ("PRD-02", "Refined Rare Gas Blend", 0, "Raw material", "m3/month", "EAR99"),
    ("PRD-03", "Cobalt Sputtering Target Feedstock", 0, "Raw material", "kg/month", "EAR99"),
    ("PRD-04", "Tungsten Hexafluoride", 0, "Raw material", "kg/month", "EAR99"),
    ("PRD-05", "Platinum Group Metal Catalyst", 0, "Raw material", "kg/month", "EAR99"),
    ("PRD-06", "300mm Prime Silicon Wafer", 1, "Substrate", "wafers/month", "3C001"),
    ("PRD-07", "300mm Epitaxial Wafer", 1, "Substrate", "wafers/month", "3C001"),
    ("PRD-08", "EUV Photoresist", 1, "Lithography material", "litres/month", "3C001"),
    ("PRD-09", "ArF Immersion Photoresist", 1, "Lithography material", "litres/month", "3C001"),
    ("PRD-10", "CMP Slurry", 1, "Process chemical", "litres/month", "EAR99"),
    ("PRD-11", "EUV Mask Blank", 1, "Lithography material", "units/month", "3B001"),
    ("PRD-12", "ABF Substrate", 1, "Packaging material", "panels/month", "EAR99"),
    ("PRD-13", "EUV Lithography Scanner", 2, "Capital equipment", "systems/year", "3B001"),
    ("PRD-14", "DUV Immersion Scanner", 2, "Capital equipment", "systems/year", "3B001"),
    ("PRD-15", "Plasma Etch System", 2, "Capital equipment", "systems/year", "3B001"),
    ("PRD-16", "Atomic Layer Deposition System", 2, "Capital equipment", "systems/year", "3B001"),
    ("PRD-17", "Wafer Inspection System", 2, "Capital equipment", "systems/year", "3B002"),
    ("PRD-18", "Ion Implantation System", 2, "Capital equipment", "systems/year", "3B001"),
    ("PRD-19", "Leading-Edge Logic Wafer", 3, "Processed wafer", "wafers/month", "3A001"),
    ("PRD-20", "Mature Logic Wafer", 3, "Processed wafer", "wafers/month", "EAR99"),
    ("PRD-21", "DRAM Wafer", 3, "Processed wafer", "wafers/month", "3A001"),
    ("PRD-22", "HBM Stack", 4, "Finished device", "units/month", "3A090"),
    ("PRD-23", "AI Accelerator Module", 4, "Finished device", "units/month", "3A090"),
    ("PRD-24", "Mobile SoC", 4, "Finished device", "units/month", "EAR99"),
    ("PRD-25", "Power Management Device", 4, "Finished device", "units/month", "EAR99"),
]
PRODUCT_BY_ID = {p[0]: p for p in PRODUCTS}

ECCNS = [
    ("ECC-01", "3A001", "Electronic items -- integrated circuits and assemblies",
     "National Security; Anti-Terrorism"),
    ("ECC-02", "3A090", "High-performance computing integrated circuits",
     "Regional Stability"),
    ("ECC-03", "3B001", "Semiconductor manufacturing equipment",
     "National Security; Regional Stability"),
    ("ECC-04", "3B002", "Test equipment for semiconductor manufacturing",
     "National Security"),
    ("ECC-05", "3C001", "Semiconductor substrates and materials",
     "National Security"),
    ("ECC-06", "3D001", "Software for semiconductor manufacturing equipment",
     "National Security"),
    ("ECC-07", "3E001", "Technology for development or production of controlled items",
     "National Security"),
    ("ECC-08", "EAR99", "Subject to the EAR but not listed on the Commerce Control List",
     "Not listed"),
]
ECCN_BY_CODE = {e[1]: e[0] for e in ECCNS}

# Fictional destination groupings. Deliberately NOT a real policy mapping.
POLICIES = [
    ("POL-01", "Destination Group Alpha", "No license required for listed items",
     "Illustrative only. Not a real licensing group."),
    ("POL-02", "Destination Group Beta", "License required, reviewed case-by-case",
     "Illustrative only. Not a real licensing group."),
    ("POL-03", "Destination Group Gamma", "Presumption of denial for controlled items",
     "Illustrative only. Not a real licensing group."),
    ("POL-04", "Trusted Partner Arrangement", "Streamlined review under bilateral arrangement",
     "Illustrative only. Not a real licensing group."),
]

# Synthetic assignment. Chosen to exercise queries, not to mirror real policy.
POLICY_ASSIGNMENT = {
    "USA": "POL-01", "JPN": "POL-04", "KOR": "POL-04", "NLD": "POL-04",
    "DEU": "POL-04", "IRL": "POL-01", "ISR": "POL-01", "TWN": "POL-04",
    "SGP": "POL-02", "MYS": "POL-02", "PHL": "POL-02", "VNM": "POL-02",
    "IND": "POL-02", "BEL": "POL-01", "CHN": "POL-03", "RUS": "POL-03",
    "COD": "POL-02", "ZAF": "POL-02", "KAZ": "POL-02", "CHL": "POL-01",
}

LOGISTICS = [
    # Seaports sit on the land side of the quay, not in the middle of the
    # harbour basin, so every node falls inside its own country polygon.
    ("LOG-01", "Port of Los Angeles", "Seaport", "USA", 33.7460, -118.2610),
    ("LOG-02", "Port of Houston", "Seaport", "USA", 29.7470, -95.2770),
    ("LOG-03", "Port of Savannah", "Seaport", "USA", 32.1300, -81.1500),
    ("LOG-04", "Phoenix Sky Harbor International Airport", "Airport", "USA", 33.4340, -112.0110),
    ("LOG-05", "Portland International Airport", "Airport", "USA", 45.5890, -122.5970),
    ("LOG-06", "Austin-Bergstrom International Airport", "Airport", "USA", 30.1970, -97.6660),
    ("LOG-07", "Port of Kaohsiung", "Seaport", "TWN", 22.5900, 120.3080),
    ("LOG-08", "Port of Taichung", "Seaport", "TWN", 24.2870, 120.5320),
    ("LOG-09", "Taiwan Taoyuan International Airport", "Airport", "TWN", 25.0770, 121.2330),
    ("LOG-10", "Port of Busan", "Seaport", "KOR", 35.1030, 129.0430),
    ("LOG-11", "Incheon International Airport", "Airport", "KOR", 37.4600, 126.4410),
    ("LOG-12", "Port of Yokohama", "Seaport", "JPN", 35.4400, 139.6650),
    ("LOG-13", "Narita International Airport", "Airport", "JPN", 35.7720, 140.3930),
    ("LOG-14", "Port of Rotterdam", "Seaport", "NLD", 51.9350, 4.1500),
    ("LOG-15", "Amsterdam Airport Schiphol", "Airport", "NLD", 52.3100, 4.7620),
    ("LOG-16", "Port of Singapore", "Seaport", "SGP", 1.2750, 103.7720),
    ("LOG-17", "Port of Penang", "Seaport", "MYS", 5.4110, 100.3740),
    ("LOG-18", "Port of Shanghai", "Seaport", "CHN", 31.3520, 121.5900),
    ("LOG-19", "Hong Kong International Airport", "Airport", "CHN", 22.3080, 113.9150),
    ("LOG-20", "Port of Antwerp", "Seaport", "BEL", 51.2600, 4.3900),
    # Coverage for every country that holds a Site. KAZ and COD get an airport
    # only: Kazakhstan is landlocked and Kolwezi is ~2,000 km from the DRC coast,
    # so their sea freight resolves to the destination port instead.
    ("LOG-21", "Leipzig/Halle Airport", "Airport", "DEU", 51.4200, 12.2360),
    ("LOG-22", "Port of Hamburg", "Seaport", "DEU", 53.5350, 9.9500),
    ("LOG-23", "Dublin Airport", "Airport", "IRL", 53.4270, -6.2500),
    ("LOG-24", "Dublin Port", "Seaport", "IRL", 53.3480, -6.2100),
    ("LOG-25", "Ninoy Aquino International Airport", "Airport", "PHL", 14.5100, 121.0190),
    ("LOG-26", "Port of Manila", "Seaport", "PHL", 14.5950, 120.9650),
    ("LOG-27", "Noi Bai International Airport", "Airport", "VNM", 21.2190, 105.8070),
    ("LOG-28", "Port of Haiphong", "Seaport", "VNM", 20.8600, 106.6900),
    ("LOG-29", "Ben Gurion Airport", "Airport", "ISR", 32.0100, 34.8850),
    ("LOG-30", "Port of Haifa", "Seaport", "ISR", 32.8060, 34.9970),
    ("LOG-31", "Kempegowda International Airport", "Airport", "IND", 13.1990, 77.7100),
    ("LOG-32", "Port of Chennai", "Seaport", "IND", 13.1000, 80.2920),
    ("LOG-33", "Penang International Airport", "Airport", "MYS", 5.2970, 100.2770),
    ("LOG-34", "Singapore Changi Airport", "Airport", "SGP", 1.3590, 103.9890),
    ("LOG-35", "Brussels Airport", "Airport", "BEL", 50.9010, 4.4840),
    ("LOG-36", "Sheremetyevo International Airport", "Airport", "RUS", 55.9730, 37.4150),
    ("LOG-37", "Almaty International Airport", "Airport", "KAZ", 43.3520, 77.0400),
    ("LOG-38", "Lubumbashi International Airport", "Airport", "COD", -11.5910, 27.5300),
    ("LOG-39", "O. R. Tambo International Airport", "Airport", "ZAF", -26.1360, 28.2410),
    ("LOG-40", "Port of Durban", "Seaport", "ZAF", -29.8580, 31.0270),
    ("LOG-41", "Port of Saint Petersburg", "Seaport", "RUS", 59.8900, 30.2400),
]

# --------------------------------------------------------------------------
# Sites. site_function drives everything downstream.
# Leading-edge fabs are process_node_nm <= 5.
# Sites carry monthly_wafer_starts_300mm_equiv; foundry totals are a rollup.
# --------------------------------------------------------------------------
# operator, cluster, function, node_nm, wafer_starts, commissioned
SITE_SPECS = [
    # --- Foundry fabs -----------------------------------------------------
    ("FDY-01", "HSC", "Fab", 3, 95000, 2022),
    ("FDY-01", "TNN", "Fab", 3, 120000, 2020),
    ("FDY-01", "TCH", "Fab", 5, 78000, 2018),
    ("FDY-01", "PHX", "Fab", 4, 42000, 2024),
    ("FDY-01", "KUM", "Fab", 22, 55000, 2024),
    ("FDY-02", "TNN", "Fab", 7, 64000, 2017),
    ("FDY-02", "KAO", "Fab", 16, 48000, 2014),
    ("FDY-03", "PHX", "Fab", 2, 38000, 2025),
    ("FDY-03", "HIL", "Fab", 2, 30000, 2023),
    ("FDY-03", "NEA", "Fab", 5, 26000, 2026),
    ("FDY-03", "LEI", "Fab", 7, 34000, 2021),
    ("FDY-04", "HWA", "Fab", 3, 88000, 2021),
    ("FDY-04", "AUS", "Fab", 4, 36000, 2025),
    ("FDY-04", "CHE", "Fab", 14, 52000, 2016),
    ("FDY-05", "HSC", "Fab", 14, 72000, 2012),
    ("FDY-05", "SGP", "Fab", 28, 45000, 2015),
    ("FDY-06", "MAL", "Fab", 12, 58000, 2012),
    ("FDY-06", "DRS", "Fab", 22, 40000, 2019),
    ("FDY-07", "SGP", "Fab", 40, 33000, 2010),
    ("FDY-07", "KUL", "Fab", 65, 28000, 2023),
    ("FDY-08", "DRS", "Fab", 28, 37000, 2018),
    ("FDY-08", "DRS", "Fab", 65, 24000, 2008),
    # --- IDM fabs ---------------------------------------------------------
    ("IDM-01", "PHX", "Fab", 2, 44000, 2025),
    ("IDM-01", "HIL", "Fab", 3, 51000, 2022),
    ("IDM-01", "LEI", "Fab", 7, 29000, 2019),
    ("IDM-02", "ICH", "Fab", 10, 130000, 2015),
    ("IDM-02", "CHE", "Fab", 12, 105000, 2018),
    ("IDM-02", "WUX", "Fab", 16, 85000, 2013),
    ("IDM-03", "BOI", "Fab", 12, 62000, 2024),
    ("IDM-03", "SGP", "Fab", 16, 47000, 2017),
    ("IDM-04", "KUM", "Fab", 40, 31000, 2011),
    ("IDM-04", "KIT", "Fab", 28, 26000, 2020),
    ("IDM-05", "DRS", "Fab", 90, 22000, 2009),
    ("IDM-05", "KUL", "Fab", 130, 18000, 2021),
    # --- OSAT packaging / test -------------------------------------------
    ("OSA-01", "KAO", "Packaging and Test", None, None, 1996),
    ("OSA-01", "HSC", "Packaging and Test", None, None, 2004),
    ("OSA-02", "PHX", "Packaging and Test", None, None, 2024),
    ("OSA-02", "LAG", "Packaging and Test", None, None, 1998),
    ("OSA-03", "WUX", "Packaging and Test", None, None, 2002),
    ("OSA-03", "SHE", "Packaging and Test", None, None, 2009),
    ("OSA-04", "PEN", "Packaging and Test", None, None, 1992),
    ("OSA-04", "KUL", "Packaging and Test", None, None, 2016),
    ("OSA-05", "LAG", "Packaging and Test", None, None, 1997),
    ("OSA-06", "BNH", "Packaging and Test", None, None, 2014),
    # --- Equipment plants -------------------------------------------------
    ("EQP-01", "EIN", "Equipment Plant", None, None, 1991),
    ("EQP-02", "EIN", "Equipment Plant", None, None, 2000),
    ("EQP-03", "SCL", "Equipment Plant", None, None, 1972),
    ("EQP-03", "AUS", "Equipment Plant", None, None, 1995),
    ("EQP-04", "SCL", "Equipment Plant", None, None, 1978),
    ("EQP-05", "TOK", "Equipment Plant", None, None, 1968),
    ("EQP-05", "KUM", "Equipment Plant", None, None, 2005),
    ("EQP-06", "HIL", "Equipment Plant", None, None, 1990),
    ("EQP-07", "HIL", "Equipment Plant", None, None, 1984),
    ("EQP-08", "DAL", "Equipment Plant", None, None, 1994),
    ("EQP-09", "KGT", "Equipment Plant", None, None, 2003),
    ("EQP-10", "YKK", "Equipment Plant", None, None, 1989),
    # --- Materials plants -------------------------------------------------
    ("MAT-01", "TOK", "Materials Plant", None, None, 1958),
    ("MAT-01", "KIT", "Materials Plant", None, None, 1996),
    ("MAT-02", "KIT", "Materials Plant", None, None, 1972),
    ("MAT-03", "HSC", "Materials Plant", None, None, 1985),
    ("MAT-04", "DRS", "Materials Plant", None, None, 1998),
    ("MAT-05", "YKK", "Materials Plant", None, None, 1975),
    ("MAT-06", "TOK", "Materials Plant", None, None, 1963),
    ("MAT-07", "ANT", "Materials Plant", None, None, 1980),
    ("MAT-08", "HOU", "Materials Plant", None, None, 1969),
    ("MAT-08", "PHX", "Materials Plant", None, None, 2001),
    ("MAT-09", "SPU", "Materials Plant", None, None, 1952),
    ("MAT-10", "MOS", "Materials Plant", None, None, 1993),
    ("MAT-11", "KOL", "Materials Plant", None, None, 2005),
    ("MAT-11", "JHB", "Materials Plant", None, None, 2012),
    ("MAT-12", "SCL", "Materials Plant", None, None, 1991),
    ("MAT-12", "ATA", "Materials Plant", None, None, 2015),
    ("MAT-13", "KUM", "Materials Plant", None, None, 1987),
    ("MAT-14", "TOK", "Materials Plant", None, None, 1979),
    # --- Fabless design centres (no capacity) -----------------------------
    ("FBL-01", "SCL", "Design Center", None, None, 1998),
    ("FBL-02", "AUS", "Design Center", None, None, 2004),
    ("FBL-03", "SDG", "Design Center", None, None, 1990),
    ("FBL-04", "SCL", "Design Center", None, None, 2007),
    ("FBL-05", "DAL", "Design Center", None, None, 1986),
    ("FBL-06", "SCL", "Design Center", None, None, 2012),
    ("FBL-07", "HSC", "Design Center", None, None, 2002),
    ("FBL-08", "SDG", "Design Center", None, None, 2010),
    ("FBL-09", "LEI", "Design Center", None, None, 2008),
    ("FBL-10", "BLR", "Design Center", None, None, 2015),
    ("FBL-11", "KGT", "Design Center", None, None, 2000),
    ("FBL-12", "SHA", "Design Center", None, None, 2011),
]

# Which site produces which product.
# Single-source entries are deliberate: they are what the chokepoint query finds.
PRODUCES_RULES = {
    # Chokepoints -- exactly one producing site each.
    "PRD-13": [("EQP-01", "EIN")],                       # EUV scanner
    "PRD-08": [("MAT-05", "YKK")],                       # EUV photoresist
    "PRD-11": [("MAT-14", "TOK")],                       # EUV mask blank
    "PRD-01": [("MAT-09", "SPU")],                       # High-purity quartz crucible
    # Narrow but not single-source.
    "PRD-02": [("MAT-10", "MOS"), ("MAT-07", "ANT")],
    "PRD-05": [("MAT-11", "JHB")],
    "PRD-03": [("MAT-11", "KOL")],
    "PRD-04": [("MAT-08", "HOU"), ("MAT-12", "ATA")],
    # Broadly sourced.
    "PRD-06": [("MAT-01", "TOK"), ("MAT-01", "KIT"), ("MAT-02", "KIT"),
               ("MAT-03", "HSC"), ("MAT-04", "DRS")],
    "PRD-07": [("MAT-02", "KIT"), ("MAT-03", "HSC"), ("MAT-04", "DRS")],
    "PRD-09": [("MAT-05", "YKK"), ("MAT-06", "TOK")],
    "PRD-10": [("MAT-12", "SCL"), ("MAT-06", "TOK"), ("MAT-07", "ANT")],
    "PRD-12": [("MAT-13", "KUM"), ("MAT-06", "TOK")],
    "PRD-14": [("EQP-01", "EIN"), ("EQP-02", "EIN")],
    "PRD-15": [("EQP-07", "HIL"), ("EQP-05", "TOK"), ("EQP-03", "SCL")],
    "PRD-16": [("EQP-06", "HIL"), ("EQP-03", "AUS"), ("EQP-05", "KUM")],
    "PRD-17": [("EQP-04", "SCL"), ("EQP-09", "KGT")],
    "PRD-18": [("EQP-08", "DAL"), ("EQP-10", "YKK")],
}

# What a fab consumes, by whether it is leading-edge.
LEADING_EDGE_INPUTS = ["PRD-06", "PRD-07", "PRD-08", "PRD-10", "PRD-11",
                       "PRD-13", "PRD-15", "PRD-16", "PRD-17", "PRD-02", "PRD-04"]
MATURE_INPUTS = ["PRD-06", "PRD-09", "PRD-10", "PRD-14", "PRD-15",
                 "PRD-16", "PRD-18", "PRD-02", "PRD-04"]
PACKAGING_INPUTS = ["PRD-12", "PRD-03", "PRD-05", "PRD-17",
                    "PRD-19", "PRD-20", "PRD-21"]
MATERIALS_PLANT_INPUTS = ["PRD-01"]

LEADING_EDGE_NM = 5

# Golden angle. Successive sites in a cluster land on a spiral inside the
# cluster's spread_deg, so they stay visually distinct without a random draw
# that could walk one offshore or over a border.
GOLDEN_ANGLE = 2.399963229728653
MAX_SITES_PER_CLUSTER = 6


def site_offset(index, spread):
    """Degrees of lat/lon offset for the index-th site of a cluster."""
    radius = min(spread * math.sqrt((index + 0.5) / MAX_SITES_PER_CLUSTER), spread)
    angle = index * GOLDEN_ANGLE
    return radius * math.cos(angle), radius * math.sin(angle)


def build_sites():
    sites = []
    counter = 0
    per_cluster = {}
    for operator, cluster_code, function, node, starts, year in SITE_SPECS:
        counter += 1
        cluster = CLUSTER_BY_CODE[cluster_code]
        index = per_cluster.get(cluster_code, 0)
        per_cluster[cluster_code] = index + 1
        dlat, dlon = site_offset(index, cluster[5])
        lat = round(cluster[3] + dlat, 5)
        lon = round(cluster[4] + dlon, 5)
        company = ALL_COMPANIES[operator]
        if function == "Fab":
            label = f"{company['name']} {cluster_code} Fab {counter:03d}"
        elif function == "Packaging and Test":
            label = f"{company['name']} {cluster_code} Assembly and Test Site"
        elif function == "Equipment Plant":
            label = f"{company['name']} {cluster_code} Equipment Plant"
        elif function == "Materials Plant":
            label = f"{company['name']} {cluster_code} Materials Plant"
        else:
            label = f"{company['name']} {cluster_code} Design Center"
        sites.append({
            "entity_id": f"SIT-{counter:03d}",
            "name": label,
            "site_function": function,
            "operator_id": operator,
            "operator_role": company["role"],
            "cluster_id": f"CLS-{cluster_code}",
            "country_id": f"CTY-{cluster[2]}",
            "longitude_x": lon,
            "latitude_y": lat,
            "wafer_size_mm": 300 if function == "Fab" else None,
            "process_node_nm": node,
            "monthly_wafer_starts_300mm_equiv": starts,
            "is_leading_edge": (node is not None and node <= LEADING_EDGE_NM),
            "commissioned_year": year,
            "data_status": DATA_STATUS,
        })
    return sites


SITES = build_sites()
SITES_BY_OP_CLUSTER = {}
for s in SITES:
    SITES_BY_OP_CLUSTER.setdefault((s["operator_id"], s["cluster_id"][4:]), []).append(s)


def site_for(operator, cluster_code):
    return SITES_BY_OP_CLUSTER[(operator, cluster_code)][0]


# --------------------------------------------------------------------------
# Relationships
# --------------------------------------------------------------------------
rels = []


def add_rel(src, src_type, rtype, tgt, tgt_type, qty=None, unit=None,
            valid_from=None, valid_to=None, note=""):
    rels.append({
        "relationship_id": f"R{len(rels) + 1:05d}",
        "source_id": src,
        "source_type": src_type,
        "relationship_type": rtype,
        "target_id": tgt,
        "target_type": tgt_type,
        "quantity": qty,
        "quantity_unit": unit,
        "valid_from": valid_from or "2019-01-01",
        "valid_to": valid_to or "",
        "data_status": DATA_STATUS,
        "notes": note,
    })


ROLE_TO_TYPE = {
    "Foundry": "Foundry", "IDM": "IDM", "Fabless Company": "FablessCompany",
    "OSAT": "OSAT", "Equipment Supplier": "EquipmentSupplier",
    "Materials Supplier": "MaterialsSupplier",
}

# OPERATES: company -> site
for s in SITES:
    add_rel(s["operator_id"], ROLE_TO_TYPE[s["operator_role"]], "OPERATES",
            s["entity_id"], "Site",
            valid_from=f"{s['commissioned_year']}-01-01",
            note="Corporate operator of the physical site.")

# LOCATED_IN: site -> cluster, cluster -> country
for s in SITES:
    add_rel(s["entity_id"], "Site", "LOCATED_IN", s["cluster_id"], "Cluster")
for code, name, iso3, lat, lon, spread in CLUSTERS:
    add_rel(f"CLS-{code}", "Cluster", "LOCATED_IN", f"CTY-{iso3}", "Country")

# PRODUCES: site -> product
produced_by = {}
for pid, producers in PRODUCES_RULES.items():
    for operator, cluster_code in producers:
        site = site_for(operator, cluster_code)
        produced_by.setdefault(pid, []).append(site["entity_id"])
        add_rel(site["entity_id"], "Site", "PRODUCES", pid, "Product",
                note="Site manufactures this product.")

# Fabs produce processed wafers; packaging sites produce finished devices.
FAB_OUTPUT = {}
PACK_OUTPUT = {}
for s in SITES:
    if s["site_function"] == "Fab":
        if s["is_leading_edge"]:
            out = "PRD-19"
        elif s["operator_role"] == "IDM" and s["process_node_nm"] and s["process_node_nm"] <= 16:
            out = "PRD-21"
        else:
            out = "PRD-20"
        FAB_OUTPUT[s["entity_id"]] = out
        produced_by.setdefault(out, []).append(s["entity_id"])
        add_rel(s["entity_id"], "Site", "PRODUCES", out, "Product",
                qty=s["monthly_wafer_starts_300mm_equiv"], unit="wafers/month")
    elif s["site_function"] == "Packaging and Test":
        for out in rng.sample(["PRD-22", "PRD-23", "PRD-24", "PRD-25"], 2):
            PACK_OUTPUT.setdefault(s["entity_id"], []).append(out)
            produced_by.setdefault(out, []).append(s["entity_id"])
            add_rel(s["entity_id"], "Site", "PRODUCES", out, "Product")

# REQUIRES: site -> product
for s in SITES:
    if s["site_function"] == "Fab":
        inputs = LEADING_EDGE_INPUTS if s["is_leading_edge"] else MATURE_INPUTS
    elif s["site_function"] == "Packaging and Test":
        inputs = PACKAGING_INPUTS
    elif s["site_function"] == "Materials Plant":
        inputs = MATERIALS_PLANT_INPUTS if s["operator_id"] in ("MAT-01", "MAT-02", "MAT-03", "MAT-04") else []
    else:
        inputs = []
    for pid in inputs:
        add_rel(s["entity_id"], "Site", "REQUIRES", pid, "Product",
                note="Process input dependency.")

# CUSTOMER_OF: fabless -> foundry
FABLESS_FOUNDRY = [
    ("FBL-01", ["FDY-01", "FDY-04"]), ("FBL-02", ["FDY-01", "FDY-03"]),
    ("FBL-03", ["FDY-01", "FDY-04", "FDY-05"]), ("FBL-04", ["FDY-01"]),
    ("FBL-05", ["FDY-06", "FDY-08"]), ("FBL-06", ["FDY-01", "FDY-03"]),
    ("FBL-07", ["FDY-05", "FDY-02"]), ("FBL-08", ["FDY-04", "FDY-05"]),
    ("FBL-09", ["FDY-03"]), ("FBL-10", ["FDY-01", "FDY-05"]),
    ("FBL-11", ["FDY-01", "FDY-06"]), ("FBL-12", ["FDY-05", "FDY-07"]),
]
for fabless, foundries in FABLESS_FOUNDRY:
    for f in foundries:
        add_rel(fabless, "FablessCompany", "CUSTOMER_OF", f, "Foundry",
                note="Wafer supply agreement.")

# OUTSOURCES_TO: foundry/IDM -> OSAT
OUTSOURCING = [
    ("FDY-01", ["OSA-01", "OSA-04"]), ("FDY-02", ["OSA-01"]),
    ("FDY-03", ["OSA-02", "OSA-05"]), ("FDY-04", ["OSA-02", "OSA-03"]),
    ("FDY-05", ["OSA-01", "OSA-06"]), ("FDY-06", ["OSA-02"]),
    ("FDY-07", ["OSA-04"]), ("FDY-08", ["OSA-04"]),
    ("IDM-01", ["OSA-02"]), ("IDM-02", ["OSA-03"]), ("IDM-03", ["OSA-04"]),
    ("IDM-04", ["OSA-05"]), ("IDM-05", ["OSA-06"]),
]
for src, osats in OUTSOURCING:
    stype = "Foundry" if src.startswith("FDY") else "IDM"
    for o in osats:
        add_rel(src, stype, "OUTSOURCES_TO", o, "OSAT",
                note="Outsourced assembly and test.")

# CLASSIFIED_AS: product -> ECCN
for pid, name, tier, cat, unit, eccn in PRODUCTS:
    add_rel(pid, "Product", "CLASSIFIED_AS", ECCN_BY_CODE[eccn],
            "ExportControlClassification",
            note="Synthetic classification for demonstration only.")

# DESIGNATED_AS: country -> policy
for iso3, pol in POLICY_ASSIGNMENT.items():
    add_rel(f"CTY-{iso3}", "Country", "DESIGNATED_AS", pol, "PolicyDesignation",
            note="Fictional destination grouping. Not a real policy determination.")

# SHIPS_VIA: site -> nearest seaport and nearest airport in the same country.
# A port serves a site continuously, so this edge is standing rather than
# conjured per shipment. Sites in countries with no LogisticsNode get none.
LOG_BY_ID = {l[0]: l for l in LOGISTICS}
LOG_BY_COUNTRY = {}
for _lid, _lname, _ltype, _liso, _llat, _llon in LOGISTICS:
    LOG_BY_COUNTRY.setdefault(_liso, []).append(_lid)


def nearest_node(site, node_type):
    """Nearest LogisticsNode of node_type in the site's own country, or None.

    Planar distance on degrees is good enough: candidates are within one country.
    """
    pool = [LOG_BY_ID[i] for i in LOG_BY_COUNTRY.get(site["country_id"][4:], [])
            if LOG_BY_ID[i][2] == node_type]
    if not pool:
        return None
    return min(pool, key=lambda l: (site["latitude_y"] - l[4]) ** 2
               + (site["longitude_x"] - l[5]) ** 2)


for s in SITES:
    for _node_type in ("Seaport", "Airport"):
        _node = nearest_node(s, _node_type)
        if _node:
            add_rel(s["entity_id"], "Site", "SHIPS_VIA", _node[0], "LogisticsNode",
                    note=f"Nearest {_node_type.lower()} in the same country.")

# --------------------------------------------------------------------------
# Shipments: one SHIPS_TO edge per monthly aggregate flow of one product along
# one lane. Origin and destination are Site entities, which already carry a
# location, so the flow is the relationship rather than a node hanging off two
# others. ArcGIS Knowledge is a multigraph, so a lane running six months is
# six parallel edges.
#
# Three pools, because the chain has three legs and only the first is a pure
# process-input dependency:
#   inbound  raw material / material / equipment  -> the site that consumes it
#   wafer    fab -> a packaging site its operator actually outsources to
#   device   packaging site -> the design centre of the fabless customer
# Legs two and three follow the contract chain rather than PRODUCES/REQUIRES,
# so the physical path and the commercial path agree.
# --------------------------------------------------------------------------
MONTHS = ["2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06"]
INBOUND_SHIPMENTS = 300
WAFER_SHIPMENTS = 90
DEVICE_SHIPMENTS = 60

consumers = {}
for r in rels:
    if r["relationship_type"] == "REQUIRES":
        consumers.setdefault(r["target_id"], []).append(r["source_id"])

SITE_BY_ID = {s["entity_id"]: s for s in SITES}
SITES_BY_OPERATOR = {}
for s in SITES:
    SITES_BY_OPERATOR.setdefault(s["operator_id"], []).append(s["entity_id"])
DESIGN_SITE = {s["operator_id"]: s["entity_id"] for s in SITES
               if s["site_function"] == "Design Center"}

# Tier 3 and 4 move along the contract chain instead, below.
inbound_lanes = []
for pid, dests in consumers.items():
    if PRODUCT_BY_ID[pid][2] > 2:
        continue
    for origin in produced_by.get(pid, []):
        for dest in dests:
            if origin != dest:
                inbound_lanes.append((pid, origin, dest))
rng.shuffle(inbound_lanes)

OSATS_OF = dict(OUTSOURCING)
CUSTOMERS_OF = {}
for _fabless, _foundries in FABLESS_FOUNDRY:
    for _f in _foundries:
        CUSTOMERS_OF.setdefault(_f, []).append(_fabless)

wafer_lanes = []
for fab_id, wafer_pid in FAB_OUTPUT.items():
    for osat in OSATS_OF.get(SITE_BY_ID[fab_id]["operator_id"], []):
        for pack_site in SITES_BY_OPERATOR[osat]:
            wafer_lanes.append((wafer_pid, fab_id, pack_site))
rng.shuffle(wafer_lanes)

device_lanes = []
for maker, osats in OUTSOURCING:
    for fabless in CUSTOMERS_OF.get(maker, []):
        design = DESIGN_SITE.get(fabless)
        if not design:
            continue
        for osat in osats:
            for pack_site in SITES_BY_OPERATOR[osat]:
                for device_pid in PACK_OUTPUT.get(pack_site, []):
                    device_lanes.append((device_pid, pack_site, design))
rng.shuffle(device_lanes)

shipments = []


def add_shipment(pid, origin, dest, month):
    o_site, d_site = SITE_BY_ID[origin], SITE_BY_ID[dest]
    o_iso, d_iso = o_site["country_id"][4:], d_site["country_id"][4:]
    prod = PRODUCT_BY_ID[pid]
    base = {0: 8000, 1: 45000, 2: 6, 3: 30000, 4: 900000}[prod[2]]
    # Wafers and finished devices fly when they cross a border; bulk goes by sea.
    mode = "Air" if prod[2] in (1, 3, 4) and o_iso != d_iso else (
        "Sea" if o_iso != d_iso else "Road")
    transit = ""
    if mode in ("Air", "Sea"):
        want = "Airport" if mode == "Air" else "Seaport"
        node = nearest_node(o_site, want) or nearest_node(d_site, want)
        if node:
            transit = node[0]
    shipments.append({
        "shipment_id": f"SHP-{len(shipments) + 1:04d}",
        "source_id": origin,
        "source_type": "Site",
        "relationship_type": "SHIPS_TO",
        "target_id": dest,
        "target_type": "Site",
        "product_id": pid,
        "month": month,
        "quantity": int(base * rng.uniform(0.55, 1.45)),
        "quantity_unit": prod[4],
        "transport_mode": mode,
        "transit_node_id": transit,
        "is_cross_border": o_iso != d_iso,
        "valid_from": f"{month}-01",
        "data_status": DATA_STATUS,
    })


for _lanes, _count in ((inbound_lanes, INBOUND_SHIPMENTS),
                       (wafer_lanes, WAFER_SHIPMENTS),
                       (device_lanes, DEVICE_SHIPMENTS)):
    for _i in range(_count):
        _pid, _origin, _dest = _lanes[_i % len(_lanes)]
        add_shipment(_pid, _origin, _dest, MONTHS[_i % len(MONTHS)])

# --------------------------------------------------------------------------
# openCypher query library -- the eleven agreed questions
# --------------------------------------------------------------------------
QUERIES = [
    ("Q1", "Which foundry has the highest production?",
     "Rollup of monthly wafer starts from Site to the operating Foundry.",
     "MATCH (f:Foundry)-[:OPERATES]->(s:Site)\n"
     "WHERE s.site_function = 'Fab'\n"
     "RETURN f.name AS foundry,\n"
     "       sum(s.monthly_wafer_starts_300mm_equiv) AS monthly_wafer_starts,\n"
     "       count(s) AS fab_count\n"
     "ORDER BY monthly_wafer_starts DESC"),
    ("Q2", "Show me the materials suppliers that support this foundry.",
     "One hop out from the foundry's fabs through REQUIRES, back through PRODUCES.",
     "MATCH (f:Foundry {name: $foundry_name})-[:OPERATES]->(fab:Site)\n"
     "MATCH (fab)-[:REQUIRES]->(p:Product)<-[:PRODUCES]-(plant:Site)\n"
     "MATCH (m:MaterialsSupplier)-[:OPERATES]->(plant)\n"
     "RETURN DISTINCT m.name AS supplier, collect(DISTINCT p.name) AS products"),
    ("Q3", "If this fab goes offline, which fabless customers lose capacity, and how much?",
     "Two-hop impact from a Site to the fabless customers of its operator.",
     "MATCH (fab:Site {name: $fab_name})<-[:OPERATES]-(f:Foundry)\n"
     "MATCH (fbl:FablessCompany)-[:CUSTOMER_OF]->(f)\n"
     "RETURN fbl.name AS customer,\n"
     "       fab.monthly_wafer_starts_300mm_equiv AS wafer_starts_at_risk,\n"
     "       f.name AS foundry"),
    ("Q4", "Which single supplier is a chokepoint?",
     "Derived, not flagged: products whose producing-site count is one or zero.",
     "MATCH (consumer:Site)-[:REQUIRES]->(p:Product)\n"
     "OPTIONAL MATCH (p)<-[:PRODUCES]-(supplier:Site)\n"
     "WITH p,\n"
     "     count(DISTINCT supplier) AS source_count,\n"
     "     count(DISTINCT consumer) AS dependent_sites\n"
     "WHERE source_count <= 1\n"
     "RETURN p.name AS product, source_count, dependent_sites\n"
     "ORDER BY dependent_sites DESC"),
    ("Q5", "What share of leading-edge capacity sits in one country?",
     "Leading edge is process_node_nm <= 5.",
     "MATCH (s:Site)-[:LOCATED_IN]->(:Cluster)-[:LOCATED_IN]->(c:Country)\n"
     "WHERE s.process_node_nm <= 5\n"
     "RETURN c.name AS country,\n"
     "       sum(s.monthly_wafer_starts_300mm_equiv) AS leading_edge_starts\n"
     "ORDER BY leading_edge_starts DESC"),
    ("Q6", "Which US-destined flows depend on a facility in a Group Gamma country?",
     "The core BIS question: the flow is the edge, so policy is one traversal from each end.",
     "MATCH (o:Site)-[sh:SHIPS_TO]->(d:Site)\n"
     "MATCH (o)-[:LOCATED_IN]->(:Cluster)-[:LOCATED_IN]->(oc:Country)"
     "-[:DESIGNATED_AS]->(pol:PolicyDesignation)\n"
     "MATCH (d)-[:LOCATED_IN]->(:Cluster)-[:LOCATED_IN]->(:Country {iso3: 'USA'})\n"
     "WHERE pol.name = 'Destination Group Gamma'\n"
     "RETURN oc.name AS origin_country, sh.product_id AS product,\n"
     "       d.name AS destination_site, sum(sh.quantity) AS total_quantity\n"
     "ORDER BY total_quantity DESC"),
    ("Q7", "Which fabs use export-controlled equipment, and who supplied it?",
     "ECCN as a node makes this a traversal rather than a WHERE clause.",
     "MATCH (fab:Site)-[:REQUIRES]->(p:Product)-[:CLASSIFIED_AS]"
     "->(e:ExportControlClassification)\n"
     "WHERE e.eccn_code STARTS WITH '3B'\n"
     "MATCH (p)<-[:PRODUCES]-(plant:Site)<-[:OPERATES]-(sup:EquipmentSupplier)\n"
     "RETURN fab.name AS fab, e.eccn_code AS eccn,\n"
     "       p.name AS equipment, sup.name AS supplier"),
    ("Q8", "Show everything within 250 km of this site.",
     "Spatial. ST_GeoDistance returns metres; the entity geometry must be the second argument.",
     "MATCH (s:Site)\n"
     "WHERE esri.graph.ST_GeoDistance($origin_point, s.shape) < 250000\n"
     "RETURN s.name, s.site_function, s.monthly_wafer_starts_300mm_equiv"),
    ("Q9", "Where does this company's product physically travel, wafer to finished chip?",
     "Two SHIPS_TO hops: fab to packaging site, packaging site to the customer's design "
     "centre. The contract chain and the physical chain agree by construction.",
     "MATCH (fbl:FablessCompany {name: $company_name})-[:CUSTOMER_OF]->(f:Foundry)\n"
     "MATCH (f)-[:OPERATES]->(fab:Site)-[w:SHIPS_TO]->(pack:Site)\n"
     "MATCH (pack)-[d:SHIPS_TO]->(dc:Site)<-[:OPERATES]-(fbl)\n"
     "RETURN fab.name AS fab, fab.process_node_nm AS node,\n"
     "       w.product_id AS wafer, w.transport_mode AS wafer_mode,\n"
     "       pack.name AS packaging_site,\n"
     "       d.product_id AS device, sum(d.quantity) AS device_qty\n"
     "ORDER BY device_qty DESC"),
    ("Q10", "Which controlled finished devices leave a Group Gamma country, and for whom?",
     "Only answerable once packaging sites ship devices out. Joins the flow to its ECCN "
     "through product_id in WHERE, not an inline property map: matching a node on a value "
     "bound by an earlier MATCH is standard openCypher but is not documented as supported.",
     "MATCH (pack:Site)-[sh:SHIPS_TO]->(dest:Site)\n"
     "MATCH (pack)-[:LOCATED_IN]->(:Cluster)-[:LOCATED_IN]->(oc:Country)"
     "-[:DESIGNATED_AS]->(pol:PolicyDesignation)\n"
     "MATCH (dest)-[:LOCATED_IN]->(:Cluster)-[:LOCATED_IN]->(dc:Country)\n"
     "MATCH (p:Product)-[:CLASSIFIED_AS]->(e:ExportControlClassification)\n"
     "WHERE p.entity_id = sh.product_id\n"
     "  AND pol.name = 'Destination Group Gamma'\n"
     "  AND e.eccn_code <> 'EAR99'\n"
     "RETURN oc.name AS origin_country, p.name AS device, e.eccn_code AS eccn,\n"
     "       dc.name AS destination_country, sum(sh.quantity) AS total_quantity\n"
     "ORDER BY total_quantity DESC"),
    ("Q11", "If this port closed, which flows are affected and what are the alternatives?",
     "transit_node_id carries the flow's actual port; SHIPS_VIA gives the alternatives "
     "available to the origin site.",
     "MATCH (o:Site)-[sh:SHIPS_TO]->(d:Site)\n"
     "MATCH (n:LogisticsNode)\n"
     "WHERE n.name = $port_name AND sh.transit_node_id = n.entity_id\n"
     "OPTIONAL MATCH (o)-[:SHIPS_VIA]->(alt:LogisticsNode)\n"
     "WHERE alt.entity_id <> n.entity_id\n"
     "RETURN o.name AS origin, d.name AS destination, sh.product_id AS product,\n"
     "       sh.transport_mode AS mode, sh.quantity AS quantity,\n"
     "       collect(DISTINCT alt.name) AS alternative_nodes\n"
     "ORDER BY quantity DESC"),
]

# --------------------------------------------------------------------------
# Workbook
# --------------------------------------------------------------------------
HDR_FILL = PatternFill("solid", fgColor="1F4E79")
HDR_FONT = Font(color="FFFFFF", bold=True)


def write_sheet(wb, title, headers, rows):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=c)
        cell.fill = HDR_FILL
        cell.font = HDR_FONT
        cell.alignment = Alignment(vertical="center")
    for r in rows:
        ws.append(list(r))
    ws.freeze_panes = "A2"
    for i, h in enumerate(headers, start=1):
        width = max(len(str(h)) + 2,
                    *(len(str(r[i - 1])) + 2 for r in rows[:200])) if rows else len(str(h)) + 2
        ws.column_dimensions[get_column_letter(i)].width = min(max(width, 10), 58)
    return ws


wb = Workbook()
wb.remove(wb.active)

readme_rows = [
    ("Purpose", "Synthetic semiconductor supply-chain knowledge graph for an ArcGIS Knowledge "
                "demonstration oriented to BIS supply-chain and export-control analysis."),
    ("Data status", "EVERY company, site, product, shipment, ECCN assignment and policy "
                    "designation in this workbook is INVENTED. Nothing here is a real company, "
                    "a real capacity figure, a real classification, or a real policy "
                    "determination. Do not use operationally."),
    ("Geography", "Geography is REAL. Clusters, ports, airports and countries are actual "
                  "places with actual coordinates (WGS84, X=longitude, Y=latitude)."),
    ("Country boundaries", "Join Country.iso3 to Living Atlas 'World Country Boundary' "
                           "service WOR_Boundaries_2024, layer 1 (WOR_Country), field "
                           "ISO_3DIGIT. That layer holds 651 rows for ~250 countries "
                           "(LAND_TYPE multiparts) -- dissolve on ISO_3DIGIT first."),
    ("Taiwan", "TWN is ABSENT from WOR_Country; its geometry falls inside the CHN polygon. "
               "Splice it from layer 2 (WOR_Admin) where ISO_CODE='CNTW', and erase that "
               "geometry from CHN so spatial queries do not double-count."),
    ("Production metric", "monthly_wafer_starts_300mm_equiv lives on Site, never on a company. "
                          "Company totals are a sum() rollup -- see QueryLibrary Q1."),
    ("Chokepoints", "Not flagged by an attribute. They are derived at query time from "
                    "PRODUCES/REQUIRES counts -- see QueryLibrary Q4."),
    ("Shipments", "A shipment is a RELATIONSHIP, not an entity: one SHIPS_TO edge from the "
                  "origin Site to the destination Site, carrying product, month, quantity "
                  "and transport mode. Both endpoints are already located, so a flow can be "
                  "drawn. Origin and destination are roles a Site plays in one shipment, not "
                  "types of thing. Origin and destination countries are not stored: traverse "
                  "LOCATED_IN to Cluster then Country."),
    ("Shipment legs", "The chain moves in three legs. INBOUND: materials and equipment to "
                      "the site that consumes them, derived from PRODUCES/REQUIRES. WAFER: "
                      "a fab to a packaging site its operator outsources to. DEVICE: a "
                      "packaging site to the design centre of the fabless customer. Legs two "
                      "and three follow OUTSOURCES_TO and CUSTOMER_OF, so the physical route "
                      "and the commercial relationship agree."),
    ("Load order", "Countries and Clusters, then companies, then Sites, then Products, "
                   "ExportControlClassification, PolicyDesignation, LogisticsNode, then "
                   "the Relationships sheet as directed edges, then the Shipment sheet as "
                   "SHIPS_TO edges."),
    ("Seed", f"Generated deterministically with seed {SEED}. Re-running build_workbook.py "
             f"reproduces this file exactly."),
]
write_sheet(wb, "README", ["topic", "value"], readme_rows)

entity_type_rows = [
    ("Country", "Spatial", "Polygon", "Sovereign geography; joins to Living Atlas by iso3."),
    ("Cluster", "Spatial", "Point", "Named industrial cluster. Renamed from 'Region', which "
                                    "was overloaded three ways in the source data."),
    ("Foundry", "Industry", "None", "Contract wafer manufacturer."),
    ("IDM", "Industry", "None", "Integrated device manufacturer."),
    ("FablessCompany", "Industry", "None", "Chip designer without owned fabrication."),
    ("OSAT", "Industry", "None", "Outsourced assembly and test provider."),
    ("EquipmentSupplier", "Industry", "None", "Supplier of semiconductor manufacturing equipment."),
    ("MaterialsSupplier", "Industry", "None", "Supplier of substrates, chemicals and gases."),
    ("Site", "Spatial", "Point", "Physical location. site_function distinguishes Fab, "
                                 "Packaging and Test, Equipment Plant, Materials Plant, "
                                 "Design Center. Replaces the old Fab/Facility duplication."),
    ("Product", "Industry", "None", "Traded item. The hinge of the dependency backbone."),
    ("ExportControlClassification", "Regulatory", "None", "ECCN as a node so controls are traversable."),
    ("PolicyDesignation", "Regulatory", "None", "FICTIONAL destination grouping."),
    ("LogisticsNode", "Logistics", "Point", "Seaport or airport. Merged Port and Airport."),
]
write_sheet(wb, "EntityTypes",
            ["entity_type", "category", "geometry", "definition"], entity_type_rows)

rel_type_rows = [
    ("OPERATES", "Company", "Site", "Corporate operator of a physical site."),
    ("LOCATED_IN", "Site / Cluster", "Cluster / Country", "Containment hierarchy."),
    ("PRODUCES", "Site", "Product", "Site manufactures the product."),
    ("REQUIRES", "Site", "Product", "Site consumes the product as a process input."),
    ("CUSTOMER_OF", "FablessCompany", "Foundry", "Wafer supply agreement."),
    ("OUTSOURCES_TO", "Foundry / IDM", "OSAT", "Outsourced assembly and test."),
    ("CLASSIFIED_AS", "Product", "ExportControlClassification", "Synthetic ECCN assignment."),
    ("DESIGNATED_AS", "Country", "PolicyDesignation", "Fictional destination grouping."),
    ("SHIPS_TO", "Site", "Site", "Monthly aggregate flow of one product along one lane. "
                                 "Origin and destination are the edge's endpoints, so both "
                                 "carry a location. Parallel edges are expected."),
    ("SHIPS_VIA", "Site", "LogisticsNode", "Standing access to the nearest seaport and "
                                           "nearest airport in the site's own country."),
]
write_sheet(wb, "RelationshipTypes",
            ["relationship_type", "source_types", "target_types", "definition"], rel_type_rows)

dd_rows = [
    ("entity_id", "All", "Coded stable identifier used by the Relationships sheet.", "Text"),
    ("name", "All", "Invented human-readable name.", "Text"),
    ("iso3", "Country", "ISO 3166-1 alpha-3. Join key to WOR_Country.ISO_3DIGIT.", "Text"),
    ("longitude_x", "Spatial", "WGS84 longitude.", "Double"),
    ("latitude_y", "Spatial", "WGS84 latitude.", "Double"),
    ("site_function", "Site", "Fab | Packaging and Test | Equipment Plant | Materials Plant | Design Center", "Text"),
    ("process_node_nm", "Site", "Numeric process node. NULL for non-fabs. Leading edge is <= 5.", "Integer"),
    ("monthly_wafer_starts_300mm_equiv", "Site", "Monthly wafer starts normalised to 300mm equivalent.", "Integer"),
    ("is_leading_edge", "Site", "Derived convenience flag: process_node_nm <= 5.", "Boolean"),
    ("tier", "Product", "0 raw, 1 material, 2 equipment, 3 processed wafer, 4 finished device.", "Integer"),
    ("eccn_code", "ExportControlClassification", "Classification code. Assignment is synthetic.", "Text"),
    ("shipment_id", "SHIPS_TO", "Stable identifier for one monthly aggregate flow.", "Text"),
    ("month", "SHIPS_TO", "Month the flow is aggregated over, as YYYY-MM.", "Text"),
    ("transport_mode", "SHIPS_TO", "Air | Sea | Road. Road implies same-country.", "Text"),
    ("transit_node_id", "SHIPS_TO", "LogisticsNode the flow moves through. Blank for Road. "
                                    "Traverse SHIPS_VIA to reach the node itself.", "Text"),
    ("is_cross_border", "SHIPS_TO", "Origin and destination countries differ.", "Boolean"),
    ("quantity", "SHIPS_TO / Relationships", "Aggregated monthly quantity in quantity_unit.", "Integer"),
    ("valid_from", "Relationships", "Date the relationship became effective.", "Date"),
    ("valid_to", "Relationships", "Date the relationship ended. Blank means current.", "Date"),
    ("data_status", "All", f"Always '{DATA_STATUS}'.", "Text"),
]
write_sheet(wb, "DataDictionary", ["field", "applies_to", "description", "data_type"], dd_rows)

write_sheet(wb, "Country",
            ["entity_id", "name", "iso3", "continent", "latitude_y", "longitude_x",
             "geometry_type", "boundary_source", "data_status", "notes"],
            [(f"CTY-{i}", n, i, c, la, lo, "Polygon",
              "WOR_Boundaries_2024 layer 1 (WOR_Country), ISO_3DIGIT",
              "REAL_GEOGRAPHY", note)
             for i, n, c, la, lo, note in COUNTRIES])

write_sheet(wb, "Cluster",
            ["entity_id", "name", "country_id", "iso3", "latitude_y", "longitude_x",
             "geometry_type", "data_status"],
            [(f"CLS-{code}", name, f"CTY-{iso3}", iso3, lat, lon, "Point", "REAL_GEOGRAPHY")
             for code, name, iso3, lat, lon, spread in CLUSTERS])

for sheet_name, rows, role in COMPANY_SHEETS:
    out = []
    for eid, name, cluster_code, founded, band in rows:
        cl = CLUSTER_BY_CODE[cluster_code]
        out.append((eid, name, role, f"CLS-{cluster_code}", f"CTY-{cl[2]}",
                    cl[4], cl[3], founded, band, DATA_STATUS))
    write_sheet(wb, sheet_name,
                ["entity_id", "name", "company_role", "hq_cluster_id", "hq_country_id",
                 "longitude_x", "latitude_y", "founded_year", "employee_band", "data_status"],
                out)

write_sheet(wb, "Site",
            ["entity_id", "name", "site_function", "operator_id", "operator_role",
             "cluster_id", "country_id", "longitude_x", "latitude_y", "wafer_size_mm",
             "process_node_nm", "monthly_wafer_starts_300mm_equiv", "is_leading_edge",
             "commissioned_year", "data_status"],
            [(s["entity_id"], s["name"], s["site_function"], s["operator_id"],
              s["operator_role"], s["cluster_id"], s["country_id"], s["longitude_x"],
              s["latitude_y"], s["wafer_size_mm"], s["process_node_nm"],
              s["monthly_wafer_starts_300mm_equiv"], s["is_leading_edge"],
              s["commissioned_year"], s["data_status"]) for s in SITES])

write_sheet(wb, "Product",
            ["entity_id", "name", "tier", "tier_label", "category", "quantity_unit",
             "assigned_eccn", "data_status"],
            [(pid, name, tier,
              {0: "Raw material", 1: "Material", 2: "Capital equipment",
               3: "Processed wafer", 4: "Finished device"}[tier],
              cat, unit, eccn, DATA_STATUS)
             for pid, name, tier, cat, unit, eccn in PRODUCTS])

write_sheet(wb, "ExportControlClassification",
            ["entity_id", "eccn_code", "description", "reasons_for_control", "data_status"],
            [(e[0], e[1], e[2], e[3], "SYNTHETIC_ASSIGNMENT") for e in ECCNS])

write_sheet(wb, "PolicyDesignation",
            ["entity_id", "name", "treatment", "disclaimer", "data_status"],
            [(p[0], p[1], p[2], p[3], "FICTIONAL_DESIGNATION") for p in POLICIES])

write_sheet(wb, "LogisticsNode",
            ["entity_id", "name", "node_type", "country_id", "iso3",
             "latitude_y", "longitude_x", "geometry_type", "data_status"],
            [(lid, lname, ltype, f"CTY-{liso}", liso, llat, llon, "Point", "REAL_GEOGRAPHY")
             for lid, lname, ltype, liso, llat, llon in LOGISTICS])

SHIPMENT_COLUMNS = ["shipment_id", "source_id", "source_type", "relationship_type",
                    "target_id", "target_type", "product_id", "month", "quantity",
                    "quantity_unit", "transport_mode", "transit_node_id",
                    "is_cross_border", "valid_from", "data_status"]
write_sheet(wb, "Shipment", SHIPMENT_COLUMNS,
            [tuple(s[c] for c in SHIPMENT_COLUMNS) for s in shipments])

write_sheet(wb, "Relationships",
            ["relationship_id", "source_id", "source_type", "relationship_type",
             "target_id", "target_type", "quantity", "quantity_unit",
             "valid_from", "valid_to", "data_status", "notes"],
            [(r["relationship_id"], r["source_id"], r["source_type"],
              r["relationship_type"], r["target_id"], r["target_type"],
              r["quantity"], r["quantity_unit"], r["valid_from"], r["valid_to"],
              r["data_status"], r["notes"]) for r in rels])

ws = write_sheet(wb, "QueryLibrary",
                 ["query_id", "question", "note", "opencypher"],
                 [(q[0], q[1], q[2], q[3]) for q in QUERIES])
ws.column_dimensions["D"].width = 90
for row in range(2, len(QUERIES) + 2):
    ws.cell(row=row, column=4).alignment = Alignment(wrap_text=True, vertical="top")
    ws.row_dimensions[row].height = 150

wb.save(OUT)

# --------------------------------------------------------------------------
print(f"Wrote {OUT}")
print(f"  Countries                  {len(COUNTRIES):>5}")
print(f"  Clusters                   {len(CLUSTERS):>5}")
print(f"  Companies                  {len(ALL_COMPANIES):>5}")
print(f"  Sites                      {len(SITES):>5}")
print(f"  Products                   {len(PRODUCTS):>5}")
print(f"  ECCNs                      {len(ECCNS):>5}")
print(f"  PolicyDesignations         {len(POLICIES):>5}")
print(f"  LogisticsNodes             {len(LOGISTICS):>5}")
core_entities = (len(COUNTRIES) + len(CLUSTERS) + len(ALL_COMPANIES) + len(SITES)
                 + len(PRODUCTS) + len(ECCNS) + len(POLICIES) + len(LOGISTICS))
print(f"  -- total entities          {core_entities:>5}")
ships_via = sum(1 for r in rels if r["relationship_type"] == "SHIPS_VIA")
print(f"  Relationships sheet        {len(rels):>5}")
print(f"  -- of which SHIPS_VIA      {ships_via:>5}")
print(f"  SHIPS_TO (Shipment sheet)  {len(shipments):>5}")
print(f"  -- inbound / wafer / device{INBOUND_SHIPMENTS:>3} /{WAFER_SHIPMENTS:>3} /{DEVICE_SHIPMENTS:>3}")
print(f"  -- lanes available         {len(inbound_lanes)} / {len(wafer_lanes)} / {len(device_lanes)}")
print(f"  -- total relationships     {len(rels) + len(shipments):>5}")

single_source = []
for pid, dests in consumers.items():
    n = len(set(produced_by.get(pid, [])))
    if n <= 1:
        single_source.append((PRODUCT_BY_ID[pid][1], n, len(set(dests))))
print("\nChokepoints the Q4 query will surface (product, sources, dependent sites):")
for name, n, d in sorted(single_source, key=lambda x: -x[2]):
    print(f"  {name:<34} sources={n}  dependents={d}")
