import { useEffect, useRef } from "react";
import { getMapView } from "../mapContext";
import type { CountryPanel } from "../panelStore";

type FeatureElement = HTMLElement & { graphic?: unknown; view?: unknown };

/**
 * The layer's authored Arcade pop-up, rendered by the SDK rather than rebuilt
 * here, so the card and a click on the map always say the same thing.
 */
export default function CountryCard({ panel }: { panel: CountryPanel }): React.ReactElement {
  const ref = useRef<FeatureElement>(null);

  // graphic and view are element properties, not attributes, so JSX cannot set them.
  useEffect(() => {
    const element = ref.current;
    if (!element) return;
    // The view gives the Arcade expression its $map and $datastore context.
    element.view = getMapView() ?? undefined;
    element.graphic = panel.graphic;
  }, [panel.graphic]);

  return (
    <section className="card country-popup">
      <arcgis-feature ref={ref as never} />
    </section>
  );
}
