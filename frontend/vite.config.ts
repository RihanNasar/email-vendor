import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "path";

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  // Vercel hosts our own website, so there the page always shows. See website/landing.tsx.
  define: { __WEBSITE__: JSON.stringify(Boolean(process.env.VERCEL_ENV)) },
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    proxy: {
      // Proxy API requests to backend
      '/api': {
        target: 'http://localhost:8000',
        changeOrigin: true,
        secure: false,
      },
      // The description of the API, linked from Settings, Connections
      '^/(docs|openapi.json)$': { target: 'http://localhost:8000', changeOrigin: true },
    }
  }
});
