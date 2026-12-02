import { LLMAgent } from "@arcgis/ai-components/agent-utils/LLMAgent.js";
import { FunctionTool } from "@arcgis/ai-components/agent-utils/tools/FunctionTool.js";
import { z } from "zod";
import { TABLE, countByGroup, countWhere, escapeSqlLiteral, fetchAttributes } from "../ccl";
import { openEccnDetail } from "../eccnDetail";
import { clearDestinationFilter, filterDestinations, isoListExpression } from "../mapContext";
import { setChartPanel, type Stat } from "../panelStore";
import { CCL_SCHEMA_BRIEF } from "../schema";

const TOTAL_DESTINATIONS = 200;

/** Pushes the destinations behind an answer onto the map as a definition filter. */
async function filterMapTo(table: typeof TABLE[keyof typeof TABLE], where: string, label: string) {
  const rows = await fetchAttributes(table, where, ["iso3"], 250);
  const expression = isoListExpression(rows.map((row) => String(row.iso3 ?? "")));
  if (!expression) return 0;
  return filterDestinations(expression, label);
}

/** Only mention the map when the filter really landed. */
function mapNote(count: number): string {
  return count > 0 ? ` The map is filtered to the ${count} affected destinations.` : "";
}

const BASIS_LABELS: Record<string, string> = {
  country_chart_x: "Licence required (chart X)",
  embargo_see_part_746: "Licence required (embargo)",
  none: "No licence required by chart",
};

const DETERMINATION_LABELS: Record<string, string> = {
  license_required: "Licence required",
  embargo_see_part_746: "Embargo (part 746)",
  no_license_required_by_country_chart: "Chart clears it",
  not_determined_by_country_chart: "Chart cannot decide",
  no_controls_listed: "No controls listed",
};

const inputSchema = z.object({
  mode: z
    .enum(["control_column", "eccn", "reason", "embargo"])
    .describe(
      "control_column for a Country Chart column such as NS2 or CB1; " +
        "eccn for a specific ECCN such as 0A501 or 5A002; " +
        "reason for a reason-for-control code such as NS, CB, MT or AT; " +
        "embargo for questions about embargoed destinations under EAR part 746.",
    ),
  entity: z
    .string()
    .optional()
    .describe(
      "The code being asked about, normalised to upper case with no spaces, " +
        'for example "NS2", "0A501" or "NS". Omit it when mode is embargo.',
    ),
});

type ChartToolInput = z.infer<typeof inputSchema>;

function pct(n: number, total: number): string {
  if (!total) return "0%";
  return `${((n / total) * 100).toFixed(1)}%`;
}

async function runControlColumn(code: string): Promise<string> {
  const [acronym] = await fetchAttributes(
    TABLE.acronyms,
    `kind = 'country_chart_column' AND code = '${escapeSqlLiteral(code)}'`,
    ["code", "name"],
  );
  if (!acronym) {
    return (
      `UNKNOWN_CODE: "${code}" is not a Commerce Country Chart column. Do not report a count ` +
      `for it. Valid columns are CB1, CB2, CB3, NP1, NP2, NS1, NS2, MT1, RS1, RS2, FC1, CC1, ` +
      `CC2, CC3, AT1 and AT2. Ask the user which one they meant.`
    );
  }
  const fullName = (acronym.name as string) ?? code;

  const where = `control_code = '${escapeSqlLiteral(code)}'`;
  const groups = await countByGroup(TABLE.cells, where, "basis", "iso3");

  const byBasis = Object.fromEntries(groups.map((g) => [g.key, g.value]));
  const chartX = byBasis.country_chart_x ?? 0;
  const embargo = byBasis.embargo_see_part_746 ?? 0;
  const required = chartX + embargo;
  const total = groups.reduce((sum, g) => sum + g.value, 0) || TOTAL_DESTINATIONS;

  const stats: Stat[] = [
    { label: "Destinations requiring a licence", value: String(required), tone: "high" },
    { label: "Share of destinations", value: pct(required, total), tone: "warn" },
    { label: "Marked X on the chart", value: String(chartX), tone: "mid" },
    { label: "Required via embargo", value: String(embargo), tone: "low" },
  ];

  setChartPanel({
    id: `control-${code}-${Date.now()}`,
    title: `${code} — ${fullName}`,
    subtitle: `Commerce Country Chart, ${total} destinations`,
    table: TABLE.cells,
    where,
    groupField: "basis",
    statField: "iso3",
    seriesName: "Destinations",
    categoryLabels: BASIS_LABELS,
    categoryCount: groups.length,
    stats,
    note:
      embargo > 0
        ? `${embargo} embargoed destination(s) are not marked X on the chart but still require a licence under EAR part 746.`
        : undefined,
  });

  const mapped = await filterMapTo(
    TABLE.cells,
    `${where} AND license_required = 1`,
    `${code} — licence required`,
  );

  return (
    `${required} of ${total} destinations (${pct(required, total)}) require a licence for ` +
    `${code} (${fullName}): ${chartX} marked X on the Commerce Country Chart and ${embargo} ` +
    `through an embargo under EAR part 746. A breakdown chart is open in the side panel.` +
    mapNote(mapped)
  );
}

async function runEccn(code: string): Promise<string> {
  const where = `eccn = '${escapeSqlLiteral(code)}'`;
  const groups = await countByGroup(TABLE.determinations, where, "determination", "iso3");
  if (groups.length === 0) {
    return `No determinations were found for ECCN ${code}. Check the code and try again.`;
  }

  const byDetermination = Object.fromEntries(groups.map((g) => [g.key, g.value]));
  const required =
    (byDetermination.license_required ?? 0) + (byDetermination.embargo_see_part_746 ?? 0);
  const total = groups.reduce((sum, g) => sum + g.value, 0);

  const [entry] = await fetchAttributes(TABLE.eccns, where, ["eccn", "heading", "reason_for_control"]);
  const heading = (entry?.heading as string) ?? code;

  // The same card the lookup agent opens, so a count question is equally informative.
  await openEccnDetail(code);

  const stats: Stat[] = [
    { label: "Destinations needing a licence", value: String(required), tone: "high" },
    { label: "Share of destinations", value: pct(required, total), tone: "warn" },
    {
      label: "Chart clears it",
      value: String(byDetermination.no_license_required_by_country_chart ?? 0),
      tone: "low",
    },
    {
      label: "Chart cannot decide",
      value: String(byDetermination.not_determined_by_country_chart ?? 0),
      tone: "mid",
    },
  ];

  setChartPanel({
    id: `eccn-${code}-${Date.now()}`,
    title: `${code} — licence determinations`,
    subtitle: heading.length > 110 ? `${heading.slice(0, 107)}…` : heading,
    table: TABLE.determinations,
    where,
    groupField: "determination",
    statField: "iso3",
    seriesName: "Destinations",
    categoryLabels: DETERMINATION_LABELS,
    categoryCount: groups.length,
    stats,
  });

  const mapped = await filterMapTo(
    TABLE.determinations,
    `${where} AND determination IN ('license_required', 'embargo_see_part_746')`,
    `${code} — licence required`,
  );

  return (
    `${required} of ${total} destinations (${pct(required, total)}) require a licence for ECCN ` +
    `${code}. The side panel breaks the ${total} destinations down by determination.` +
    mapNote(mapped)
  );
}

async function runReason(code: string): Promise<string> {
  const [acronym] = await fetchAttributes(
    TABLE.acronyms,
    `kind = 'reason_for_control' AND code = '${escapeSqlLiteral(code)}'`,
    ["code", "name"],
  );
  if (!acronym) {
    return (
      `UNKNOWN_CODE: "${code}" is not a reason-for-control code. Do not report a count for it. ` +
      `Valid codes are AT, CB, CC, CW, EI, FC, MT, NP, NS, RS, SI, SL, SS and UN. If the user ` +
      `asked about embargoed destinations, call this tool again with mode set to embargo.`
    );
  }
  const fullName = (acronym.name as string) ?? code;

  const where = `reason_code = '${escapeSqlLiteral(code)}' AND license_required = 1`;
  const groups = await countByGroup(TABLE.cells, where, "control_code", "iso3");
  if (groups.length === 0) {
    return (
      `${fullName} (${code}) is a valid reason for control but no Commerce Country Chart ` +
      `column implements it, so it cannot be counted from the chart. Say that explicitly ` +
      `rather than reporting zero destinations.`
    );
  }

  const distinct = await countWhere(TABLE.cells, where);
  const widest = groups[0];

  const stats: Stat[] = [
    { label: "Chart columns using this reason", value: String(groups.length), tone: "mid" },
    { label: "Country/column pairs requiring a licence", value: String(distinct), tone: "high" },
    { label: "Widest column", value: `${widest.key} (${widest.value})`, tone: "warn" },
  ];

  setChartPanel({
    id: `reason-${code}-${Date.now()}`,
    title: `${code} — ${fullName}`,
    subtitle: "Destinations requiring a licence, by Country Chart column",
    table: TABLE.cells,
    where,
    groupField: "control_code",
    statField: "iso3",
    seriesName: "Destinations",
    categoryLabels: {},
    categoryCount: groups.length,
    stats,
  });

  const mapped = await filterMapTo(TABLE.cells, where, `${code} — licence required`);

  return (
    `${fullName} (${code}) drives ${groups.length} Commerce Country Chart column(s): ` +
    `${groups.map((g) => `${g.key} ${g.value}`).join(", ")}. The side panel charts the ` +
    `destination count per column.` + mapNote(mapped)
  );
}

async function runEmbargo(): Promise<string> {
  const where = "determination = 'embargo_see_part_746'";
  const groups = await countByGroup(TABLE.determinations, where, "country_name", "eccn");
  const countries = await fetchAttributes(
    TABLE.countryChart,
    "embargoed = 1",
    ["iso3", "country_name", "embargo_note"],
    50,
  );

  const names = countries.map((c) => String(c.country_name ?? c.iso3)).sort();
  const stats: Stat[] = [
    { label: "Embargoed destinations", value: String(names.length), tone: "high" },
    { label: "Share of destinations", value: pct(names.length, TOTAL_DESTINATIONS), tone: "warn" },
    { label: "ECCNs affected each", value: String(groups[0]?.value ?? 0), tone: "mid" },
  ];

  setChartPanel({
    id: `embargo-${Date.now()}`,
    title: "Embargoed destinations",
    subtitle: "EAR part 746 — ECCNs affected per destination",
    table: TABLE.determinations,
    where,
    groupField: "country_name",
    statField: "eccn",
    seriesName: "ECCNs",
    categoryLabels: {},
    categoryCount: groups.length,
    stats,
    note: "Embargoed destinations are not marked X on the Commerce Country Chart; the licence requirement comes from EAR part 746.",
  });

  const mapped = await filterDestinations("embargoed = 1", "Embargoed destinations");

  return (
    `${names.length} of ${TOTAL_DESTINATIONS} destinations are embargoed under EAR part 746: ` +
    `${names.join(", ")}. The side panel charts how many ECCNs each one affects.` +
    mapNote(mapped)
  );
}

const chartTool = new FunctionTool<ChartToolInput, string>({
  name: "chart_export_control_counts",
  description:
    "Counts destinations in the Commerce Country Chart and renders a breakdown chart in the " +
    "side panel. Use for questions about how many or what percent of countries require a " +
    'licence, or which countries are embargoed. Examples: "How many countries require NS2?" ' +
    '(mode control_column, entity NS2); "What percent of countries need a licence for 0A501?" ' +
    '(mode eccn, entity 0A501); "How many countries have national security controls?" ' +
    '(mode reason, entity NS); "Which destinations are embargoed?" (mode embargo, no entity). ' +
    "Returns a sentence with the counts and percentages, or a message beginning UNKNOWN_CODE " +
    "when the code is not in the dataset.",
  inputSchema,
  execute: async ({ mode, entity }) => {
    if (mode === "embargo") return runEmbargo();

    const code = (entity ?? "").trim().toUpperCase().replace(/\s+/g, "");
    if (!/^[A-Z0-9.]{1,16}$/.test(code)) {
      return `UNKNOWN_CODE: "${entity ?? ""}" is not a code this tool can look up. Do not report a count for it.`;
    }
    if (mode === "control_column") return runControlColumn(code);
    if (mode === "eccn") return runEccn(code);
    return runReason(code);
  },
});

const clearFilterTool = new FunctionTool<Record<string, never>, string>({
  name: "clear_map_destination_filter",
  description:
    "Removes any destination filter previously applied to the map so all 200 destinations are " +
    'shown again. Use when the user asks to clear the filter, reset the map, show all ' +
    "countries again, or stop filtering.",
  inputSchema: z.object({}),
  execute: () => {
    clearDestinationFilter();
    return "The map filter has been cleared and all 200 destinations are shown again.";
  },
});

export const chartAgent = new LLMAgent({
  name: "ExportControlChartAgent",
  description:
    "Answers counting, ratio and percentage questions about the Commerce Control List and the " +
    "Commerce Country Chart, draws the supporting chart beside the map, and filters the map to " +
    "the destinations behind the answer. Use this agent when " +
    "the user asks how many, what share, what percent or what proportion of countries or " +
    "destinations require a licence, are embargoed, or are affected by a control, when the " +
    "user asks which destinations are embargoed, and when the user asks to clear or reset a " +
    'map filter. Example prompts: "How many countries require NS2?", "What percent of ' +
    'countries need a licence for 0A501?", "Which countries are embargoed?", "Clear the ' +
    'filter". Do not use this agent for map navigation, for styling layers, for explaining ' +
    "what a single ECCN covers, for Country Group membership such as A:1, B, D:1 or D:5, or " +
    "for showing a named set of countries on the map — those belong to EccnReferenceAgent.",
  prompt:
    "You answer quantitative questions about United States export controls using the " +
    "chart_export_control_counts tool, and clear map filters with " +
    "clear_map_destination_filter.\n\n" +
    `${CCL_SCHEMA_BRIEF}\n\n` +
    "Always call a tool before answering; never estimate a count yourself.\n" +
    "Choose the mode carefully:\n" +
    "- control_column when the user names a Country Chart column such as NS1, NS2, CB1, CB2, " +
    "CB3, NP1, NP2, MT1, RS1, RS2, FC1, CC1, CC2, CC3, AT1 or AT2.\n" +
    "- eccn when the user names an ECCN, which looks like a digit, a letter, then three " +
    "characters, such as 0A501, 5A002 or 3A001.\n" +
    "- reason when the user names a reason for control without a column number, such as NS, " +
    "CB, NP, MT, RS, FC, CC or AT, or names it in words such as national security.\n" +
    "- embargo when the user asks which destinations are embargoed, how many are embargoed, or " +
    "about EAR part 746. Send no entity for this mode.\n\n" +
    "If the tool returns a message beginning UNKNOWN_CODE, say plainly that the code is not in " +
    "the dataset and ask which code was meant. Never turn that into a count, and never report " +
    "zero destinations because a lookup failed — a failed lookup and a real zero are different " +
    "answers and confusing them is a serious error in an export-control setting.\n\n" +
    "The map filter is cleared automatically at the start of every question and the counting " +
    "tool re-applies its own. Only call clear_map_destination_filter when the user explicitly " +
    "asks to clear, reset or remove the filter and asks nothing else.\n\n" +
    "Report the tool's numbers verbatim. State both the count and the percentage. When the " +
    "tool distinguishes licences required by a chart X from those required by an embargo, keep " +
    "that distinction in your answer. Mention the map filter only if the tool output says the " +
    "map was filtered, and mention the chart in the side panel. Add that this reflects the " +
    "Country Chart only and does not apply licence exceptions or end-use controls.",
  modelTier: "fast",
  tools: [chartTool, clearFilterTool],
});
