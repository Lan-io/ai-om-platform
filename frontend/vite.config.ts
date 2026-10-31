import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Served by serve_cockpit_api.py at / (LAN-155). dist/ is committed; the collector never runs Node.
export default defineConfig({
  plugins: [react()],
  // Collector and default demo: "/". For a sub-path behind a reverse proxy build with
  // AION_BASE=/aion/ (see docs/ops-cloud-demo.md); the committed dist stays at "/".
  base: process.env.AION_BASE || "/",
  build: {
    outDir: "dist",
    emptyOutDir: true,
    sourcemap: false,
    assetsInlineLimit: 0,
  },
  server: {
    host: "127.0.0.1",
    proxy: {
      "/api": "http://127.0.0.1:8766",
      "/export": "http://127.0.0.1:8766",
    },
  },
});
