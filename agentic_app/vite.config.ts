import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The OAuth client id mUdzcvAWZwxj7A7l registers exactly http://localhost:5173.
// Probing https://www.arcgis.com/sharing/oauth2/authorize returns 200 for that URL
// and 400 for the https form, so this server must stay on plain HTTP and port 5173.
export default defineConfig({
  plugins: [react()],
  server: {
    // Vite serves optimized dep chunks as immutable and caches them for a year.
    // When it re-optimizes it wipes node_modules/.vite/deps and rewrites the
    // chunks under new hashes, so a browser replaying a cached chunk asks for a
    // worker filename that no longer exists and the assistant dies on "Failed to
    // fetch dynamically imported module". The VS Code browser keeps its own
    // cache, which is why that one appears to work.
    headers: { "Cache-Control": "no-store" },
    host: "localhost",
    port: 5173,
    strictPort: true,
  },
});
