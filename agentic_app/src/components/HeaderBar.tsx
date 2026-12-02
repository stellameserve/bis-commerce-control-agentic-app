import { useSyncExternalStore } from "react";
import { clearDestinationFilter } from "../mapContext";
import { getPanelState, subscribe } from "../panelStore";
import type { HeaderContext } from "../provenance";

const TOTAL_DESTINATIONS = 200;
const TOTAL_ECCNS = 638;

/**
 * The classes, colours and thresholds of symbology_country_tier.arcade. The map
 * fill and this legend have no shared source, so they have to be changed together.
 */
const SEVERITY_CLASSES = [
  {
    label: "Embargo",
    color: "#e05a52",
    count: 4,
    detail: "Embargoed under EAR part 746. Every listed ECCN needs a licence.",
  },
  {
    label: "High",
    color: "#e0a341",
    count: 150,
    detail: `60% or more of the ${TOTAL_ECCNS} ECCN entries need a licence.`,
  },
  {
    label: "Moderate",
    color: "#5b9bd5",
    count: 43,
    detail: `25% to 59% of the ${TOTAL_ECCNS} ECCN entries need a licence.`,
  },
  {
    label: "Low",
    color: "#5fae7e",
    count: 3,
    detail: `Under 25% of the ${TOTAL_ECCNS} ECCN entries need a licence.`,
  },
];

function ResetIcon(): React.ReactElement {
  return (
    <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true" focusable="false">
      <path
        d="M13.2 6.4A5.4 5.4 0 1 0 13 10.4"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      <path d="M13.5 2.6v3.9h-3.9" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

interface HeaderBarProps {
  context: HeaderContext;
  onSignOut: () => void;
}

export default function HeaderBar({ context, onSignOut }: HeaderBarProps): React.ReactElement {
  const { filter, usBoundaryHidden } = useSyncExternalStore(subscribe, getPanelState);
  const altered = Boolean(filter) || usBoundaryHidden;
  const shown = filter ? filter.count : TOTAL_DESTINATIONS;

  return (
    <header className="topbar">
      <div className="topbar-identity">
        <div className="topbar-titleline">
          <h1 className="topbar-title">Commerce Export Controls</h1>
          <span className="demo-badge" title="Demonstration only — not for compliance decisions">
            Demo only
          </span>
        </div>
        <p className="topbar-description">
          A map of specific goods, software, and technology subject to export licensing
          authority under the US EAR
        </p>
      </div>

      <div className={`readout${altered ? " is-altered" : ""}`} aria-live="polite">
        <span className="readout-state" aria-hidden="true" />
        <span className="readout-label">
          {filter ? filter.label : usBoundaryHidden ? "All destinations" : "All destinations"}
        </span>
        <span className="readout-count">
          <b>{shown}</b>
          <span className="readout-total">/{TOTAL_DESTINATIONS}</span>
        </span>
        {altered ? (
          <button
            type="button"
            className="readout-reset"
            onClick={clearDestinationFilter}
            title="Reset the map"
          >
            <ResetIcon />
            Reset
          </button>
        ) : null}
      </div>

      <div className="legend" aria-label="Map legend: share of ECCN entries needing a licence">
        {SEVERITY_CLASSES.map((tier) => (
          <span className="legend-item" key={tier.label} tabIndex={0}>
            <i className="legend-dot" style={{ background: tier.color }} aria-hidden="true" />
            <span className="legend-label">{tier.label}</span>
            <span className="legend-tip" role="tooltip">
              <b>{tier.label}</b>
              {tier.detail}
              <span className="legend-tip-count">
                {tier.count} of {TOTAL_DESTINATIONS} destinations
              </span>
            </span>
          </span>
        ))}
      </div>

      <p className="topbar-source">
        <a
          className="source-agency"
          href="https://www.bis.gov/regulations/ear"
          target="_blank"
          rel="noreferrer noopener"
        >
          Bureau of Industry and Security
        </a>
        <span className="source-currency">
          eCFR <time dateTime={context.issueDate ?? undefined}>{context.issueDate ?? "not recorded"}</time>
        </span>
      </p>

      <div className="topbar-account">
        {context.initials ? (
          <span className="avatar" aria-hidden="true">
            {context.initials}
          </span>
        ) : null}
        <span className="account-name">{context.userName ?? "Signed in"}</span>
        <button type="button" className="ghost-button" onClick={onSignOut}>
          Sign out
        </button>
      </div>
    </header>
  );
}
