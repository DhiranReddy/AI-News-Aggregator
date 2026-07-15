import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// API runs on :8000 (configurable via VITE_API_BASE).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5174,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://localhost:8000",
        changeOrigin: true,
      },
    },
  },
});