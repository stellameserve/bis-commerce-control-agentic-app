import type { DetailedHTMLProps, HTMLAttributes, Ref } from "react";

type CustomElement<T = Record<string, unknown>> = DetailedHTMLProps<
  HTMLAttributes<HTMLElement>,
  HTMLElement
> &
  T & { ref?: Ref<never>; class?: string };

declare module "react" {
  namespace JSX {
    interface IntrinsicElements {
      "arcgis-map": CustomElement<{
        "item-id"?: string;
        onarcgisViewReadyChange?: (event: Event) => void;
      }>;
      "arcgis-chart": CustomElement<{ "error-policy"?: string; "hide-loader-animation"?: boolean }>;
      "arcgis-feature": CustomElement;
      "arcgis-assistant": CustomElement<{
        "reference-element"?: string;
        heading?: string;
        description?: string;
        "entry-message"?: string;
        "copy-enabled"?: boolean;
        "log-enabled"?: boolean;
        "feedback-enabled"?: boolean;
      }>;
      "arcgis-assistant-agent": CustomElement;
      "arcgis-assistant-navigation-agent": CustomElement<{ "reference-element"?: string }>;
      "arcgis-assistant-data-exploration-agent": CustomElement<{ "reference-element"?: string }>;
      "arcgis-assistant-help-agent": CustomElement<{ "reference-element"?: string }>;
      "arcgis-assistant-layer-styling-agent": CustomElement<{ "reference-element"?: string }>;
      "arcgis-assistant-knowledge-agent": CustomElement<{
        "reference-element"?: string;
        "service-url"?: string;
      }>;
    }
  }
}
