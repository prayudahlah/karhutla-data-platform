import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/static/peta-react/",
  server: {
    proxy: {
      "/hotspots": "http://127.0.0.1:8000",
      "/cells": "http://127.0.0.1:8000",
      "/meta": "http://127.0.0.1:8000",
      "/static": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "../../src/serving/static/peta-react",
    emptyOutDir: true,
    cssCodeSplit: false,
    rollupOptions: {
      output: {
        entryFileNames: "peta-react.js",
        chunkFileNames: "chunks/[name]-[hash].js",
        assetFileNames: (info) =>
          info.name && info.name.endsWith(".css")
            ? "peta-react.css"
            : "assets/[name]-[hash][extname]",
      },
    },
  },
});
