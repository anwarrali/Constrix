import { defineConfig } from "vite";
import react, { reactCompilerPreset } from "@vitejs/plugin-react";
import babel from "@rolldown/plugin-babel";

// Cloudflare Pages sets CF_PAGES=1 during its build. Without VITE_API_BASE_URL the
// app would call /api/v1 on pages.dev and get index.html back, so stop the build.
if (process.env.CF_PAGES && !process.env.VITE_API_BASE_URL) {
  throw new Error(
    "VITE_API_BASE_URL is not set. Add it in Cloudflare Pages > Settings > " +
      "Variables and Secrets, e.g. https://api.example.com/api/v1",
  );
}

export default defineConfig({
  plugins: [react(), babel({ presets: [reactCompilerPreset()] })],
  css: {
    postcss: "./postcss.config.js",
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        target: process.env.VITE_BACKEND_URL || "http://localhost:8000",
        changeOrigin: true,
        secure: false,
      },
      "/ws": {
        target: process.env.VITE_WS_URL || "ws://localhost:8000",
        changeOrigin: true,
        ws: true,
      },
    },
  },
});
