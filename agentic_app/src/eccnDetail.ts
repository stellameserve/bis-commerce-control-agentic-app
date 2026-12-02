import { TABLE, countWhere, escapeSqlLiteral, fetchAttributes } from "./ccl";
import { setDetailPanel, type DetailRow } from "./panelStore";

export interface EccnSummary {
  code: string;
  heading: string;
  reasons: string;
  licenceCount: number;
}

/** Destinations that need a licence, embargo included. */
export function eccnLicenceWhere(code: string): string {
  return (
    `eccn = '${escapeSqlLiteral(code)}' ` +
    `AND determination IN ('license_required', 'embargo_see_part_746')`
  );
}

function pipeList(value: unknown): string[] {
  const text = typeof value === "string" ? value : "";
  return text
    .split("|")
    .map((part) => part.trim())
    .filter(Boolean);
}

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

/** Shared so a count question and a lookup question both surface the same card. */
export async function openEccnDetail(code: string): Promise<EccnSummary | null> {
  const where = `eccn = '${escapeSqlLiteral(code)}'`;
  const [entry] = await fetchAttributes(TABLE.eccns, where, [
    "eccn",
    "heading",
    "category",
    "category_title",
    "product_group",
    "product_group_title",
    "reason_for_control",
    "country_chart_columns",
    "license_exception_codes",
    "n_controls",
    "items",
    "notes",
    "ecfr_url",
    "bis_interactive_ccl_url",
  ]);
  if (!entry) return null;

  const licenceCount = await countWhere(TABLE.determinations, eccnLicenceWhere(code));
  const heading = text(entry.heading) || code;
  const reasons = text(entry.reason_for_control) || "None listed";

  const rows: DetailRow[] = [
    { label: "Category", value: `${text(entry.category)} — ${text(entry.category_title)}` },
    {
      label: "Product group",
      value: `${text(entry.product_group)} — ${text(entry.product_group_title)}`,
    },
    { label: "Reason for control", value: reasons },
    { label: "Control lines in the entry", value: String(entry.n_controls ?? 0) },
    { label: "Destinations needing a licence", value: `${licenceCount} of 200` },
    {
      label: "Licence exceptions",
      value: pipeList(entry.license_exception_codes).join(", ") || "None listed",
    },
  ];

  const links: { label: string; href: string }[] = [];
  const ecfr = text(entry.ecfr_url);
  const bis = text(entry.bis_interactive_ccl_url);
  if (ecfr) links.push({ label: "eCFR entry", href: ecfr });
  if (bis) links.push({ label: "BIS interactive CCL", href: bis });

  const body = text(entry.items) || text(entry.notes);

  setDetailPanel({
    id: `eccn-detail-${code}-${Date.now()}`,
    title: code,
    subtitle: heading,
    chips: pipeList(entry.country_chart_columns),
    rows,
    body: body ? (body.length > 1800 ? `${body.slice(0, 1800)}…` : body) : undefined,
    links,
  });

  return { code, heading, reasons, licenceCount };
}
