# BIS Commerce Control Agentic App

Demo content for the BIS CIO briefing: an ArcGIS-powered agentic web app over the Commerce Control List (CCL), plus the data pipelines that feed it.

| Folder | What it is |
| --- | --- |
| `agentic_app/` | React + Vite + ArcGIS Maps SDK / AI Components web app ("BIS Commerce Export Controls Assistant") |
| `commerce-control-list/` | Builds the joined CCL dataset from eCFR + the Country Chart, plus Arcade popups/symbology and a notebook to publish to ArcGIS Online |
| `knowledge_graph_setup/` | Synthetic semiconductor supply-chain workbook and loader for an ArcGIS Enterprise Knowledge Graph |
| `.agents/` | Agent skills used while building the demo (optional) |
| `CONTEXT.md` | Domain glossary |

## Prerequisites

- **Node.js 20+** and npm (for `agentic_app`)
- **ArcGIS Pro 3.x** (provides the `arcgispro-py3` conda env with `arcgis`, `arcpy`, `requests`, `lxml`, `openpyxl`) – or Python 3.11+ with `pip install arcgis requests lxml openpyxl`
- **Jupyter** (bundled with ArcGIS Pro) for the `.ipynb` notebooks
- An **ArcGIS Online** account with publishing privileges
- For the knowledge graph: **ArcGIS Enterprise 11.x** with ArcGIS Knowledge Server

## Deployment steps

### 1. Build the CCL dataset (optional – a prebuilt copy is in `commerce-control-list/dataset/`)

```powershell
cd commerce-control-list
python build_ccl_dataset.py
```

Pulls 15 CFR parts 738/740/774 from the eCFR API, joins them to `09_28_2026_country_chart_export.csv` and Living Atlas country polygons, and writes CSVs plus `dataset/ccl_country_chart.geojson`.

### 2. Publish to ArcGIS Online

Open `commerce-control-list/publish_to_arcgis_online.ipynb` in ArcGIS Pro (or Jupyter using the Pro Python env) and run all cells. Set `AUTH_MODE` at the top – `pro` (reuse ArcGIS Pro sign-in, works with MFA) is the simplest. The notebook publishes the GeoJSON as a hosted feature layer.

Then build a web map from that layer and apply the Arcade expressions in `commerce-control-list/*.arcade` (`popup_country*.arcade` for popups, `symbology_country_*.arcade` for styling, `indicator_*/data_*` for dashboard elements). Note the web map item ID.

### 3. (Optional) Load the knowledge graph into ArcGIS Enterprise

```powershell
cd knowledge_graph_setup
python build_workbook.py          # regenerate the synthetic workbook (already included)
python validate_coordinates.py    # sanity-check coordinates against Living Atlas
python load_to_enterprise.py --portal https://your.portal.com/portal --user youruser
```

Or run `load_knowledge_graph.ipynb`. Copy the resulting Knowledge Graph service URL.

### 4. Configure the web app

1. In ArcGIS Online, create an **Application** item (Developer credentials > OAuth 2.0) and add the redirect URL `http://localhost:5173` (plus your production URL).
2. Edit `agentic_app/src/config.ts`:
   - `APP_ID` – your OAuth client ID
   - `PORTAL_URL` – `https://www.arcgis.com` or your org/Enterprise portal
   - `WEBMAP_ID` – the web map from step 2
   - `KNOWLEDGE_GRAPH_URL` – the service URL from step 3 (leave empty to disable the knowledge agent)
3. Ensure the signed-in org has ArcGIS AI assistants enabled (required by `@arcgis/ai-components`).

### 5. Run locally

```powershell
cd agentic_app
npm install
npm run dev
```

Open http://localhost:5173 (the port is fixed – it must match the OAuth redirect URL).

### 6. Deploy

```powershell
cd agentic_app
npm run build
```

Upload the contents of `agentic_app/dist/` to any static host (Azure Static Web Apps, GitHub Pages, IIS, S3, or an ArcGIS Online/Enterprise web server). Add the hosted URL as a redirect URL on the OAuth application item from step 4.

## Notes

- `node_modules`, `dist`, `__pycache__` and the bundled `impeccable.exe` design-tool binaries were intentionally not committed.
- Knowledge graph data is synthetic (`DATA_STATUS = SYNTHETIC_DEMO`); geography and CCL data are real.
