import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import esriConfig from "@arcgis/core/config.js";
import "@arcgis/core/assets/esri/themes/dark/main.css";
// The components theme off Calcite CSS variables; without these the charts and
// assistant render their shapes but paint them invisible.
import "@esri/calcite-components/main.css";
import "@arcgis/map-components/main.css";
import "@arcgis/charts-components/main.css";
import "@arcgis/ai-components/main.css";
import "./styles.css";
import { configureAuth } from "./auth";
import App from "./App";

// Serve the SDK's own assets from the CDN so the dev server needs no copy step.
esriConfig.assetsPath = "https://js.arcgis.com/5.1/@arcgis/core/assets";

configureAuth();

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
