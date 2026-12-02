"""Build a joined Commerce Control List dataset.

Four sources, one join key:

  * The Commerce Country Chart (15 CFR part 738, Supplement No. 1), supplied as
    the CSV export in this folder. It says, per destination, which of the
    sixteen control columns (CB1..AT2) carry an "X".
  * The Commerce Control List (part 774, Supplement No. 1), pulled live from the
    eCFR API. Each ECCN entry carries a Control(s)/Country Chart table that
    names the column its controls point at.
  * Country Groups and License Exception names (part 740 and its Supplement
    No. 1), so every acronym in the output has a full name beside it.
  * Country polygons from the Esri Living Atlas WOR_Boundaries_2024 service,
    joined on ISO 3166-1 alpha-3.

The column identifier is the hinge: "NS Column 2" in an ECCN entry and the
"NS 2" column of the country chart are the same thing. Joining on it turns two
documents into a per-ECCN, per-destination licence answer.

Every ECCN is carried against every destination, including entries that list no
controls at all; the determination column says which case a row is. Outputs land
in ./dataset, ending in one GeoJSON that holds the whole dataset. Re-running with
the same eCFR issue date and the same country-chart CSV produces identical files.
"""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import requests
from lxml import etree

HERE = Path(__file__).parent
RAW = HERE / "raw"
OUT = HERE / "dataset"

ECFR = "https://www.ecfr.gov"
ECFR_SUPPLEMENT = (
    f"{ECFR}/current/title-15/subtitle-B/chapter-VII/subchapter-C/part-774/"
    "appendix-Supplement%20No.%201%20to%20Part%20774"
)
BIS_CCL = "https://www.bis.gov/regulations/ear/interactive-commerce-control-list"
USER_AGENT = "bis-ccl-dataset/1.0 (+https://www.ecfr.gov/developers)"

# The sixteen country-chart columns, in chart order.
CHART_COLUMNS = [
    ("CB", 1), ("CB", 2), ("CB", 3),
    ("NP", 1), ("NP", 2),
    ("NS", 1), ("NS", 2),
    ("MT", 1),
    ("RS", 1), ("RS", 2),
    ("FC", 1),
    ("CC", 1), ("CC", 2), ("CC", 3),
    ("AT", 1), ("AT", 2),
]

# Every Reason for Control the CCL uses, not only the eight that have a
# country-chart column. Names and citations are from part 742 and 738.2.
REASONS_FOR_CONTROL = {
    "AT": ("Anti-terrorism", "15 CFR 742.8, 742.9, 742.19"),
    "CB": ("Chemical and biological weapons", "15 CFR 742.2"),
    "CC": ("Crime control", "15 CFR 742.7"),
    "CW": ("Chemical Weapons Convention", "15 CFR 742.18"),
    "EI": ("Encryption items", "15 CFR 742.15"),
    "FC": ("Firearms convention", "15 CFR 742.17"),
    "MT": ("Missile technology", "15 CFR 742.5"),
    "NP": ("Nuclear nonproliferation", "15 CFR 742.3"),
    "NS": ("National security", "15 CFR 742.4"),
    "RS": ("Regional stability", "15 CFR 742.6"),
    "SI": ("Significant items", "15 CFR 742.14"),
    "SL": ("Surreptitious listening", "15 CFR 742.13"),
    "SS": ("Short supply", "15 CFR part 754"),
    "UN": ("United Nations embargo", "15 CFR 746.1(b)"),
}
REASONS = {code: REASONS_FOR_CONTROL[code][0]
           for code, _ in dict.fromkeys(CHART_COLUMNS)}

# Country Group columns carry no heading in the table for A:5 and A:6.
COUNTRY_GROUP_FALLBACK_NAMES = {
    "A:5": "Close allies and partners",
    "A:6": "Additional partners subject to targeted controls",
    "B": "Countries eligible for License Exception GBS",
}

LIVING_ATLAS = ("https://services.arcgis.com/P3ePLMYs2RVChkJx/arcgis/rest/"
                "services/WOR_Boundaries_2024/FeatureServer")
COUNTRY_LAYER = f"{LIVING_ATLAS}/1"   # WOR_Country, keyed on ISO_3DIGIT
ADMIN_LAYER = f"{LIVING_ATLAS}/2"     # WOR_Admin, keyed on ISO_CODE

# Destinations the country layer has no row for; WOR_Admin carries them as
# subdivisions of the country whose polygon therefore still contains them.
ADMIN_GEOMETRY = {
    "TWN": ("CNTW", "Taiwan is a WOR_Admin subdivision of China; the CHN "
                    "polygon here still contains it."),
    "MAC": ("CNMO", "Macau is a WOR_Admin subdivision of China; the CHN "
                    "polygon here still contains it."),
    "XKX": ("RSKM", "Kosovo is a WOR_Admin autonomous province of Serbia; the "
                    "SRB polygon here still contains it."),
}
NO_GEOMETRY = {
    "ESH": "Western Sahara is not a separate feature in WOR_Boundaries_2024; "
           "its area is carried inside Morocco.",
}

# Chart names to ISO 3166-1 alpha-3, so the dataset joins to geography.
# XKX (Kosovo) is a user-assigned code, not an ISO 3166-1 assignment.
ISO3 = {
    "Afghanistan": "AFG", "Albania": "ALB", "Algeria": "DZA", "Andorra": "AND",
    "Angola": "AGO", "Antigua and Barbuda": "ATG", "Argentina": "ARG",
    "Armenia": "ARM", "Aruba": "ABW", "Australia": "AUS", "Austria": "AUT",
    "Azerbaijan": "AZE", "Bahamas, The": "BHS", "Bahrain": "BHR",
    "Bangladesh": "BGD", "Barbados": "BRB", "Belarus": "BLR", "Belgium": "BEL",
    "Belize": "BLZ", "Benin": "BEN", "Bhutan": "BTN", "Bolivia": "BOL",
    "Bosnia and Herzegovina": "BIH", "Botswana": "BWA", "Brazil": "BRA",
    "Brunei": "BRN", "Bulgaria": "BGR", "Burkina Faso": "BFA", "Burma": "MMR",
    "Burundi": "BDI", "Cambodia": "KHM", "Cameroon": "CMR", "Canada": "CAN",
    "Cape Verde": "CPV", "Central African Republic": "CAF", "Chad": "TCD",
    "Chile": "CHL", "China": "CHN", "Colombia": "COL", "Comoros": "COM",
    "Congo (Democratic Republic of the)": "COD",
    "Congo (Republic of the)": "COG", "Costa Rica": "CRI",
    "Cote d'Ivoire": "CIV", "Croatia": "HRV", "Cuba": "CUB",
    "Cura\u00e7ao": "CUW", "Cyprus": "CYP", "Czech Republic": "CZE",
    "Denmark": "DNK", "Djibouti": "DJI", "Dominica": "DMA",
    "Dominican Republic": "DOM", "Ecuador": "ECU", "Egypt": "EGY",
    "El Salvador": "SLV", "Equatorial Guinea": "GNQ", "Eritrea": "ERI",
    "Estonia": "EST", "Eswatini": "SWZ", "Ethiopia": "ETH", "Fiji": "FJI",
    "Finland": "FIN", "France": "FRA", "Gabon": "GAB", "Gambia, The": "GMB",
    "Georgia": "GEO", "Germany": "DEU", "Ghana": "GHA", "Greece": "GRC",
    "Grenada": "GRD", "Guatemala": "GTM", "Guinea": "GIN",
    "Guinea-Bissau": "GNB", "Guyana": "GUY", "Haiti": "HTI", "Honduras": "HND",
    "Hungary": "HUN", "Iceland": "ISL", "India": "IND", "Indonesia": "IDN",
    "Iran": "IRN", "Iraq": "IRQ", "Ireland": "IRL", "Israel": "ISR",
    "Italy": "ITA", "Jamaica": "JAM", "Japan": "JPN", "Jordan": "JOR",
    "Kazakhstan": "KAZ", "Kenya": "KEN", "Kiribati": "KIR",
    "Korea, North": "PRK", "Korea, South": "KOR", "Kosovo": "XKX",
    "Kuwait": "KWT", "Kyrgyzstan": "KGZ", "Laos": "LAO", "Latvia": "LVA",
    "Lebanon": "LBN", "Lesotho": "LSO", "Liberia": "LBR", "Libya": "LBY",
    "Liechtenstein": "LIE", "Lithuania": "LTU", "Luxembourg": "LUX",
    "Macau": "MAC", "Madagascar": "MDG", "Malawi": "MWI", "Malaysia": "MYS",
    "Maldives": "MDV", "Mali": "MLI", "Malta": "MLT",
    "Marshall Islands": "MHL", "Mauritania": "MRT", "Mauritius": "MUS",
    "Mexico": "MEX", "Micronesia (Federated State of)": "FSM",
    "Moldova": "MDA", "Monaco": "MCO", "Mongolia": "MNG",
    "Montenegro": "MNE", "Morocco": "MAR", "Mozambique": "MOZ",
    "Namibia": "NAM", "Nauru": "NRU", "Nepal": "NPL", "Netherlands": "NLD",
    "New Zealand": "NZL", "Nicaragua": "NIC", "Niger": "NER",
    "Nigeria": "NGA", "North Macedonia": "MKD", "Norway": "NOR",
    "Oman": "OMN", "Pakistan": "PAK", "Palau": "PLW", "Panama": "PAN",
    "Papua New Guinea": "PNG", "Paraguay": "PRY", "Peru": "PER",
    "Philippines": "PHL", "Poland": "POL", "Portugal": "PRT", "Qatar": "QAT",
    "Romania": "ROU", "Russia": "RUS", "Rwanda": "RWA",
    "St. Kitts and Nevis": "KNA", "St. Lucia": "LCA",
    "St. Vincent and the Grenadines": "VCT", "Samoa": "WSM",
    "San Marino": "SMR", "Sao Tome and Principe": "STP",
    "Saudi Arabia": "SAU", "Senegal": "SEN", "Serbia": "SRB",
    "Seycheles": "SYC", "Sierra Leone": "SLE", "Singapore": "SGP",
    "Sint Maarten (the Dutch two-fifths of the island of Saint Martin)": "SXM",
    "Slovakia": "SVK", "Slovenia": "SVN", "Solomon Islands": "SLB",
    "Somalia": "SOM", "South Africa": "ZAF", "South Sudan, Republic of": "SSD",
    "Spain": "ESP", "Sri Lanka": "LKA", "Sudan": "SDN", "Suriname": "SUR",
    "Sweden": "SWE", "Switzerland": "CHE", "Syria": "SYR", "Taiwan": "TWN",
    "Tajikistan": "TJK", "Tanzania": "TZA", "Thailand": "THA",
    "Timor-Leste": "TLS", "Togo": "TGO", "Tonga": "TON",
    "Trinidad and Tobago": "TTO", "Tunisia": "TUN", "T\u00fcrkiye": "TUR",
    "Turkmenistan": "TKM", "Tuvalu": "TUV", "Uganda": "UGA",
    "Ukraine": "UKR", "United Arab Emirates": "ARE", "United Kingdom": "GBR",
    "Uruguay": "URY", "Uzbekistan": "UZB", "Vanuatu": "VUT",
    "Vatican City": "VAT", "Venezuela": "VEN", "Vietnam": "VNM",
    "Western Sahara": "ESH", "Yemen": "YEM", "Zambia": "ZMB",
    "Zimbabwe": "ZWE",
}

ECCN_RE = re.compile(r"^(\d[A-E]\d{3})\b\s*(.*)$", re.S)
COLUMN_REF_RE = re.compile(r"\b(CB|NP|NS|MT|RS|FC|CC|AT)\s*Column\s*([1-3])\b", re.I)
LEADING_REASON_RE = re.compile(r"^([A-Z]{2}(?:/[A-Z]{2})?)\b")
FOOTNOTE_RE = re.compile(r"^(?P<name>.*?)(?P<notes>(?:\s+\d+)+)$")
PLAIN_LABEL_RE = re.compile(r"^([A-Za-z][A-Za-z()/ .'\u2019-]{1,40}):\s*(.*)$", re.S)
# Some entries state a control in prose instead of a table row.
PROSE_CONTROL_RE = re.compile(
    r"^(CB|CW|NS|NP|MT|RS|CC|AT|EI|SI|SL|FC|UN|SS|AP)\b[^.]{0,60}?\bappl(?:y|ies)\b"
)
# The 5xx ".521" series names its column in prose rather than a table.
SHORTHAND_COLUMN_RE = re.compile(r"subject to ([A-Z]{2})\s?([1-3])\s+controls\b")

# Label lines that carry a licence exception eligibility value.
EXCEPTION_LABELS = {
    "LVS", "GBS", "CIV", "TSR", "APP", "TSU", "STA", "NAC", "ACA", "NAC/ACA",
    "AIA", "ACM", "LPP", "MEU", "ENC", "KMI",
}


# --------------------------------------------------------------------------
# eCFR fetch
# --------------------------------------------------------------------------

def latest_issue_date(title: int = 15) -> str:
    r = requests.get(f"{ECFR}/api/versioner/v1/titles",
                     headers={"User-Agent": USER_AGENT}, timeout=60)
    r.raise_for_status()
    for t in r.json()["titles"]:
        if t["number"] == title:
            return t["latest_issue_date"]
    raise RuntimeError(f"title {title} not found in eCFR titles index")


def fetch_part_774(issue_date: str, refresh: bool = False) -> bytes:
    return _fetch_part("774", issue_date, refresh)


def _fetch_part(part: str, issue_date: str, refresh: bool = False) -> bytes:
    RAW.mkdir(parents=True, exist_ok=True)
    cached = RAW / f"title-15-part-{part}_{issue_date}.xml"
    if cached.exists() and not refresh:
        return cached.read_bytes()
    r = requests.get(
        f"{ECFR}/api/versioner/v1/full/{issue_date}/title-15.xml",
        params={"chapter": "VII", "subchapter": "C", "part": part},
        headers={"User-Agent": USER_AGENT},
        timeout=300,
    )
    r.raise_for_status()
    cached.write_bytes(r.content)
    return r.content


def fetch_license_exceptions(issue_date: str) -> dict:
    """Part 740 section headings name each exception and its code in brackets,
    e.g. 'Shipments of limited value (LVS).'"""
    r = requests.get(
        f"{ECFR}/api/versioner/v1/structure/{issue_date}/title-15.json",
        headers={"User-Agent": USER_AGENT}, timeout=180,
    )
    r.raise_for_status()

    sections: list[tuple[str, str]] = []

    def walk(node):
        if node.get("type") == "section":
            sections.append((node.get("identifier") or "",
                             node.get("label_description") or ""))
        for child in node.get("children") or []:
            walk(child)

    walk(r.json())

    out: dict[str, tuple[str, str]] = {}
    for ident, label in sections:
        if not ident.startswith("740."):
            continue
        for code in re.findall(r"\(([A-Z]{3})\)", label):
            name = re.sub(r"\s*\([A-Z]{3}\)", "", label).strip(" .")
            name = re.sub(r"^License Exception\s+", "", name)
            out[code] = (name, f"15 CFR {ident}")
    return out


# --------------------------------------------------------------------------
# Country Groups (Supplement No. 1 to Part 740)
# --------------------------------------------------------------------------

def _normalise(name: str) -> str:
    n = name.lower().replace("&", "and").replace("\u2019", "'")
    n = re.sub(r"\s*\(.*?\)\s*", " ", n)
    n = re.sub(r",\s*the\b", "", n)
    n = re.sub(r"^the\b", "", n)
    n = re.sub(r"[^a-z' ]", " ", n)
    return " ".join(n.split())


# Spellings the EAR uses inconsistently between its own supplements.
NAME_ALIASES = {
    "cote d'lvoire": "CIV", "cote d'ivoire": "CIV", "ivory coast": "CIV",
    "china people's republic of": "CHN", "china": "CHN",
    "macedonia the former yugoslav republic of": "MKD",
    "macedonia": "MKD", "north macedonia": "MKD",
    "swaziland": "SWZ", "eswatini": "SWZ",
    "turkey": "TUR", "turkiye": "TUR", "t\u00fcrkiye": "TUR",
    "seycheles": "SYC", "seychelles": "SYC",
    "korea north": "PRK", "north korea": "PRK",
    "korea south": "KOR", "south korea": "KOR", "republic of korea": "KOR",
    "russia": "RUS", "russian federation": "RUS",
    "burma": "MMR", "myanmar": "MMR",
    "micronesia federated states of": "FSM",
    "micronesia federated state of": "FSM", "micronesia": "FSM",
    "south sudan republic of": "SSD", "south sudan": "SSD",
    "st kitts and nevis": "KNA", "saint kitts and nevis": "KNA",
    "st lucia": "LCA", "saint lucia": "LCA",
    "st vincent and the grenadines": "VCT",
    "saint vincent and the grenadines": "VCT",
    "sao tome and principe": "STP",
    "cape verde": "CPV", "cabo verde": "CPV",
    "holy see": "VAT", "vatican city": "VAT",
    "east timor": "TLS", "timor leste": "TLS", "timor-leste": "TLS",
    "congo democratic republic of": "COD",
    "congo republic of": "COG",
    "bosnia and herzegovina": "BIH",
    "czechia": "CZE", "czech republic": "CZE",
    "laos": "LAO", "lao people's democratic republic": "LAO",
    "brunei": "BRN", "brunei darussalam": "BRN",
    "curacao": "CUW", "cura\u00e7ao": "CUW",
    "sint maarten": "SXM",
}


def _iso3_for(name: str, chart_lookup: dict) -> str:
    key = _normalise(name)
    if key in NAME_ALIASES:
        return NAME_ALIASES[key]
    return chart_lookup.get(key, "")


def parse_country_groups(xml: bytes, chart_lookup: dict) -> tuple[dict, dict, list]:
    """Returns (iso3 -> set of group codes, group code -> name, unmatched)."""
    root = etree.fromstring(xml)
    supplement = next(
        d for d in root.iter("DIV9")
        if (d.get("N") or "").startswith("Supplement No. 1 to Part 740")
    )
    for br in supplement.iter("br"):
        br.tail = BR + (br.tail or "")

    members: dict[str, set] = defaultdict(set)
    names: dict[str, str] = {}
    unmatched: list[str] = []

    def record(raw_name: str, code: str) -> None:
        iso3 = _iso3_for(raw_name, chart_lookup)
        if iso3:
            members[iso3].add(code)
        elif _normalise(raw_name) != "united states":
            # The US is an origin, not a country-chart destination.
            unmatched.append(f"{raw_name} ({code})")

    for el in supplement:
        if el.tag == "SCOL2":
            # Country Group B is a plain list rather than a table.
            for li in el.iter("LI"):
                record(_text(li), "B")
            names["B"] = COUNTRY_GROUP_FALLBACK_NAMES["B"]
            continue

        for table in el.iter("TABLE"):
            headers = [_lines(th) for th in table.iter("TH")]
            codes: list[str] = []
            for parts in headers:
                m = re.match(r"^\[([A-E]:? ?\d?)\]$", parts[0].strip())
                if not m:
                    codes.append("")
                    continue
                code = m.group(1).replace(" ", "")
                if ":" not in code and len(code) > 1:
                    code = f"{code[0]}:{code[1:]}"
                codes.append(code)
                label = " ".join(p for p in parts[1:] if p).strip()
                label = re.sub(r"\s*\d+$", "", label).strip()
                names[code] = label or COUNTRY_GROUP_FALLBACK_NAMES.get(code, "")
            if not any(codes):
                continue
            for tr in table.iter("TR"):
                tds = tr.findall("TD")
                if not tds:
                    continue
                country = _text(tds[0])
                if not country:
                    continue
                for idx, code in enumerate(codes):
                    if not code or idx >= len(tds):
                        continue
                    if _text(tds[idx]).upper() == "X":
                        record(country, code)

    return dict(members), names, sorted(set(unmatched))


# --------------------------------------------------------------------------
# Living Atlas geometry
# --------------------------------------------------------------------------

def _query_geojson(layer: str, where: str, offset: float) -> list[dict]:
    r = requests.get(f"{layer}/query", params={
        "where": where,
        "outFields": "*",
        "returnGeometry": "true",
        "outSR": 4326,
        "maxAllowableOffset": offset,
        "geometryPrecision": 5,
        "f": "geojson",
    }, timeout=600)
    r.raise_for_status()
    return r.json().get("features", [])


def _as_multipolygon(features: list[dict], min_part_deg: float) -> dict | None:
    """Countries arrive as several rows (mainland plus islands); concatenate
    them into one MultiPolygon. Islets below min_part_deg across are dropped,
    except that the largest part of a country is always kept."""
    polygons: list = []
    for f in features:
        geom = f.get("geometry") or {}
        if geom.get("type") == "Polygon":
            polygons.append(geom["coordinates"])
        elif geom.get("type") == "MultiPolygon":
            polygons.extend(geom["coordinates"])
    if not polygons:
        return None

    def span(polygon) -> float:
        ring = polygon[0]
        xs = [p[0] for p in ring]
        ys = [p[1] for p in ring]
        return max(max(xs) - min(xs), max(ys) - min(ys))

    if min_part_deg > 0:
        kept = [p for p in polygons if span(p) >= min_part_deg]
        polygons = kept or [max(polygons, key=span)]
    return {"type": "MultiPolygon", "coordinates": polygons}


def fetch_geometry(iso3s: list[str], offset: float, min_part_deg: float,
                   verbose: bool = True) -> dict:
    """Returns iso3 -> {geometry, attributes, source, note}."""
    out: dict[str, dict] = {}

    from_country = [i for i in iso3s if i not in ADMIN_GEOMETRY and i not in NO_GEOMETRY]
    for i in range(0, len(from_country), 40):
        chunk = from_country[i:i + 40]
        where = "ISO_3DIGIT IN ({})".format(",".join(f"'{c}'" for c in chunk))
        grouped: dict[str, list] = defaultdict(list)
        for f in _query_geojson(COUNTRY_LAYER, where, offset):
            grouped[f["properties"]["ISO_3DIGIT"]].append(f)
        for iso3, feats in grouped.items():
            props = feats[0]["properties"]
            out[iso3] = {
                "geometry": _as_multipolygon(feats, min_part_deg),
                "name": props.get("NAME") or "",
                "long_name": props.get("LONG_NAME") or "",
                "iso2": props.get("ISO_2DIGIT") or "",
                "continent": props.get("CONTINENT") or "",
                "source": "WOR_Country (ISO_3DIGIT)",
                "note": "",
            }
        if verbose:
            print(f"  geometry {min(i + 40, len(from_country))}/{len(from_country)}")

    for iso3, (admin_code, note) in ADMIN_GEOMETRY.items():
        if iso3 not in iso3s:
            continue
        feats = _query_geojson(ADMIN_LAYER, f"ISO_CODE = '{admin_code}'", offset)
        props = feats[0]["properties"] if feats else {}
        out[iso3] = {
            "geometry": _as_multipolygon(feats, min_part_deg),
            "name": props.get("NAME") or "",
            "long_name": "",
            "iso2": "",
            "continent": props.get("CONTINENT") or "",
            "source": f"WOR_Admin (ISO_CODE={admin_code})",
            "note": note,
        }

    for iso3, note in NO_GEOMETRY.items():
        if iso3 in iso3s:
            out[iso3] = {"geometry": None, "name": "", "long_name": "",
                         "iso2": "", "continent": "", "source": "", "note": note}

    overlaps = {
        "CHN": "This polygon still contains Taiwan and Macau, which the "
               "country chart treats as separate destinations.",
        "SRB": "This polygon still contains Kosovo, which the country chart "
               "treats as a separate destination.",
        "MAR": "This polygon still contains Western Sahara, which the country "
               "chart treats as a separate destination.",
    }
    for iso3, note in overlaps.items():
        if iso3 in out and not out[iso3]["note"]:
            out[iso3]["note"] = note

    return out


# --------------------------------------------------------------------------
# Country chart
# --------------------------------------------------------------------------

@dataclass
class Destination:
    name: str
    iso3: str
    footnotes: str
    embargo_note: str
    cells: dict = field(default_factory=dict)  # ("NS", 1) -> bool
    groups: set = field(default_factory=set)   # Country Group codes


def parse_country_chart(path: Path) -> list[Destination]:
    """The CSV export has a three-row header; row 3 holds the column codes."""
    text = path.read_text(encoding="cp1252")
    rows = list(csv.reader(text.splitlines()))

    header_idx = next(
        i for i, r in enumerate(rows[:10])
        if any(re.fullmatch(r"[A-Z]{2} ?\d", c.strip()) for c in r)
    )
    codes: list[tuple[str, int] | None] = [None]  # column 0 is the country name
    for cell in rows[header_idx][1:]:
        m = re.fullmatch(r"([A-Z]{2}) ?(\d)", cell.strip())
        codes.append((m.group(1), int(m.group(2))) if m else None)

    parsed = [c for c in codes if c]
    if parsed != CHART_COLUMNS:
        raise SystemExit(f"unexpected country-chart columns: {parsed}")

    out: list[Destination] = []
    for row in rows[header_idx + 1:]:
        raw_name = (row[0] if row else "").strip()
        if not raw_name:
            continue

        m = FOOTNOTE_RE.match(raw_name)
        name = (m.group("name") if m else raw_name).strip()
        footnotes = " ".join((m.group("notes") if m else "").split())

        # Embargoed destinations carry a cross-reference instead of X marks.
        first = row[1].strip() if len(row) > 1 else ""
        embargo = first if first.lower().startswith("see ") else ""

        dest = Destination(
            name=name,
            iso3=ISO3.get(name, ""),
            footnotes=footnotes,
            embargo_note=embargo,
        )
        for idx, code in enumerate(codes):
            if code is None:
                continue
            value = row[idx].strip() if idx < len(row) else ""
            dest.cells[code] = value.upper() == "X"
        out.append(dest)

    missing = [d.name for d in out if not d.iso3]
    if missing:
        print(f"  warning: no ISO3 for {missing}", file=sys.stderr)
    return out


# --------------------------------------------------------------------------
# Commerce Control List
# --------------------------------------------------------------------------

@dataclass
class Control:
    seq: int
    control_text: str
    country_chart_text: str
    reason_code: str
    chart_reason: str
    chart_column: int | None


@dataclass
class Entry:
    eccn: str
    heading: str
    category: str
    category_title: str
    product_group: str
    product_group_title: str
    reason_for_control: str = ""
    related_controls: str = ""
    related_definitions: str = ""
    items: str = ""
    license_requirement_notes: list = field(default_factory=list)
    license_exceptions: dict = field(default_factory=dict)
    controls: list = field(default_factory=list)
    notes: list = field(default_factory=list)

    def add_control(self, text: str, chart_text: str = "") -> None:
        reason = LEADING_REASON_RE.match(text)
        m = COLUMN_REF_RE.search(chart_text or text)
        self.controls.append(Control(
            seq=len(self.controls) + 1,
            control_text=text,
            country_chart_text=chart_text,
            reason_code=reason.group(1) if reason else "",
            chart_reason=m.group(1).upper() if m else "",
            chart_column=int(m.group(2)) if m else None,
        ))


# A <br/> inside a control-table cell stacks two separate controls in one cell.
# Mark the break so the pair can be split apart again.
BR = "\u2016"


def _text(el) -> str:
    return " ".join("".join(el.itertext()).replace(BR, " ").split())


def _lines(el) -> list[str]:
    raw = "".join(el.itertext())
    return [" ".join(part.split()) for part in raw.split(BR)]


def _is_heading(el) -> re.Match | None:
    """An ECCN heading is a bolded block whose text opens with the number."""
    if el.tag not in ("FP-2", "FP-1", "FP", "P"):
        return None
    if el.find("B") is None:
        return None
    return ECCN_RE.match(_text(el))


def _label_of(el) -> tuple[str, str] | None:
    """FP lines are '<I>Label:</I> value', but some entries leave the label
    unwrapped. Returns (label, value)."""
    if el.tag not in ("FP-1", "FP", "FP-2", "P"):
        return None
    first = el.find("I") if el.find("I") is not None else el.find("E")
    if first is not None:
        label = _text(first).rstrip(":").strip()
        if label and len(label) <= 60:
            full = _text(el)
            value = full[len(_text(first)):].lstrip(" :").strip()
            # Some entries wrap the label and its value together in one <I>.
            if not value and ":" in label:
                label, _, value = label.partition(":")
            return label.strip(), value.strip()
    m = PLAIN_LABEL_RE.match(_text(el))
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return None


def parse_ccl(xml: bytes) -> list[Entry]:
    root = etree.fromstring(xml)
    supplement = next(
        d for d in root.iter("DIV9")
        if (d.get("N") or "").startswith("Supplement No. 1 to Part 774")
    )
    for br in supplement.iter("br"):
        br.tail = BR + (br.tail or "")

    entries: list[Entry] = []
    category = category_title = product_group = product_group_title = ""
    current: Entry | None = None
    in_items = False

    for el in supplement:
        if el.tag == "HD1":
            heading = _text(el)
            m = re.match(r"^Category\s+(\d)\s*[\u2014\-\u2013]\s*(.*)$", heading)
            if m:
                category, category_title = m.group(1), m.group(2).strip()
                product_group = product_group_title = ""
            else:
                g = re.match(r"^([A-E])\.\s*(.*)$", heading)
                if g:
                    product_group, product_group_title = g.group(1), g.group(2).strip()
            continue

        head = _is_heading(el)
        if head:
            current = Entry(
                eccn=head.group(1),
                heading=_text(el),
                category=category,
                category_title=category_title,
                product_group=product_group,
                product_group_title=product_group_title,
            )
            entries.append(current)
            in_items = False
            continue

        if current is None:
            continue

        if el.tag == "DIV":
            for table in el.iter("TABLE"):
                header = " ".join(_text(th) for th in table.iter("TH"))
                if "Control" not in header or "Country" not in header:
                    continue
                for tr in table.iter("TR"):
                    tds = tr.findall("TD")
                    if not tds or not _text(tds[0]):
                        continue
                    controls = _lines(tds[0])
                    charts = _lines(tds[1]) if len(tds) > 1 else [""]
                    # One cell may stack several controls against the same
                    # number of chart cells; otherwise treat the cell as one.
                    if len(controls) != len(charts):
                        controls, charts = [_text(tds[0])], [
                            _text(tds[1]) if len(tds) > 1 else ""
                        ]
                    for control_text, chart_text in zip(controls, charts):
                        if control_text:
                            current.add_control(control_text, chart_text)
            in_items = False
            continue

        labelled = _label_of(el)
        if labelled:
            label, value = labelled
            key = label.lower().rstrip(":")
            if key in ("reason for control", "reasons for control"):
                current.reason_for_control = value
                in_items = False
                continue
            if key in ("control(s)", "controls", "control"):
                if value:
                    current.add_control(value)
                in_items = False
                continue
            if key in ("related controls", "related control"):
                current.related_controls = value
                in_items = False
                continue
            if key in ("related definitions", "related definition"):
                current.related_definitions = value
                in_items = False
                continue
            if key == "items":
                current.items = value
                in_items = True
                continue
            if key.startswith(("license requirement", "reporting requirement")):
                current.license_requirement_notes.append(f"{label}: {value}")
                in_items = False
                continue
            if label.upper() in EXCEPTION_LABELS:
                current.license_exceptions[label.upper()] = value
                in_items = False
                continue

        body = _text(el)
        if not body:
            continue
        # An unrecognised label may just be a lead-in, as in
        # "<I>Country Chart.</I> AT applies to entire entry."
        candidate = labelled[1] if labelled else body
        if in_items:
            current.items = f"{current.items}\n{body}".strip()
        elif PROSE_CONTROL_RE.match(candidate):
            current.add_control(candidate)
        else:
            current.notes.append(body)

    # A handful of entries name their column only in prose, e.g.
    # "0A521 commodities are subject to RS1 controls".
    for e in entries:
        if e.controls:
            continue
        for note in e.notes:
            m = SHORTHAND_COLUMN_RE.search(note)
            if m:
                e.add_control(note, f"{m.group(1)} Column {m.group(2)}")
                break

    return entries


# --------------------------------------------------------------------------
# Join and write
# --------------------------------------------------------------------------

DETERMINATIONS = {
    "embargo_see_part_746":
        "Destination is embargoed. The country chart does not decide this; "
        "see part 746 (and \u00a7 742.19 for North Korea).",
    "license_required":
        "At least one control on this ECCN points at a country-chart column "
        "that carries an X for this destination.",
    "no_license_required_by_country_chart":
        "Every control on this ECCN points at a country-chart column that is "
        "blank for this destination.",
    "not_determined_by_country_chart":
        "This ECCN has controls, but none of them resolve to a country-chart "
        "column: they name a Country Group, a worldwide scope, or another "
        "part of the EAR.",
    "no_controls_listed":
        "The entry lists no Control(s) at all. It is an ITAR cross-reference "
        "or an emptied Wassenaar placeholder; see the notes column.",
}


def write_csv(path: Path, fieldnames: list[str], rows) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=fieldnames)
        w.writeheader()
        for row in rows:
            w.writerow(row)
            n += 1
    return n


def column_field(code: str, col: int) -> str:
    return f"{code.lower()}_{col}"


def group_field(code: str) -> str:
    return "cg_" + code.lower().replace(":", "_")


def reason_names(codes) -> str:
    return "|".join(REASONS_FOR_CONTROL.get(c, (c, ""))[0] for c in codes)


def split_reason_codes(text: str) -> list[str]:
    """'NS, RS, MT, NP, AT' -> ['NS','RS','MT','NP','AT']."""
    return [c for c in re.findall(r"\b[A-Z]{2}\b", text or "")
            if c in REASONS_FOR_CONTROL]


def canonical_titles(entries, code_attr: str, title_attr: str) -> dict:
    """The same category or product group is headed slightly differently in
    each category; keep the wording that appears most often."""
    seen: dict[str, Counter] = defaultdict(Counter)
    for e in entries:
        code = getattr(e, code_attr)
        if code:
            seen[code][getattr(e, title_attr)] += 1
    return {code: titles.most_common(1)[0][0] for code, titles in seen.items()}


def determine(entry: "Entry", dest: "Destination") -> dict:
    chart = [c for c in entry.controls if c.chart_column]
    matched = [c for c in chart
               if dest.cells.get((c.chart_reason, c.chart_column), False)]

    if dest.embargo_note:
        determination = "embargo_see_part_746"
    elif matched:
        determination = "license_required"
    elif chart:
        determination = "no_license_required_by_country_chart"
    elif entry.controls:
        determination = "not_determined_by_country_chart"
    else:
        determination = "no_controls_listed"

    codes = sorted({f"{c.chart_reason}{c.chart_column}" for c in matched})
    reasons = sorted({c.chart_reason for c in matched})
    return {
        "determination": determination,
        "license_required_by_country_chart": determination == "license_required",
        "control_codes": "|".join(codes),
        "reason_codes": "|".join(reasons),
        "reason_names": reason_names(reasons),
        "n_chart_controls": len(chart),
        "n_chart_controls_matched": len(matched),
        "n_non_chart_controls": len(entry.controls) - len(chart),
    }


def build_geojson(entries, destinations, geometry, acronyms, group_names,
                  manifest, path: Path) -> None:
    categories = canonical_titles(entries, "category", "category_title")
    product_groups = canonical_titles(entries, "product_group",
                                      "product_group_title")
    features = []
    for d in destinations:
        geo = geometry.get(d.iso3, {})
        marked = [f"{c}{n}" for (c, n), v in d.cells.items() if v]

        props = {
            "country_name": d.name,
            "iso3": d.iso3,
            "iso2": geo.get("iso2", ""),
            "living_atlas_name": geo.get("name", ""),
            "living_atlas_long_name": geo.get("long_name", ""),
            "continent": geo.get("continent", ""),
            "country_chart_footnotes": d.footnotes,
            "embargoed": 1 if d.embargo_note else 0,
            "embargo_note": d.embargo_note,
            "columns_marked_x": "|".join(marked),
            "columns_marked_x_names": "|".join(
                f"{REASONS[c[:2]]} column {c[2:]}" for c in marked
            ),
            "n_columns_marked_x": len(marked),
            "country_groups": "|".join(sorted(d.groups)),
            "country_group_names": "|".join(
                f"{g} {group_names.get(g, '')}".strip() for g in sorted(d.groups)
            ),
            "geometry_source": geo.get("source", ""),
            "geometry_note": geo.get("note", ""),
        }
        for code, col in CHART_COLUMNS:
            props[column_field(code, col)] = 1 if d.cells[(code, col)] else 0
        for code in sorted(group_names):
            props[group_field(code)] = 1 if code in d.groups else 0

        determinations = []
        counts = defaultdict(int)
        by_reason = defaultdict(int)
        for e in entries:
            row = determine(e, d)
            counts[row["determination"]] += 1
            for reason in filter(None, row["reason_codes"].split("|")):
                by_reason[reason] += 1
            determinations.append({
                "eccn": e.eccn,
                "determination": row["determination"],
                "control_codes": row["control_codes"],
            })

        props["n_eccns_total"] = len(entries)
        for key in DETERMINATIONS:
            props[f"n_eccns_{key}"] = counts[key]
        props["n_eccns_license_required"] = (
            counts["license_required"] + counts["embargo_see_part_746"]
        )
        props["pct_eccns_license_required"] = round(
            100 * props["n_eccns_license_required"] / len(entries), 1
        )
        for code in REASONS:
            props[f"n_eccns_{code.lower()}"] = by_reason[code]
        props["eccn_determinations"] = determinations

        features.append({
            "type": "Feature",
            "id": d.iso3 or d.name,
            "geometry": geo.get("geometry"),
            "properties": props,
        })

    collection = {
        "type": "FeatureCollection",
        "name": "bis_commerce_control_list_country_chart",
        "crs": {"type": "name",
                "properties": {"name": "urn:ogc:def:crs:OGC:1.3:CRS84"}},
        "metadata": manifest,
        "lookups": {
            "acronyms": acronyms,
            "determinations": [
                {"determination": k, "meaning": v}
                for k, v in DETERMINATIONS.items()
            ],
            "country_chart_columns": [
                {"control_code": f"{c}{n}", "reason_code": c,
                 "reason_name": REASONS[c], "chart_column": n,
                 "property": column_field(c, n)}
                for c, n in CHART_COLUMNS
            ],
            "country_groups": [
                {"group_code": g, "group_name": group_names[g],
                 "property": group_field(g)}
                for g in sorted(group_names)
            ],
            "ccl_categories": [
                {"category": c, "category_title": t}
                for c, t in sorted(categories.items())
            ],
            "ccl_product_groups": [
                {"product_group": p, "product_group_title": t}
                for p, t in sorted(product_groups.items())
            ],
        },
        "eccn_catalog": [
            {
                "eccn": e.eccn,
                "category": e.category,
                "category_title": e.category_title,
                "product_group": e.product_group,
                "product_group_title": e.product_group_title,
                "heading": e.heading,
                "reason_for_control": e.reason_for_control,
                "reason_codes": split_reason_codes(e.reason_for_control),
                "reason_names": [
                    REASONS_FOR_CONTROL[c][0]
                    for c in split_reason_codes(e.reason_for_control)
                ],
                "country_chart_columns": sorted({
                    f"{c.chart_reason}{c.chart_column}"
                    for c in e.controls if c.chart_column
                }),
                "controls": [
                    {
                        "seq": c.seq,
                        "reason_code": c.reason_code,
                        "reason_name": REASONS_FOR_CONTROL.get(
                            c.reason_code, ("", ""))[0],
                        "control_text": c.control_text,
                        "country_chart_text": c.country_chart_text,
                        "control_code": (f"{c.chart_reason}{c.chart_column}"
                                         if c.chart_column else ""),
                    }
                    for c in e.controls
                ],
                "license_exceptions": e.license_exceptions,
                "license_requirement_notes": e.license_requirement_notes,
                "related_controls": e.related_controls,
                "related_definitions": e.related_definitions,
                "items": e.items,
                "notes": e.notes,
                "bis_interactive_ccl_url":
                    f"{BIS_CCL}?isExpanded=&category=&keyword={e.eccn}",
                "ecfr_url": ECFR_SUPPLEMENT,
            }
            for e in entries
        ],
        "features": features,
    }

    with path.open("w", encoding="utf-8") as fh:
        json.dump(collection, fh, ensure_ascii=False, separators=(",", ":"))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--country-chart",
        type=Path,
        default=HERE / "09_28_2026_country_chart_export.csv",
        help="CSV export of Supplement No. 1 to Part 738",
    )
    ap.add_argument("--issue-date", help="eCFR title 15 issue date (default: latest)")
    ap.add_argument("--refresh", action="store_true", help="ignore the cached eCFR XML")
    ap.add_argument("--no-geojson", action="store_true",
                    help="skip the Living Atlas fetch and the GeoJSON")
    ap.add_argument("--simplify", type=float, default=0.01,
                    help="maxAllowableOffset in degrees for country polygons")
    ap.add_argument("--min-part-deg", type=float, default=0.02,
                    help="drop islets smaller than this across; 0 keeps every "
                         "part. The largest part is always kept.")
    args = ap.parse_args()

    issue_date = args.issue_date or latest_issue_date()
    print(f"eCFR title 15 issue date: {issue_date}")

    destinations = parse_country_chart(args.country_chart)
    print(f"destinations:       {len(destinations)}")

    entries = parse_ccl(fetch_part_774(issue_date, args.refresh))
    print(f"ECCN entries:       {len(entries)}")

    exceptions = fetch_license_exceptions(issue_date)
    print(f"license exceptions: {len(exceptions)}")

    chart_lookup = {_normalise(name): iso3 for name, iso3 in ISO3.items()}
    groups, group_names, unmatched = parse_country_groups(
        _fetch_part("740", issue_date, args.refresh), chart_lookup
    )
    for d in destinations:
        d.groups = groups.get(d.iso3, set())
    print(f"country groups:     {len(group_names)} "
          f"({sum(len(v) for v in groups.values())} memberships)")
    if unmatched:
        print(f"  not on the country chart: {unmatched}", file=sys.stderr)

    OUT.mkdir(parents=True, exist_ok=True)
    counts: dict[str, int] = {}

    # ---- lookups -------------------------------------------------------
    acronyms = []
    for code, col in CHART_COLUMNS:
        acronyms.append({
            "kind": "country_chart_column",
            "code": f"{code}{col}",
            "name": f"{REASONS[code]} column {col}",
            "ear_reference": "15 CFR part 738, Supplement No. 1",
            "property": column_field(code, col),
        })
    for code, (name, ref) in sorted(REASONS_FOR_CONTROL.items()):
        acronyms.append({"kind": "reason_for_control", "code": code,
                         "name": name, "ear_reference": ref, "property": ""})
    for code, (name, ref) in sorted(exceptions.items()):
        acronyms.append({"kind": "license_exception", "code": code,
                         "name": name, "ear_reference": ref, "property": ""})
    for code in sorted(group_names):
        acronyms.append({"kind": "country_group", "code": code,
                         "name": group_names[code],
                         "ear_reference": "15 CFR part 740, Supplement No. 1",
                         "property": group_field(code)})
    for cat, title in sorted(canonical_titles(
            entries, "category", "category_title").items()):
        acronyms.append({"kind": "ccl_category", "code": cat, "name": title,
                         "ear_reference": "15 CFR part 774, Supplement No. 1",
                         "property": ""})
    for pg, title in sorted(canonical_titles(
            entries, "product_group", "product_group_title").items()):
        acronyms.append({"kind": "ccl_product_group", "code": pg, "name": title,
                         "ear_reference": "15 CFR part 774, Supplement No. 1",
                         "property": ""})
    counts["acronyms.csv"] = write_csv(
        OUT / "acronyms.csv",
        ["kind", "code", "name", "ear_reference", "property"],
        acronyms,
    )

    # ---- geometry ------------------------------------------------------
    geometry: dict = {}
    if not args.no_geojson:
        print("fetching Living Atlas country polygons...")
        geometry = fetch_geometry([d.iso3 for d in destinations if d.iso3],
                                  args.simplify, args.min_part_deg)
        no_geom = [d.iso3 for d in destinations
                   if not (geometry.get(d.iso3) or {}).get("geometry")]
        print(f"  polygons: {len(destinations) - len(no_geom)}/{len(destinations)}"
              f"  without geometry: {no_geom}")

    # ---- destinations --------------------------------------------------
    def destination_rows():
        for d in destinations:
            geo = geometry.get(d.iso3, {})
            marked = [f"{c}{n}" for (c, n), v in d.cells.items() if v]
            row = {
                "country_name": d.name,
                "iso3": d.iso3,
                "iso2": geo.get("iso2", ""),
                "living_atlas_name": geo.get("name", ""),
                "living_atlas_long_name": geo.get("long_name", ""),
                "continent": geo.get("continent", ""),
                "country_chart_footnotes": d.footnotes,
                "embargoed": int(bool(d.embargo_note)),
                "embargo_note": d.embargo_note,
                "columns_marked_x": "|".join(marked),
                "columns_marked_x_names": "|".join(
                    f"{REASONS[c[:2]]} column {c[2:]}" for c in marked),
                "n_columns_marked_x": len(marked),
                "country_groups": "|".join(sorted(d.groups)),
                "country_group_names": "|".join(
                    f"{g} {group_names.get(g, '')}".strip()
                    for g in sorted(d.groups)),
                "geometry_source": geo.get("source", ""),
                "geometry_note": geo.get("note", ""),
            }
            for code, col in CHART_COLUMNS:
                row[column_field(code, col)] = int(d.cells[(code, col)])
            for code in sorted(group_names):
                row[group_field(code)] = int(code in d.groups)
            yield row

    destination_fields = (
        ["country_name", "iso3", "iso2", "living_atlas_name",
         "living_atlas_long_name", "continent", "country_chart_footnotes",
         "embargoed", "embargo_note", "columns_marked_x",
         "columns_marked_x_names", "n_columns_marked_x", "country_groups",
         "country_group_names", "geometry_source", "geometry_note"]
        + [column_field(c, n) for c, n in CHART_COLUMNS]
        + [group_field(g) for g in sorted(group_names)]
    )
    counts["destinations.csv"] = write_csv(
        OUT / "destinations.csv", destination_fields, destination_rows()
    )

    counts["country_chart_cells.csv"] = write_csv(
        OUT / "country_chart_cells.csv",
        ["country_name", "iso3", "control_code", "reason_code", "reason_name",
         "chart_column", "license_required", "basis", "country_chart_footnotes"],
        [
            {
                "country_name": d.name,
                "iso3": d.iso3,
                "control_code": f"{code}{col}",
                "reason_code": code,
                "reason_name": REASONS[code],
                "chart_column": col,
                "license_required": d.embargo_note != "" or d.cells[(code, col)],
                "basis": "embargo_see_part_746" if d.embargo_note
                         else ("country_chart_x" if d.cells[(code, col)] else "none"),
                "country_chart_footnotes": d.footnotes,
            }
            for d in destinations
            for code, col in CHART_COLUMNS
        ],
    )

    counts["country_groups.csv"] = write_csv(
        OUT / "country_groups.csv",
        ["country_name", "iso3", "group_code", "group_name", "member"],
        [
            {
                "country_name": d.name,
                "iso3": d.iso3,
                "group_code": g,
                "group_name": group_names[g],
                "member": int(g in d.groups),
            }
            for d in destinations
            for g in sorted(group_names)
        ],
    )

    # ---- ECCNs ---------------------------------------------------------
    counts["eccns.csv"] = write_csv(
        OUT / "eccns.csv",
        ["eccn", "category", "category_title", "product_group",
         "product_group_title", "heading", "reason_for_control",
         "reason_codes", "reason_names", "country_chart_columns",
         "uses_country_chart", "has_controls", "n_controls",
         "n_country_chart_controls", "license_exception_codes",
         "license_exception_names", "license_exceptions",
         "license_requirement_notes", "related_controls", "related_definitions",
         "items", "notes", "bis_interactive_ccl_url", "ecfr_url"],
        [
            {
                "eccn": e.eccn,
                "category": e.category,
                "category_title": e.category_title,
                "product_group": e.product_group,
                "product_group_title": e.product_group_title,
                "heading": e.heading,
                "reason_for_control": e.reason_for_control,
                "reason_codes": "|".join(split_reason_codes(e.reason_for_control)),
                "reason_names": reason_names(
                    split_reason_codes(e.reason_for_control)),
                "country_chart_columns": "|".join(sorted({
                    f"{c.chart_reason}{c.chart_column}"
                    for c in e.controls if c.chart_column
                })),
                "uses_country_chart": any(c.chart_column for c in e.controls),
                "has_controls": bool(e.controls),
                "n_controls": len(e.controls),
                "n_country_chart_controls": sum(
                    1 for c in e.controls if c.chart_column),
                "license_exception_codes": "|".join(sorted(e.license_exceptions)),
                "license_exception_names": "|".join(
                    exceptions.get(code, ("", ""))[0]
                    for code in sorted(e.license_exceptions)),
                "license_exceptions": json.dumps(e.license_exceptions,
                                                 ensure_ascii=False),
                "license_requirement_notes": "\n".join(e.license_requirement_notes),
                "related_controls": e.related_controls,
                "related_definitions": e.related_definitions,
                "items": e.items,
                "notes": "\n".join(e.notes),
                "bis_interactive_ccl_url":
                    f"{BIS_CCL}?isExpanded=&category=&keyword={e.eccn}",
                "ecfr_url": ECFR_SUPPLEMENT,
            }
            for e in entries
        ],
    )

    counts["eccn_controls.csv"] = write_csv(
        OUT / "eccn_controls.csv",
        ["eccn", "control_seq", "reason_code", "reason_name", "control_text",
         "country_chart_text", "control_code", "chart_reason_code",
         "chart_column", "uses_country_chart", "applies_to_entire_entry"],
        [
            {
                "eccn": e.eccn,
                "control_seq": c.seq,
                "reason_code": c.reason_code,
                "reason_name": REASONS_FOR_CONTROL.get(c.reason_code, ("", ""))[0],
                "control_text": c.control_text,
                "country_chart_text": c.country_chart_text,
                "control_code": (f"{c.chart_reason}{c.chart_column}"
                                 if c.chart_column else ""),
                "chart_reason_code": c.chart_reason,
                "chart_column": c.chart_column or "",
                "uses_country_chart": c.chart_column is not None,
                "applies_to_entire_entry":
                    "entire entry" in c.control_text.lower(),
            }
            for e in entries
            for c in e.controls
        ],
    )

    counts["eccn_license_exceptions.csv"] = write_csv(
        OUT / "eccn_license_exceptions.csv",
        ["eccn", "license_exception_code", "license_exception_name",
         "ear_reference", "eligibility"],
        [
            {
                "eccn": e.eccn,
                "license_exception_code": code,
                "license_exception_name": exceptions.get(code, ("", ""))[0],
                "ear_reference": exceptions.get(code, ("", ""))[1],
                "eligibility": value,
            }
            for e in entries
            for code, value in sorted(e.license_exceptions.items())
        ],
    )

    # ---- the join: every ECCN against every destination ----------------
    def determination_rows():
        for e in entries:
            for d in destinations:
                row = determine(e, d)
                yield {
                    "eccn": e.eccn,
                    "category": e.category,
                    "product_group": e.product_group,
                    "country_name": d.name,
                    "iso3": d.iso3,
                    **row,
                    "embargoed": int(bool(d.embargo_note)),
                    "country_chart_footnotes": d.footnotes,
                    "country_groups": "|".join(sorted(d.groups)),
                }

    counts["eccn_country_determinations.csv"] = write_csv(
        OUT / "eccn_country_determinations.csv",
        ["eccn", "category", "product_group", "country_name", "iso3",
         "determination", "license_required_by_country_chart", "control_codes",
         "reason_codes", "reason_names", "n_chart_controls",
         "n_chart_controls_matched", "n_non_chart_controls", "embargoed",
         "country_chart_footnotes", "country_groups"],
        determination_rows(),
    )

    def requirement_rows():
        for e in entries:
            for c in e.controls:
                if not c.chart_column:
                    continue
                key = (c.chart_reason, c.chart_column)
                for d in destinations:
                    if not (d.embargo_note or d.cells.get(key, False)):
                        continue
                    yield {
                        "eccn": e.eccn,
                        "category": e.category,
                        "product_group": e.product_group,
                        "country_name": d.name,
                        "iso3": d.iso3,
                        "control_code": f"{c.chart_reason}{c.chart_column}",
                        "reason_code": c.chart_reason,
                        "reason_name": REASONS.get(c.chart_reason, ""),
                        "chart_column": c.chart_column,
                        "control_seq": c.seq,
                        "control_text": c.control_text,
                        "applies_to_entire_entry":
                            "entire entry" in c.control_text.lower(),
                        "basis": "embargo_see_part_746" if d.embargo_note
                                 else "country_chart_x",
                        "country_chart_footnotes": d.footnotes,
                    }

    counts["eccn_country_license_requirements.csv"] = write_csv(
        OUT / "eccn_country_license_requirements.csv",
        ["eccn", "category", "product_group", "country_name", "iso3",
         "control_code", "reason_code", "reason_name", "chart_column",
         "control_seq", "control_text", "applies_to_entire_entry", "basis",
         "country_chart_footnotes"],
        requirement_rows(),
    )

    manifest = {
        "generated_utc": date.today().isoformat(),
        "ecfr_title_15_issue_date": issue_date,
        "sources": {
            "commerce_control_list": {
                "citation": "15 CFR part 774, Supplement No. 1",
                "url": ECFR_SUPPLEMENT,
                "bis_interactive": BIS_CCL,
            },
            "commerce_country_chart": {
                "citation": "15 CFR part 738, Supplement No. 1",
                "url": "https://www.bis.gov/regulations/ear/738",
                "local_export": args.country_chart.name,
            },
            "country_groups": {
                "citation": "15 CFR part 740, Supplement No. 1",
                "url": f"{ECFR}/current/title-15/part-740",
            },
            "license_exceptions": {
                "citation": "15 CFR part 740",
                "url": f"{ECFR}/current/title-15/part-740",
            },
            "country_geometry": {
                "service": "Esri Living Atlas WOR_Boundaries_2024",
                "country_layer": COUNTRY_LAYER,
                "admin_layer": ADMIN_LAYER,
                "join_field": "ISO_3DIGIT",
                "max_allowable_offset_degrees": args.simplify,
                "min_part_degrees": args.min_part_deg,
            },
        },
        "join_key": "control_code, e.g. NS2 = 'NS Column 2' in an ECCN entry "
                    "= the 'NS 2' column of the Commerce Country Chart",
        "row_counts": counts,
        "coverage": {
            "eccn_entries": len(entries),
            "destinations": len(destinations),
            "entries_with_a_country_chart_column": sum(
                1 for e in entries if any(c.chart_column for c in e.controls)),
            "entries_with_controls_but_no_chart_column": sum(
                1 for e in entries
                if e.controls and not any(c.chart_column for c in e.controls)),
            "entries_with_no_controls": sum(1 for e in entries if not e.controls),
            "destinations_without_geometry": [
                d.iso3 for d in destinations
                if not (geometry.get(d.iso3) or {}).get("geometry")
            ] if geometry else None,
        },
        "caveats": [
            "Every ECCN appears against every destination in "
            "eccn_country_determinations.csv, including entries that list no "
            "controls. Read the determination column before reading anything "
            "into a row.",
            "Country-chart footnote numbers are carried through, but the "
            "footnote text lives in Supplement No. 1 to Part 738 and is not "
            "machine-readable from the eCFR API.",
            "License Exceptions, de minimis, end-use and end-user controls "
            "(parts 744, 746, 764) are not applied. license_required means "
            "the Country Chart requires a license before exceptions are "
            "considered.",
            "Taiwan, Macau and Kosovo are drawn from WOR_Admin. The China and "
            "Serbia polygons are not erased, so those areas are covered "
            "twice; see geometry_note.",
            "Western Sahara has no polygon in this service and is emitted "
            "with null geometry rather than dropped.",
            "XKX (Kosovo) is a user-assigned code, not ISO 3166-1.",
        ],
    }
    (OUT / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )

    if not args.no_geojson:
        print("writing GeoJSON...")
        build_geojson(entries, destinations, geometry, acronyms, group_names,
                      manifest, OUT / "ccl_country_chart.geojson")

    print(f"\nwrote {OUT}")
    for name in sorted(p.name for p in OUT.iterdir()):
        size = (OUT / name).stat().st_size / 1e6
        n = counts.get(name)
        rows = f"{n:>9,} rows" if n else " " * 14
        print(f"  {size:8.2f} MB {rows}  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
