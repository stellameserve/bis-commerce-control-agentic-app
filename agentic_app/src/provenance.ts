import Portal from "@arcgis/core/portal/Portal.js";
import { PORTAL_URL, WEBMAP_ID } from "./config";
import { getCountryLayer } from "./mapContext";

export interface HeaderContext {
  issueDate: string | null;
  userName: string | null;
  initials: string | null;
}

export interface IntroFacts {
  issueDate: string | null;
  eccns: string | null;
  destinations: string | null;
  determinations: string | null;
}

const ISSUE_DATE = /as of\s*([0-9]{4}-[0-9]{2}-[0-9]{2})/i;

/**
 * The intro runs before the map exists, so it walks the web map's own JSON to the
 * service item rather than reading a layer.
 */
export async function loadIntroFacts(): Promise<IntroFacts> {
  const empty: IntroFacts = {
    issueDate: null,
    eccns: null,
    destinations: null,
    determinations: null,
  };
  try {
    const dataUrl = `${PORTAL_URL}/sharing/rest/content/items/${WEBMAP_ID}/data?f=json`;
    const data = (await (await fetch(dataUrl)).json()) as {
      operationalLayers?: { itemId?: string }[];
    };
    const itemId = data.operationalLayers?.find((layer) => layer.itemId)?.itemId;
    if (!itemId) return empty;

    const itemUrl = `${PORTAL_URL}/sharing/rest/content/items/${itemId}?f=json`;
    const item = (await (await fetch(itemUrl)).json()) as { description?: string };
    const text = (item.description ?? "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ");

    return {
      issueDate: ISSUE_DATE.exec(text)?.[1] ?? null,
      eccns: /([\d,]+)\s*ECCN entries/i.exec(text)?.[1] ?? null,
      destinations: /against\s*([\d,]+)\s*destinations/i.exec(text)?.[1] ?? null,
      determinations: /\(([\d,]+)\s*determinations\)/i.exec(text)?.[1] ?? null,
    };
  } catch {
    return empty;
  }
}

function initialsFrom(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "?";
  const first = parts[0][0] ?? "";
  const last = parts.length > 1 ? (parts[parts.length - 1][0] ?? "") : "";
  return (first + last).toUpperCase();
}

/** The currency line is read off the service's own item so it cannot go stale here. */
async function readIssueDate(): Promise<string | null> {
  const layer = getCountryLayer() as { portalItem?: { load: () => Promise<unknown>; description?: string } } | null;
  const item = layer?.portalItem;
  if (!item) return null;
  try {
    await item.load();
    const match = ISSUE_DATE.exec(item.description ?? "");
    return match?.[1] ?? null;
  } catch {
    return null;
  }
}

async function readUser(): Promise<{ userName: string | null; initials: string | null }> {
  try {
    const portal = new Portal({ url: PORTAL_URL });
    await portal.load();
    const name = portal.user?.fullName?.trim() || portal.user?.username?.trim() || null;
    return { userName: name, initials: name ? initialsFrom(name) : null };
  } catch {
    return { userName: null, initials: null };
  }
}

export async function loadHeaderContext(): Promise<HeaderContext> {
  const [issueDate, user] = await Promise.all([readIssueDate(), readUser()]);
  return { issueDate, ...user };
}
