import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/static/dashboard-react/",
  server: {
    proxy: {
      "/hotspots": "http://127.0.0.1:8000",
      "/cells": "http://127.0.0.1:8000",
      "/burn-scar": "http://127.0.0.1:8000",
      "/predictions": "http://127.0.0.1:8000",
      "/meta": "http://127.0.0.1:8000",
      "/health": "http://127.0.0.1:8000",
      "/static": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "../../src/serving/static/dashboard-react",
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      output: {
        entryFileNames: "dashboard-react.js",
        chunkFileNames: "chunks/[name]-[hash].js",
        assetFileNames: (info) =>
          info.name && info.name.endsWith(".css")
            ? "dashboard-react.css"
            : "assets/[name]-[hash][extname]",
      },
    },
  },
});
