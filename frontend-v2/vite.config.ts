import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Cockpit v2 (LAN-155) is served by serve_cockpit_api.py under /v2/.
export default defineConfig({
  plugins: [react()],
  base: "/v2/",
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
