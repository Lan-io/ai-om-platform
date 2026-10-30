import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Served by serve_cockpit_api.py at / (LAN-155). dist/ is committed; the collector never runs Node.
export default defineConfig({
  plugins: [react()],
  base: "/",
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
