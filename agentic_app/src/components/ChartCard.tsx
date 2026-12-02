import { useEffect, useRef } from "react";
import "@arcgis/charts-components/components/arcgis-chart";
import { layerFor } from "../ccl";
import type { ChartPanel } from "../panelStore";

const WEB_CHART_VERSION = "25.1.0";

function axisText(size: number): Record<string, unknown> {
  return {
    type: "chartText",
    visible: true,
    content: {
      type: "esriTS",
      color: [214, 214, 214, 255],
      font: { family: "Avenir Next", size, weight: "normal" },
    },
  };
}

// axes is typed optional but the renderer throws "There are no X axes on chart"
// without both entries, so they are always supplied.
function buildBarChartSpec(panel: ChartPanel): Record<string, unknown> {
  return {
    version: WEB_CHART_VERSION,
    type: "chart",
    dataFilters: { where: panel.where },
    rotated: true,
    background: [28, 28, 28, 255],
    legend: { type: "chartLegend", visible: false },
    series: [
      {
        type: "barSeries",
        id: "destination-count",
        name: panel.seriesName,
        x: panel.groupField,
        y: "count_result",
        query: {
          groupByFieldsForStatistics: [panel.groupField],
          outStatistics: [
            {
              statisticType: "count",
              onStatisticField: panel.statField,
              outStatisticFieldName: "count_result",
            },
          ],
        },
        fillSymbol: {
          type: "esriSFS",
          style: "esriSFSSolid",
          color: [58, 155, 217, 220],
          outline: { type: "esriSLS", style: "esriSLSSolid", color: [0, 0, 0, 0], width: 0 },
        },
      },
    ],
    axes: [
      {
        type: "chartAxis",
        visible: true,
        valueFormat: { type: "category", characterLimit: 28 },
        labels: axisText(10),
      },
      {
        type: "chartAxis",
        visible: true,
        valueFormat: { type: "number", intlOptions: {} },
        labels: axisText(10),
        integerOnlyValues: true,
        minimum: 0,
      },
    ],
  };
}

export default function ChartCard({ panel }: { panel: ChartPanel }): React.ReactElement {
  const chartRef = useRef<
    HTMLElement & {
      layer?: unknown;
      model?: unknown;
      xAxisLabelFormatter?: (value: unknown) => string;
    }
  >(null);

  useEffect(() => {
    let cancelled = false;

    void (async () => {
      const element = chartRef.current;
      if (!element) return;
      try {
        const layer = layerFor(panel.table);
        await layer.load();
        if (cancelled) return;
        // Rotated bars put the categories on the x axis.
        element.xAxisLabelFormatter = (value: unknown) =>
          panel.categoryLabels[String(value)] ?? String(value);
        element.layer = layer;
        element.model = buildBarChartSpec(panel);
      } catch (error) {
        console.error("Could not render the chart", error);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [panel]);

  return (
    <section className="card">
      <header className="card-head">
        <h2>{panel.title}</h2>
        <p>{panel.subtitle}</p>
      </header>

      <div className="stat-grid">
        {panel.stats.map((stat) => (
          <div className="stat" key={stat.label}>
            <span className={`stat-value tone-${stat.tone ?? "mid"}`}>{stat.value}</span>
            <span className="stat-label">{stat.label}</span>
          </div>
        ))}
      </div>

      <div
        className="chart-holder"
        style={{ height: Math.min(340, Math.max(128, panel.categoryCount * 44 + 56)) }}
      >
        <arcgis-chart ref={chartRef as never} hide-loader-animation error-policy="hide" />
      </div>

      {panel.note ? <p className="card-note">{panel.note}</p> : null}
    </section>
  );
}
