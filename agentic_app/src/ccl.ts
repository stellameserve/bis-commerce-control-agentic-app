import FeatureLayer from "@arcgis/core/layers/FeatureLayer.js";
import type { QueryProperties } from "@arcgis/core/rest/support/Query.js";
import type WebMap from "@arcgis/core/WebMap.js";

export const TABLE = {
  countryChart: "country_chart",
  eccns: "eccns",
  determinations: "eccn_country_determinations",
  controls: "eccn_controls",
  cells: "country_chart_cells",
  groups: "country_groups",
  exceptions: "eccn_license_exceptions",
  acronyms: "acronyms",
} as const;

export type TableName = (typeof TABLE)[keyof typeof TABLE];

export interface CclService {
  root: string;
  ids: Record<string, number>;
}

let service: CclService | null = null;
const layerCache = new Map<string, FeatureLayer>();

export function getService(): CclService | null {
  return service;
}

/**
 * Locates the BIS service by reading each candidate service's metadata and
 * matching on table names, so it survives layer reordering in the web map.
 */
export async function discoverService(map: WebMap): Promise<CclService> {
  if (service) return service;

  const roots = new Set<string>();
  const collect = (items: unknown[]): void => {
    for (const item of items) {
      const url = (item as { url?: string })?.url;
      if (typeof url === "string" && url) roots.add(url.replace(/\/\d+\/?$/, ""));
    }
  };
  collect(map.allLayers?.toArray?.() ?? []);
  collect(map.tables?.toArray?.() ?? []);

  for (const root of roots) {
    try {
      const response = await fetch(`${root}?f=json`);
      const meta = (await response.json()) as {
        layers?: { id: number; name: string }[];
        tables?: { id: number; name: string }[];
      };
      const ids: Record<string, number> = {};
      for (const entry of [...(meta.layers ?? []), ...(meta.tables ?? [])]) {
        ids[entry.name] = entry.id;
      }
      if (ids[TABLE.determinations] != null && ids[TABLE.cells] != null) {
        service = { root, ids };
        return service;
      }
    } catch {
      // Not the service we want; try the next candidate.
    }
  }

  throw new Error(
    "The BIS Commerce Control List feature service was not found in this web map.",
  );
}

export function layerFor(name: TableName): FeatureLayer {
  const svc = service;
  if (!svc) throw new Error("The Commerce Control List service has not been discovered yet.");
  const id = svc.ids[name];
  if (id == null) throw new Error(`Table "${name}" is not present in the service.`);

  const url = `${svc.root}/${id}`;
  let layer = layerCache.get(url);
  if (!layer) {
    layer = new FeatureLayer({ url });
    layerCache.set(url, layer);
  }
  return layer;
}

export async function countWhere(name: TableName, where: string): Promise<number> {
  return layerFor(name).queryFeatureCount({ where } satisfies QueryProperties);
}

export interface GroupCount {
  key: string;
  value: number;
}

export async function countByGroup(
  name: TableName,
  where: string,
  groupField: string,
  statField: string,
): Promise<GroupCount[]> {
  const result = await layerFor(name).queryFeatures({
    where,
    returnGeometry: false,
    groupByFieldsForStatistics: [groupField],
    outStatistics: [
      {
        statisticType: "count",
        onStatisticField: statField,
        outStatisticFieldName: "count_result",
      },
    ],
  } as QueryProperties);

  return result.features
    .map((feature) => ({
      key: String(feature.attributes[groupField] ?? ""),
      value: Number(feature.attributes.count_result ?? 0),
    }))
    .sort((a, b) => b.value - a.value);
}

export async function fetchAttributes(
  name: TableName,
  where: string,
  outFields: string[],
  limit = 1,
): Promise<Record<string, unknown>[]> {
  const result = await layerFor(name).queryFeatures({
    where,
    outFields,
    returnGeometry: false,
    num: limit,
  } satisfies QueryProperties);
  return result.features.map((feature) => feature.attributes as Record<string, unknown>);
}

export function escapeSqlLiteral(value: string): string {
  return value.replace(/'/g, "''");
}

/** Statement terminators and comment markers have no place in a single where clause. */
export function isSafeWhereClause(where: string): boolean {
  if (!where || where.length > 4000) return false;
  return !/(;|--|\/\*|\*\/)/.test(where);
}

export interface RelationalQuery {
  table: TableName;
  where: string;
  outFields?: string[];
  groupByField?: string;
  statField?: string;
  limit?: number;
}

export interface RelationalResult {
  table: TableName;
  where: string;
  rowCount: number;
  totalMatching: number;
  groups?: GroupCount[];
  rows?: Record<string, unknown>[];
}

export async function runRelationalQuery(query: RelationalQuery): Promise<RelationalResult> {
  const { table, where, outFields, groupByField, statField, limit } = query;
  if (!isSafeWhereClause(where)) throw new Error(`Rejected where clause: ${where}`);

  const totalMatching = await countWhere(table, where);

  if (groupByField) {
    const groups = await countByGroup(table, where, groupByField, statField ?? groupByField);
    return { table, where, rowCount: groups.length, totalMatching, groups };
  }

  const rows = await fetchAttributes(
    table,
    where,
    outFields?.length ? outFields : ["*"],
    Math.min(Math.max(limit ?? 20, 1), 50),
  );
  return { table, where, rowCount: rows.length, totalMatching, rows };
}
