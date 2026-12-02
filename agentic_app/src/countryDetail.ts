import { TABLE, countByGroup, countWhere, escapeSqlLiteral, fetchAttributes } from "./ccl";
import { getCountryFeature } from "./mapContext";
import { setCountryPanel } from "./panelStore";

export interface CountrySummary {
  iso3: string;
  name: string;
  embargoed: boolean;
  severity: string;
  licenceCount: number;
  totalEccns: number;
  pct: number;
  reasons: string[];
  groups: string[];
  topCategories: { title: string; count: number }[];
}

const COUNTRY_FIELDS = [
  "iso3",
  "iso2",
  "country_name",
  "continent",
  "embargoed",
  "embargo_note",
  "n_eccns_total",
  "n_eccns_no_lic_by_chart",
  "n_eccns_not_by_chart",
  "n_eccns_no_controls",
  "pct_eccns_any_licence",
  "columns_marked_x",
  "country_groups",
  "country_group_names",
  "chart_footnotes",
];

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

function count(value: unknown): number {
  const parsed = Number(value ?? 0);
  return Number.isFinite(parsed) ? parsed : 0;
}

function pipeList(value: unknown): string[] {
  return text(value)
    .split("|")
    .map((part) => part.trim())
    .filter(Boolean);
}

/** Embargoed destinations carry 'embargo_see_part_746', never 'license_required'. */
function countryLicenceWhere(iso3: string): string {
  return (
    `iso3 = '${escapeSqlLiteral(iso3)}' ` +
    `AND determination IN ('license_required', 'embargo_see_part_746')`
  );
}

async function acronymNames(kind: string): Promise<Map<string, string>> {
  const rows = await fetchAttributes(
    TABLE.acronyms,
    `kind = '${escapeSqlLiteral(kind)}'`,
    ["code", "name"],
    60,
  );
  return new Map(rows.map((row) => [text(row.code), text(row.name)]));
}

/** Accepts a name, an ISO3 or an ISO2, then falls back to a contains match. */
async function resolveCountry(term: string): Promise<Record<string, unknown> | null> {
  const literal = escapeSqlLiteral(term.trim().slice(0, 60).toUpperCase());
  if (!literal) return null;

  const [exact] = await fetchAttributes(
    TABLE.countryChart,
    `UPPER(iso3) = '${literal}' OR UPPER(iso2) = '${literal}' OR UPPER(country_name) = '${literal}'`,
    COUNTRY_FIELDS,
  );
  if (exact) return exact;

  const [near] = await fetchAttributes(
    TABLE.countryChart,
    `UPPER(country_name) LIKE '%${literal}%'`,
    COUNTRY_FIELDS,
  );
  return near ?? null;
}

/** 'NS1|NS2|AT1' becomes one reason name per distinct reason code. */
function reasonNamesFor(markedX: unknown, reasonNames: Map<string, string>): string[] {
  const seen: string[] = [];
  for (const code of pipeList(markedX)) {
    const reason = code.slice(0, 2).toUpperCase();
    if (!seen.includes(reason)) seen.push(reason);
  }
  return seen.map((reason) => reasonNames.get(reason) ?? reason);
}

function severityFor(embargoed: boolean, pct: number): string {
  if (embargoed) return "Embargoed";
  if (pct >= 60) return "Heavily controlled";
  if (pct >= 25) return "Moderately controlled";
  return "Lightly controlled";
}

/**
 * Docks the web map's own country pop-up and returns the numbers behind it, so
 * the assistant can summarise in the chat what the card is showing.
 */
export async function openCountryProfile(term: string): Promise<CountrySummary | null> {
  const entry = await resolveCountry(term);
  if (!entry) return null;

  const iso3 = text(entry.iso3);
  const name = text(entry.country_name) || iso3;
  const embargoed = count(entry.embargoed) === 1;
  const licenceWhere = countryLicenceWhere(iso3);

  const [graphic, licenceCount, byCategory, reasonNames, categoryTitles] = await Promise.all([
    getCountryFeature(`iso3 = '${escapeSqlLiteral(iso3)}'`),
    countWhere(TABLE.determinations, licenceWhere),
    countByGroup(TABLE.determinations, licenceWhere, "category", "eccn"),
    acronymNames("reason_for_control"),
    acronymNames("ccl_category"),
  ]);

  if (!graphic) return null;

  const totalEccns = count(entry.n_eccns_total);
  const pct = Math.round(count(entry.pct_eccns_any_licence));

  const topCategories = byCategory
    .filter((group) => group.key !== "")
    .slice(0, 3)
    .map((group) => ({
      title: categoryTitles.get(group.key) || `Category ${group.key}`,
      count: group.value,
    }));

  setCountryPanel({ id: `country-popup-${iso3}-${Date.now()}`, title: name, graphic });

  return {
    iso3,
    name,
    embargoed,
    severity: severityFor(embargoed, pct),
    licenceCount,
    totalEccns,
    pct,
    reasons: reasonNamesFor(entry.columns_marked_x, reasonNames),
    groups: pipeList(entry.country_groups),
    topCategories,
  };
}
