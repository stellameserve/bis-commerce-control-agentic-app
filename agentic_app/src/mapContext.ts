import type FeatureLayer from "@arcgis/core/layers/FeatureLayer.js";
import type Extent from "@arcgis/core/geometry/Extent.js";
import type MapView from "@arcgis/core/views/MapView.js";
import type WebMap from "@arcgis/core/WebMap.js";
import Point from "@arcgis/core/geometry/Point.js";
import * as reactiveUtils from "@arcgis/core/core/reactiveUtils.js";
import { getService, fetchAttributes, TABLE, type TableName } from "./ccl";
import { setMapFilter, clearMapFilter, clearPanelsOnly, setUsBoundaryHidden } from "./panelStore";

type MapElement = HTMLElement & { map?: WebMap; view?: MapView };

const US_BOUNDARY_MATCH = /USA_Boundaries|United States Country Boundary/i;

let mapElement: MapElement | null = null;
let homeViewpoint: unknown = null;

export function setMapElement(element: MapElement | null): void {
  mapElement = element;
}

/** Web Mercator spans this many metres in each axis. */
const WORLD_SPAN = 40075016.6856;
const WORLD_HALF = WORLD_SPAN / 2;

/** ArcGIS scale per metre of resolution at 96 DPI. */
const SCALE_PER_RESOLUTION = 96 / 0.0254;

/**
 * Where the global view sits vertically, in Web Mercator metres (about 29.5°N).
 * Centring on the data's own extent sounds better but computes to the equator
 * every time — the destinations run pole to pole — which hangs a band of empty
 * Southern Ocean under the map. This lifts the frame onto the inhabited
 * latitudes instead.
 */
const GLOBAL_CENTER_Y = 3447900;

/**
 * Opens on a global view that covers the container, so no background shows past
 * the edges of the world. Cover, not contain: the tighter of the two axes wins.
 *
 * The web map's authored viewpoint lands shortly after the view reports ready, so
 * this waits for the view to settle before overriding it. Instant by default, for
 * the opening frame; pass animate to pan back from a filtered view.
 */
export async function fitToFullExtent(options: { animate?: boolean } = {}): Promise<void> {
  const view = mapElement?.view;
  if (!view) return;
  try {
    await view.when();
    await reactiveUtils.whenOnce(() => view.stationary && !view.updating);

    // Returning home closes the dock, so let the map take its taller size before
    // the pan is measured and flown.
    if (options.animate) await whenViewResized(view);

    // The element's own box, because view.size still reports its pre-layout
    // default when this runs.
    const box = mapElement?.getBoundingClientRect();
    const widthPx = Math.round(box?.width ?? 0);
    const heightPx = Math.round(box?.height ?? 0);
    if (!widthPx || !heightPx) return;

    // Integer zoom levels cannot land on a cover scale, and a stale floor would
    // snap the result straight back out again.
    if (view.constraints) {
      view.constraints.snapToZoom = false;
      view.constraints.minScale = 0;
    }

    // Fill the width exactly: any wider and the world's edges expose background.
    const resolution = WORLD_SPAN / widthPx;
    const halfHeight = (resolution * heightPx) / 2;

    // Clamped so the view never runs past the poles into background.
    const limit = Math.max(0, WORLD_HALF - halfHeight);
    const centerY = Math.min(limit, Math.max(-limit, GLOBAL_CENTER_Y));

    // A bare [x, y] array autocasts as longitude and latitude, so the centre has
    // to carry the view's spatial reference for these metres to be read as metres.
    await view.goTo(
      {
        center: new Point({ x: 0, y: centerY, spatialReference: view.spatialReference }),
        scale: resolution * SCALE_PER_RESOLUTION,
      },
      options.animate
        ? { animate: true, duration: 900, easing: "ease-in-out" }
        : { animate: false },
    );
  } catch {
    // Keep whatever the web map authored.
  }
}

/** The fitted scale is the widest useful view; a hard floor fights it, so none is set. */
export function lockZoomOut(): void {
  const view = mapElement?.view;
  if (view?.constraints) {
    view.constraints.snapToZoom = false;
    view.constraints.minScale = 0;
  }
}

/** The opening view, used as the fallback whenever a result spans the globe. */
export function rememberHomeViewpoint(): void {
  const view = mapElement?.view as { viewpoint?: { clone: () => unknown } } | undefined;
  homeViewpoint = view?.viewpoint?.clone() ?? null;
}

/**
 * Shrinking the map while minScale forbids zooming out strands the centre at the
 * pole and the map reads as blank. Snap back the moment that happens.
 */
export function guardAgainstPoleDrift(): void {
  const view = mapElement?.view;
  if (!view) return;
  reactiveUtils.when(
    () => Math.abs(view.center?.latitude ?? 0) > 80,
    () => {
      if (homeViewpoint) void view.goTo(homeViewpoint, { animate: false });
    },
  );
}

/** The reference overlay hides the thematic fill underneath it. */
export function setUsBoundaryVisible(visible: boolean): void {
  const layers = mapElement?.map?.allLayers?.toArray?.() ?? [];
  let touched = false;
  for (const candidate of layers) {
    const layer = candidate as { url?: string; title?: string; visible?: boolean };
    if (US_BOUNDARY_MATCH.test(`${layer.url ?? ""} ${layer.title ?? ""}`)) {
      layer.visible = visible;
      touched = true;
    }
  }
  if (touched) setUsBoundaryHidden(!visible);
}

/**
 * The country_chart layer inside the web map, not a standalone query copy.
 * A web map layer's url is the service root; the index lives in layerId.
 */
export function getCountryLayer(): FeatureLayer | null {
  const service = getService();
  const layers = mapElement?.map?.allLayers?.toArray?.() ?? [];
  const wanted = service?.ids[TABLE.countryChart] ?? 0;

  for (const candidate of layers) {
    const layer = candidate as FeatureLayer & { layerId?: number };
    if (layer.type !== "feature") continue;
    const root = String(layer.url ?? "").replace(/\/+$/, "");
    if (service && root !== service.root) continue;
    if (layer.layerId === wanted) return layer;
  }
  return null;
}

export function getMapView(): MapView | null {
  return mapElement?.view ?? null;
}

/**
 * The country feature as the web map holds it, carrying the layer's authored
 * pop-up template so a dock card can render the same Arcade pop-up a click does.
 * Geometry is left behind: the pop-up reads attributes only and the polygons are
 * large enough to be worth not moving.
 */
export async function getCountryFeature(where: string): Promise<unknown | null> {
  const layer = getCountryLayer();
  if (!layer) return null;
  try {
    await layer.load();
    const result = await layer.queryFeatures({
      where,
      outFields: ["*"],
      returnGeometry: false,
      num: 1,
    } as never);
    const feature = result?.features?.[0];
    if (!feature) return null;
    feature.popupTemplate = layer.popupTemplate;
    return feature;
  } catch {
    return null;
  }
}

function nextFrame(): Promise<void> {
  return new Promise((resolve) => {
    requestAnimationFrame(() => resolve());
  });
}

/**
 * The dock card opens in the same turn as the zoom. Waits for React to commit it
 * and for the view to take its new size, so the camera makes one smooth move to
 * the right place rather than landing and then correcting.
 */
async function whenViewResized(view: MapView): Promise<void> {
  await nextFrame();
  await nextFrame();

  const box = mapElement?.getBoundingClientRect();
  const width = Math.round(box?.width ?? 0);
  const height = Math.round(box?.height ?? 0);
  if (!width || !height) return;

  const resized = reactiveUtils.whenOnce(
    () => Math.round(view.size?.[0] ?? 0) === width && Math.round(view.size?.[1] ?? 0) === height,
  );
  // A size that never arrives must not strand the turn without a zoom.
  const giveUp = new Promise<void>((resolve) => {
    setTimeout(resolve, 500);
  });
  await Promise.race([resized, giveUp]);
}

async function frameExtent(view: MapView, target: Extent): Promise<void> {
  const framed = target.clone().expand(1.25);
  await whenViewResized(view);
  await view.goTo(framed, { animate: true, duration: 900, easing: "ease-in-out" });

  // Anything that resized the strip in flight leaves the country clipped. Correct
  // it with a second short move rather than a snap.
  await nextFrame();
  await nextFrame();
  if (!view.extent?.contains(target)) {
    await view.goTo(framed, { animate: true, duration: 350, easing: "ease-out" });
  }
}

export async function filterDestinations(where: string, label: string): Promise<number> {
  const layer = getCountryLayer();
  if (!layer) {
    console.warn("Map filter skipped: the country_chart layer was not found in the web map.");
    return 0;
  }

  layer.definitionExpression = where;
  const count = await layer.queryFeatureCount({ where });

  const view = mapElement?.view;
  if (view && count > 0) {
    try {
      const result = await layer.queryExtent({
        where,
        outSpatialReference: view.spatialReference,
      } as never);
      const extent = result?.extent;
      if (extent) {
        // A near-global selection has no useful extent of its own; anything
        // tighter zooms to the countries actually in the filter.
        if (extent.width > WORLD_SPAN * 0.92) {
          await fitToFullExtent({ animate: true });
        } else {
          await frameExtent(view, extent);
        }
      }
    } catch {
      // A filter that cannot be framed is still a valid filter.
    }
  }

  setMapFilter({ where, label, count });
  return count;
}

function removeFilterExpression(): void {
  const layer = getCountryLayer();
  if (layer) layer.definitionExpression = "";
  clearMapFilter();
}

/** Start-of-turn reset: drop the filter and get the US overlay out of the way. */
export function prepareForQuestion(): void {
  removeFilterExpression();
  setUsBoundaryVisible(false);
}

/** User-driven reset: restore the map to how the web map authored it and clear the cards. */
export function clearDestinationFilter(): void {
  removeFilterExpression();
  setUsBoundaryVisible(true);
  clearPanelsOnly();
  void fitToFullExtent({ animate: true });
}

export function isoListExpression(isoCodes: string[]): string | null {
  const unique = [...new Set(isoCodes.filter((code) => /^[A-Z]{3}$/.test(code)))];
  if (unique.length === 0) return null;
  return `iso3 IN ('${unique.join("','")}')`;
}

/** Filters the map to whatever destinations a related-table query returns. */
export async function filterDestinationsFrom(
  table: TableName,
  where: string,
  label: string,
): Promise<number> {
  const rows = await fetchAttributes(table, where, ["iso3"], 250);
  const expression = isoListExpression(rows.map((row) => String(row.iso3 ?? "")));
  if (!expression) return 0;
  return filterDestinations(expression, label);
}
