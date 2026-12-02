import esriConfig from "@arcgis/core/config.js";
import esriId from "@arcgis/core/identity/IdentityManager.js";
import OAuthInfo from "@arcgis/core/identity/OAuthInfo.js";
import type Credential from "@arcgis/core/identity/Credential.js";
import { APP_ID, PORTAL_URL } from "./config";

const SHARING_URL = `${PORTAL_URL}/sharing`;

let configured = false;

export function configureAuth(): void {
  if (configured) return;
  configured = true;

  esriConfig.portalUrl = PORTAL_URL;
  esriConfig.applicationName = "BIS Commerce Export Controls Assistant";

  esriId.registerOAuthInfos([
    new OAuthInfo({
      appId: APP_ID,
      portalUrl: PORTAL_URL,
      popup: false,
      flowType: "auto",
    }),
  ]);
}

export interface OAuthReturnParams {
  code?: string;
  error?: string;
  errorDescription?: string;
}

/**
 * The authorization code and any error arrive in either the query string or the
 * fragment depending on the flow, so both are read before the SDK consumes them.
 */
export function readOAuthReturnParams(): OAuthReturnParams {
  const found: OAuthReturnParams = {};

  const scan = (raw: string): void => {
    if (!raw || raw.length < 2) return;
    const params = new URLSearchParams(raw.replace(/^[?#]/, ""));
    found.code ??= params.get("code") ?? undefined;
    found.error ??= params.get("error") ?? undefined;
    found.errorDescription ??= params.get("error_description") ?? undefined;
  };

  scan(window.location.search);
  scan(window.location.hash);
  return found;
}

export function stripOAuthReturnParams(): void {
  if (window.location.search || window.location.hash) {
    window.history.replaceState({}, document.title, window.location.pathname);
  }
}

/**
 * Rejects on every load without a session, including the load that follows the
 * OAuth redirect. That is a normal signed-out state, never an error, and nothing
 * here may destroy credentials or the PKCE state the return leg needs is lost.
 */
export async function getExistingCredential(): Promise<Credential | null> {
  try {
    return await esriId.checkSignInStatus(SHARING_URL);
  } catch {
    return null;
  }
}

export function signIn(): Promise<Credential> {
  return esriId.getCredential(SHARING_URL);
}

export function signOut(): void {
  esriId.destroyCredentials();
  window.location.replace(window.location.pathname);
}

export function isInFrame(): boolean {
  try {
    return window.top !== window.self;
  } catch {
    return true;
  }
}
