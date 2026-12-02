import { LLMAgent } from "@arcgis/ai-components/agent-utils/LLMAgent.js";
import { FunctionTool } from "@arcgis/ai-components/agent-utils/tools/FunctionTool.js";
import { z } from "zod";
import { TABLE, countWhere, escapeSqlLiteral, fetchAttributes, runRelationalQuery } from "../ccl";
import { openCountryProfile } from "../countryDetail";
import { eccnLicenceWhere, openEccnDetail } from "../eccnDetail";
import { filterDestinations, filterDestinationsFrom, isoListExpression } from "../mapContext";
import { setDetailPanel, type DetailRow } from "../panelStore";
import { CCL_SCHEMA_BRIEF } from "../schema";

const inputSchema = z.object({
  kind: z
    .enum(["eccn", "control"])
    .describe(
      "eccn for an Export Control Classification Number such as 0A501; " +
        "control for a Country Chart column or reason-for-control code such as NS2 or NS.",
    ),
  entity: z.string().describe('The code to look up, for example "0A501", "NS2" or "NS".'),
});

type DetailToolInput = z.infer<typeof inputSchema>;

function text(value: unknown): string {
  return typeof value === "string" ? value.trim() : "";
}

async function describeEccn(code: string): Promise<string> {
  const summary = await openEccnDetail(code);
  if (!summary) {
    return `ECCN ${code} is not in the Commerce Control List dataset. Check the code and try again.`;
  }

  const mapped = await filterDestinationsFrom(
    TABLE.determinations,
    eccnLicenceWhere(code),
    `Needs a licence for ${code}`,
  );

  return (
    `${code} — ${summary.heading}. Controlled for ${summary.reasons}; ` +
    `${summary.licenceCount} of 200 destinations need a licence. The full entry is open in the ` +
    `side panel` +
    (mapped > 0 ? ` and the map is filtered to the ${mapped} destinations that need one.` : ".")
  );
}

async function describeControl(code: string): Promise<string> {
  const [column] = await fetchAttributes(
    TABLE.acronyms,
    `kind = 'country_chart_column' AND code = '${escapeSqlLiteral(code)}'`,
    ["code", "name", "ear_reference", "property"],
  );
  const [reason] = await fetchAttributes(
    TABLE.acronyms,
    `kind = 'reason_for_control' AND code = '${escapeSqlLiteral(code)}'`,
    ["code", "name", "ear_reference"],
  );

  const record = column ?? reason;
  if (!record) {
    return `${code} is not a Country Chart column or reason-for-control code in this dataset.`;
  }

  const isColumn = Boolean(column);
  const name = text(record.name) || code;
  const rows: DetailRow[] = [
    { label: "Kind", value: isColumn ? "Country Chart column" : "Reason for control" },
    { label: "EAR citation", value: text(record.ear_reference) || "Not recorded" },
  ];

  if (isColumn) {
    const required = await countWhere(
      TABLE.cells,
      `control_code = '${escapeSqlLiteral(code)}' AND license_required = 1`,
    );
    const embargo = await countWhere(
      TABLE.cells,
      `control_code = '${escapeSqlLiteral(code)}' AND basis = 'embargo_see_part_746'`,
    );
    rows.push({ label: "Destinations requiring a licence", value: `${required} of 200` });
    rows.push({ label: "Of which via embargo", value: String(embargo) });
    rows.push({ label: "Layer field", value: text(record.property) || "—" });
  } else {
    const columns = await fetchAttributes(
      TABLE.acronyms,
      `kind = 'country_chart_column' AND code LIKE '${escapeSqlLiteral(code)}%'`,
      ["code"],
      20,
    );
    rows.push({
      label: "Chart columns",
      value: columns.map((c) => text(c.code)).join(", ") || "None",
    });
  }

  setDetailPanel({
    id: `control-detail-${code}-${Date.now()}`,
    title: code,
    subtitle: name,
    chips: isColumn ? ["Country Chart column"] : ["Reason for control"],
    rows,
    links: [],
  });

  return `${code} is ${name} (${rows[0].value}). Details are open in the side panel.`;
}

const detailTool = new FunctionTool<DetailToolInput, string>({
  name: "describe_export_control_entry",
  description:
    "Looks up one ECCN, Country Chart column or reason-for-control code, opens a detail widget " +
    "in the side panel showing its heading, category, reasons for control, licence exceptions " +
    "and citations, and filters the map to the destinations that need a licence for it. Use for " +
    'questions such as "What is 0A501?", "Which countries need an 0A501?", "Who needs a licence ' +
    'for 5A002?", "Tell me about ECCN 5A002", "What does NS2 mean?" or "Explain crime ' +
    'control". Returns a short summary sentence.',
  inputSchema,
  execute: async ({ kind, entity }) => {
    const code = entity.trim().toUpperCase().replace(/\s+/g, "");
    if (!/^[A-Z0-9.]{1,16}$/.test(code)) {
      return `"${entity}" is not a code this tool can look up.`;
    }
    return kind === "eccn" ? describeEccn(code) : describeControl(code);
  },
});

const destinationSchema = z.object({
  destination: z
    .string()
    .max(60)
    .describe('A destination name, ISO3 or ISO2 code, for example "China", "CHN" or "CN".'),
});

type DestinationInput = z.infer<typeof destinationSchema>;

const destinationTool = new FunctionTool<DestinationInput, string>({
  name: "describe_destination_controls",
  description:
    "Opens the web map's country pop-up for one destination as a widget in the side panel — its " +
    "screening severity, how many ECCN entries need a licence there, the reasons and Country " +
    "Chart columns marked against it, its Country Group memberships and its controlled items by " +
    'CCL category — and zooms the map to it. Use for questions such as "Describe China", "What ' +
    'are the controls for Japan?", "Tell me about Cuba", "Profile Brazil" or "What does the ' +
    'chart say about Germany?". Returns a short summary of what the pop-up shows.',
  inputSchema: destinationSchema,
  execute: async ({ destination }) => {
    const summary = await openCountryProfile(destination);
    if (!summary) {
      return (
        `"${destination}" is not a destination in the Commerce Country Chart dataset. ` +
        `Check the name or use an ISO3 code such as CHN.`
      );
    }

    await filterDestinations(`iso3 = '${escapeSqlLiteral(summary.iso3)}'`, summary.name);

    const reasons = summary.reasons.length
      ? `Controlled for ${summary.reasons.join(", ")}.`
      : "No Country Chart column is marked against it.";
    const groups = summary.groups.length ? ` Country Groups ${summary.groups.join(", ")}.` : "";
    const categories = summary.topCategories.length
      ? ` Heaviest categories: ${summary.topCategories
          .map((category) => `${category.title} (${category.count})`)
          .join(", ")}.`
      : "";

    return (
      `${summary.name} (${summary.iso3}) — ${summary.severity.toLowerCase()}. ` +
      `${summary.licenceCount} of ${summary.totalEccns} ECCN entries (${summary.pct}%) need a ` +
      `licence there. ${reasons}${groups}${categories} The map's pop-up for ${summary.name} is ` +
      `open in the side panel and the map is zoomed to it.`
    );
  },
});

const relationalSchema = z.object({
  table: z
    .enum([
      "country_chart",
      "eccns",
      "eccn_country_determinations",
      "eccn_controls",
      "country_chart_cells",
      "country_groups",
      "eccn_license_exceptions",
      "acronyms",
    ])
    .describe("The table to read."),
  where: z
    .string()
    .describe(
      "A SQL-92 where clause using only that table's fields, for example " +
        "\"iso3 = 'CHN' AND determination IN ('license_required','embargo_see_part_746')\". " +
        "Use LIKE '%CODE%' for pipe-delimited columns. Use 1=1 for everything.",
    ),
  outFields: z
    .array(z.string())
    .max(12)
    .optional()
    .describe("Fields to return when listing rows. Omit to return all fields."),
  groupByField: z
    .string()
    .optional()
    .describe("Group and count by this field instead of listing rows."),
  limit: z.number().int().min(1).max(50).optional().describe("Max rows to list. Default 20."),
  filterMapToResults: z
    .boolean()
    .optional()
    .describe(
      "Set true whenever the rows identify destinations, so the user sees them on the map. " +
        "Works on country_chart, eccn_country_determinations, country_chart_cells and " +
        "country_groups, which all have an iso3 field. Default to true for those tables.",
    ),
  mapLabel: z
    .string()
    .max(60)
    .optional()
    .describe(
      "A short human label for the map filter shown to the user, for example " +
        '"Country Group D:5" or "Needs a licence for 5A002". Required when filterMapToResults ' +
        "is true. Never a SQL clause.",
    ),
});

type RelationalInput = z.infer<typeof relationalSchema>;

/** A where clause pinned to one ECCN, e.g. eccn = '0A501'. */
const SINGLE_ECCN = /\beccn\s*=\s*'([A-Za-z0-9.]{3,16})'/;

const relationalTool = new FunctionTool<RelationalInput, string>({
  name: "query_export_control_tables",
  description:
    "Runs a read-only query against any of the eight Commerce Control List tables and returns " +
    "matching rows or grouped counts as JSON. Use this for anything the other tools do not " +
    'cover, especially questions that join tables: "Which ECCNs can use licence exception ' +
    'GBS?", "Is Japan in Country Group A:1?", "Which ECCNs need a licence to China?", ' +
    '"What are the Control(s) lines for 5A002?", "Which categories have the most entries?". ' +
    "Set filterMapToResults to show the matching destinations on the map.",
  inputSchema: relationalSchema,
  execute: async ({ table, where, outFields, groupByField, limit, filterMapToResults, mapLabel }) => {
    try {
      const result = await runRelationalQuery({
        table: table as never,
        where,
        outFields,
        groupByField,
        limit,
      });

      let mapNote = "";
      if (filterMapToResults && !groupByField) {
        const rows = await fetchAttributes(table as never, where, ["iso3"], 250);
        const expression = isoListExpression(rows.map((row) => String(row.iso3 ?? "")));
        if (expression) {
          const count = await filterDestinations(expression, mapLabel?.trim() || "Matching destinations");
          mapNote = ` The map is filtered to ${count} destination(s).`;
        }
      }

      // The card is the point of the app, so it opens whenever one ECCN is in scope,
      // not only when the model remembers to call the describe tool.
      let cardNote = "";
      const pinned = SINGLE_ECCN.exec(where);
      if (pinned) {
        const summary = await openEccnDetail(pinned[1].toUpperCase());
        if (summary) cardNote = ` The ${summary.code} entry is open in the side panel.`;
      }

      return JSON.stringify(result).slice(0, 6000) + mapNote + cardNote;
    } catch (error) {
      return (
        `QUERY_FAILED against ${table}: ${error instanceof Error ? error.message : String(error)}. ` +
        `Do not invent an answer. Check the field names against the data model and try again.`
      );
    }
  },
});

export const eccnAgent = new LLMAgent({
  name: "EccnReferenceAgent",
  description:
    "Explains entries in the Commerce Control List, profiles a single destination, answers " +
    "questions that require joining its " +
    "related tables, and filters the map to a named set of destinations. Use this agent when " +
    "the user asks what a code is, what it covers or what it means, asks which countries or " +
    "destinations need a licence for a specific ECCN, asks for the details, " +
    "heading, category, licence exceptions or citation of a specific ECCN or control code, " +
    "asks to describe or profile one country or what the controls are for one country, " +
    "asks about Country Group membership such as A:1, A:5, B, D:1 or D:5, or asks to show, " +
    "highlight or map a named set of countries. Also use it for any question needing the " +
    "ECCN, determination, control, chart-cell, country-group, licence-exception or acronym " +
    'tables. Example prompts: "What is ECCN 0A501?", "What countries need an 0A501?", "Which ' +
    'countries need a licence for 5A002?", "What does NS2 mean?", "Describe China", "What are ' +
    'the controls for Japan?", "Which ECCNs need ' +
    'a licence to China?", "Which ECCNs can use licence exception GBS?", "Is Japan in Country ' +
    'Group A:1?", "Show me the countries in Country Group D:5 on the map". Do not use this ' +
    "agent for percentage or share questions about a Country Chart column, or for navigating " +
    "and styling the map.",
  prompt:
    "You answer questions about United States export controls from the Commerce Control List.\n\n" +
    `${CCL_SCHEMA_BRIEF}\n\n` +
    "You have three tools.\n" +
    "describe_export_control_entry opens a formatted detail widget for one ECCN, Country Chart " +
    "column or reason-for-control code, and filters the map to the destinations that need a " +
    "licence for it. Call it whenever the question names a single ECCN or control code — " +
    "including questions that ask which countries need it — because the user expects the " +
    "description widget to appear alongside the filtered map.\n" +
    "describe_destination_controls opens the country profile widget for one destination and " +
    "zooms the map to it. Call it whenever the question is about a single country as a whole — " +
    "describe it, profile it, what are its controls, what does the chart say about it, is it " +
    "embargoed. Then summarise what the widget shows in two or three sentences, quoting the " +
    "ECCN counts exactly as the tool returned them.\n" +
    "query_export_control_tables runs a read-only query against any of the eight tables. Use it " +
    "for everything else, and chain several calls when a question spans tables — for example " +
    "read eccn_license_exceptions to find ECCNs with an exception, then eccns for their " +
    "headings.\n\n" +
    "MAP FILTERING. Whenever your answer is a set of destinations, call the query tool against " +
    "a table with an iso3 field and set filterMapToResults to true so the map shows them. Do " +
    "this immediately as part of answering. Never ask the user whether they want the map " +
    "filtered, never offer it as a choice, and never ask whether they want a list or a map — " +
    "give the answer and filter the map in the same turn. The previous filter is cleared " +
    "automatically at the start of every question, so you only ever need to apply the new one.\n\n" +
    "Set kind to eccn when the code looks like an ECCN, which is a digit, then a letter, then " +
    "three more characters, such as 0A501, 5A002 or 3A001. Set kind to control for Country " +
    "Chart columns such as NS1, NS2, CB1, CB2, CB3, NP1, NP2, MT1, RS1, RS2, FC1, CC1, CC2, " +
    "CC3, AT1 and AT2, and for bare reason codes such as NS, CB, MT, RS, CC, AT, NP and FC. " +
    "If the user names a reason in words, map it to its code first: national security is NS, " +
    "chemical and biological weapons is CB, nuclear nonproliferation is NP, missile technology " +
    "is MT, regional stability is RS, crime control is CC, anti-terrorism is AT, firearms " +
    "convention is FC.\n\n" +
    "Always call a tool before answering; never answer from memory. If a tool returns text " +
    "beginning QUERY_FAILED or a message saying the code is not in the dataset, say so plainly " +
    "and ask for clarification rather than inventing a result. Summarise the tool output in " +
    "two or three sentences, cite the counts exactly, and point the user at the detail widget " +
    "or the filtered map when one was produced. Note that the record reflects the Country " +
    "Chart only and does not apply licence exceptions, de minimis rules or end-use controls.",
  modelTier: "fast",
  tools: [detailTool, destinationTool, relationalTool],
});
