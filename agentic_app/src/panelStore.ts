import type { TableName } from "./ccl";

export interface Stat {
  label: string;
  value: string;
  tone?: "high" | "warn" | "mid" | "low";
}

export interface ChartPanel {
  id: string;
  title: string;
  subtitle: string;
  table: TableName;
  where: string;
  groupField: string;
  statField: string;
  seriesName: string;
  categoryLabels: Record<string, string>;
  categoryCount: number;
  stats: Stat[];
  note?: string;
}

export interface DetailRow {
  label: string;
  value: string;
}

export interface DetailPanel {
  id: string;
  title: string;
  subtitle: string;
  chips: string[];
  rows: DetailRow[];
  body?: string;
  links: { label: string; href: string }[];
}

/**
 * The web map's country pop-up, docked as a card. The card holds the feature
 * rather than a copy of its numbers, so the Arcade pop-up authored on the layer
 * is what renders and the widget can never drift from a click on the map.
 */
export interface CountryPanel {
  id: string;
  title: string;
  graphic: unknown;
}

export interface MapFilter {
  where: string;
  label: string;
  count: number;
}

export interface PanelState {
  chart: ChartPanel | null;
  detail: DetailPanel | null;
  country: CountryPanel | null;
  filter: MapFilter | null;
  usBoundaryHidden: boolean;
}

let state: PanelState = {
  chart: null,
  detail: null,
  country: null,
  filter: null,
  usBoundaryHidden: false,
};
const subscribers = new Set<() => void>();

function emit(next: PanelState): void {
  state = next;
  for (const fn of subscribers) fn();
}

export function subscribe(fn: () => void): () => void {
  subscribers.add(fn);
  return () => {
    subscribers.delete(fn);
  };
}

export function getPanelState(): PanelState {
  return state;
}

export function setChartPanel(chart: ChartPanel): void {
  emit({ ...state, chart });
}

export function setDetailPanel(detail: DetailPanel): void {
  emit({ ...state, detail });
}

export function setCountryPanel(country: CountryPanel): void {
  emit({ ...state, country });
}

export function clearChartPanel(): void {
  emit({ ...state, chart: null });
}

export function clearDetailPanel(): void {
  emit({ ...state, detail: null });
}

export function clearCountryPanel(): void {
  emit({ ...state, country: null });
}

export function setMapFilter(filter: MapFilter): void {
  emit({ ...state, filter });
}

export function clearMapFilter(): void {
  emit({ ...state, filter: null });
}

export function setUsBoundaryHidden(usBoundaryHidden: boolean): void {
  emit({ ...state, usBoundaryHidden });
}

export function clearAllPanels(): void {
  emit({ chart: null, detail: null, country: null, filter: null, usBoundaryHidden: false });
}

/** Drops the cards but leaves the map filter alone. */
export function clearPanelsOnly(): void {
  emit({ ...state, chart: null, detail: null, country: null });
}
