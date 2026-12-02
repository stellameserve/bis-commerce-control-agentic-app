import { useCallback, useEffect, useRef, useState } from "react";
import "@arcgis/map-components/components/arcgis-map";
import "@arcgis/map-components/components/arcgis-feature";
import "@arcgis/ai-components/components/arcgis-assistant";
import "@arcgis/ai-components/components/arcgis-assistant-agent";
import "@arcgis/ai-components/components/arcgis-assistant-navigation-agent";
import "@arcgis/ai-components/components/arcgis-assistant-data-exploration-agent";
import "@arcgis/ai-components/components/arcgis-assistant-help-agent";
import "@arcgis/ai-components/components/arcgis-assistant-layer-styling-agent";
import "@arcgis/ai-components/components/arcgis-assistant-knowledge-agent";

import { KNOWLEDGE_GRAPH_URL, WEBMAP_ID } from "./config";
import {
  getExistingCredential,
  isInFrame,
  readOAuthReturnParams,
  signIn,
  signOut,
  stripOAuthReturnParams,
} from "./auth";
import { discoverService } from "./ccl";
import {
  fitToFullExtent,
  guardAgainstPoleDrift,
  lockZoomOut,
  prepareForQuestion,
  rememberHomeViewpoint,
  setMapElement,
} from "./mapContext";
import { clearAllPanels, clearPanelsOnly } from "./panelStore";
import { chartAgent } from "./agents/chartAgent";
import { eccnAgent } from "./agents/eccnAgent";
import DockPanel from "./components/DockPanel";
import HeaderBar from "./components/HeaderBar";
import Intro from "./components/Intro";
import SignInGate from "./components/SignInGate";
import Splash, { type BootStage } from "./components/Splash";
import { loadHeaderContext, type HeaderContext } from "./provenance";

type Phase = "checking" | "signed-out" | "signed-in";

const SUGGESTED_PROMPTS = [
  "How many countries require NS2?",
  "What percent of countries need a licence for 0A501?",
  "What is ECCN 0A501?",
  "Describe the controls for China",
];

export default function App(): React.ReactElement {
  const [phase, setPhase] = useState<Phase>("checking");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<string | null>(null);
  const [serviceError, setServiceError] = useState<string | null>(null);
  const [headerContext, setHeaderContext] = useState<HeaderContext>({
    issueDate: null,
    userName: null,
    initials: null,
  });
  const [boot, setBoot] = useState({
    map: false,
    service: false,
    assistant: false,
    fitted: false,
  });
  const [proceeded, setProceeded] = useState(false);
  const [bootTimedOut, setBootTimedOut] = useState(false);

  // A stage that never reports must not trap the user behind the splash.
  useEffect(() => {
    if (!proceeded) return;
    const timer = window.setTimeout(() => setBootTimedOut(true), 15000);
    return () => window.clearTimeout(timer);
  }, [proceeded]);

  const mapRef = useRef<(HTMLElement & { map?: unknown }) | null>(null);
  const inFrame = isInFrame();

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      const params = readOAuthReturnParams();
      const credential = await getExistingCredential();
      if (cancelled) return;

      if (credential) {
        setPhase("signed-in");
        setMessage(null);
      } else {
        setPhase("signed-out");
        // A code with no credential means the return leg failed; say why rather
        // than dropping the user back on an apparently dead sign-in button.
        if (params.error) {
          setMessage(`ArcGIS rejected the sign-in: ${params.errorDescription ?? params.error}`);
        } else if (params.code) {
          setMessage(
            "ArcGIS returned an authorization code but no session was created. " +
              "Check that the redirect URL registered on the app matches this page exactly.",
          );
        }
      }
      stripOAuthReturnParams();
    })();

    return () => {
      cancelled = true;
    };
  }, []);

  const handleSignIn = useCallback(() => {
    setBusy(true);
    setMessage(null);
    signIn()
      .then(() => {
        setPhase("signed-in");
      })
      .catch((error: unknown) => {
        setMessage(error instanceof Error ? error.message : String(error));
      })
      .finally(() => {
        setBusy(false);
      });
  }, []);

  const handleMapReady = useCallback(() => {
    const element = mapRef.current;
    if (!element?.map) return;
    setMapElement(element as never);
    setBoot((prev) => ({ ...prev, map: true }));
    guardAgainstPoleDrift();

    // Fit first: the home viewpoint and the zoom floor both derive from it.
    void fitToFullExtent().then(() => {
      rememberHomeViewpoint();
      lockZoomOut();
    });

    discoverService(element.map as never)
      .then(async () => {
        setBoot((prev) => ({ ...prev, service: true }));
        return loadHeaderContext();
      })
      .then(setHeaderContext)
      .catch((error: unknown) => {
        setServiceError(error instanceof Error ? error.message : String(error));
        setBoot((prev) => ({ ...prev, service: true }));
      });
  }, []);

  // The assistant resets its own properties while initializing, so the prompts are
  // applied only once it reports ready.
  const attachAssistant = useCallback((node: HTMLElement | null) => {
    if (!node) return;

    // Every question starts from a clean map and empty panels; the turn re-applies
    // whatever is relevant. arcgisSubmit covers typed input, the patch covers submitMessage.
    const reset = () => {
      prepareForQuestion();
      clearPanelsOnly();
      // The prompts are an opening offer, not a standing menu.
      (node as { suggestedPrompts?: string[] }).suggestedPrompts = [];
    };
    node.addEventListener("arcgisSubmit", reset);
    const host = node as { submitMessage?: (message: string) => Promise<void> };
    const original = host.submitMessage;
    if (typeof original === "function" && !("__filterResetPatched" in host)) {
      Object.defineProperty(host, "__filterResetPatched", { value: true });
      host.submitMessage = (message: string) => {
        reset();
        return original.call(node, message);
      };
    }

    node.addEventListener("arcgisReady", () =>
      setBoot((prev) => ({ ...prev, assistant: true })),
    );

    const ready = (node as { componentOnReady?: () => Promise<unknown> }).componentOnReady;
    void Promise.resolve(ready ? ready.call(node) : undefined).then(() => {
      (node as { suggestedPrompts?: string[] }).suggestedPrompts = SUGGESTED_PROMPTS;
    });
  }, []);

  const attachCustomAgent = useCallback(
    (registration: unknown) => (node: HTMLElement | null) => {
      if (node) (node as { agent?: unknown }).agent = registration;
    },
    [],
  );

  const handleSignOut = useCallback(() => {
    clearAllPanels();
    signOut();
  }, []);

  const bootStages: BootStage[] = [
    {
      id: "session",
      label: "Session",
      detail: headerContext.userName ?? "ArcGIS Online",
      done: phase === "signed-in",
    },
    { id: "map", label: "Web map", detail: "Commerce Export Controls", done: boot.map },
    {
      id: "service",
      label: "Control list",
      detail: boot.service ? "638 ECCNs · 200 destinations" : "Resolving related tables",
      done: boot.service,
    },
    {
      id: "assistant",
      label: "Assistants",
      detail: boot.assistant ? "6 agents registered" : "Registering agents",
      done: boot.assistant,
    },
  ];

  const coreReady = boot.map && boot.service && boot.assistant;

  // Map initialisation keeps nudging the view while components mount, so the
  // global fit is asserted again once everything has settled. The splash stays up
  // until it lands, so the extent behind it is the one the app opens with.
  useEffect(() => {
    if (!proceeded || !coreReady) return;
    void fitToFullExtent().then(() => {
      rememberHomeViewpoint();
      lockZoomOut();
      setBoot((prev) => ({ ...prev, fitted: true }));
    });
  }, [proceeded, coreReady]);

  const booted = (coreReady && boot.fitted) || bootTimedOut;
  const signedIn = phase === "signed-in";

  return (
    <>
      <SignInGate
        hidden={signedIn}
        busy={busy || phase === "checking"}
        message={message}
        inFrame={inFrame}
        onSignIn={handleSignIn}
      />

      {signedIn && !proceeded ? <Intro onProceed={() => setProceeded(true)} /> : null}

      {signedIn && proceeded ? <Splash active={!booted} stages={bootStages} /> : null}

      {signedIn ? (
        <div className="shell">
          <HeaderBar context={headerContext} onSignOut={handleSignOut} />

          {serviceError ? <div className="banner">{serviceError}</div> : null}

          <main className="stage">
            <div className="main-col">
              <div className="map-wrap">
                <arcgis-map
                  ref={mapRef as never}
                  id="main-map"
                  item-id={WEBMAP_ID}
                  onarcgisViewReadyChange={handleMapReady}
                />
              </div>

              <DockPanel />
            </div>

            {/* Held back so agent registration is real work the splash reports after Proceed. */}
            {proceeded ? (
              <arcgis-assistant
                ref={attachAssistant as never}
                class="assistant"
                reference-element="#main-map"
                heading="Export Controls Assistant"
                description="Explore the Commerce Control List and Country Chart in plain language."
                entry-message="Ask how many or what percent of countries require a control to see a chart beside the map, or ask about an ECCN to open its full entry."
                copy-enabled
                log-enabled
                feedback-enabled
              >
                <arcgis-assistant-navigation-agent reference-element="#main-map" />
                <arcgis-assistant-data-exploration-agent reference-element="#main-map" />
                <arcgis-assistant-help-agent reference-element="#main-map" />
                <arcgis-assistant-layer-styling-agent reference-element="#main-map" />
                {KNOWLEDGE_GRAPH_URL ? (
                  <arcgis-assistant-knowledge-agent
                    reference-element="#main-map"
                    service-url={KNOWLEDGE_GRAPH_URL}
                  />
                ) : null}
                <arcgis-assistant-agent ref={attachCustomAgent(chartAgent.registration) as never} />
                <arcgis-assistant-agent ref={attachCustomAgent(eccnAgent.registration) as never} />
              </arcgis-assistant>
            ) : (
              <div className="assistant assistant-placeholder" aria-hidden="true" />
            )}
          </main>
        </div>
      ) : null}
    </>
  );
}
