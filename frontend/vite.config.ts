import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backend = process.env.BROKER_BACKEND_URL ?? "http://localhost:8000";
const backendWs = backend.replace(/^http/, "ws");

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    strictPort: true,
    proxy: {
      "/token": backend,
      "/api": backend,
      "/twiml": backend,
      "/health": backend,
      "/ws": {
        target: backendWs,
        ws: true,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
    target: "es2020",
  },
});
