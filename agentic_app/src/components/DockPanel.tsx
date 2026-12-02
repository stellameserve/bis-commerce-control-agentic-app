import { useSyncExternalStore } from "react";
import {
  clearChartPanel,
  clearCountryPanel,
  clearDetailPanel,
  getPanelState,
  subscribe,
} from "../panelStore";
import ChartCard from "./ChartCard";
import CountryCard from "./CountryCard";
import DetailCard from "./DetailCard";

export default function DockPanel(): React.ReactElement | null {
  const state = useSyncExternalStore(subscribe, getPanelState);
  const { chart, detail, country } = state;

  if (!chart && !detail && !country) return null;

  return (
    <aside className="dock">
      {country ? (
        <div className="dock-section">
          <button
            type="button"
            className="dock-close"
            aria-label="Close the country pop-up"
            onClick={clearCountryPanel}
          >
            ×
          </button>
          <CountryCard panel={country} />
        </div>
      ) : null}

      {chart ? (
        <div className="dock-section">
          <button
            type="button"
            className="dock-close"
            aria-label="Close the chart"
            onClick={clearChartPanel}
          >
            ×
          </button>
          <ChartCard panel={chart} />
        </div>
      ) : null}

      {detail ? (
        <div className="dock-section">
          <button
            type="button"
            className="dock-close"
            aria-label="Close the entry details"
            onClick={clearDetailPanel}
          >
            ×
          </button>
          <DetailCard panel={detail} />
        </div>
      ) : null}
    </aside>
  );
}
