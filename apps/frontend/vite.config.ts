/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: { "@": path.resolve(import.meta.dirname, "src") },
  },
  // host: true expone el dev server fuera del contenedor (0.0.0.0);
  // strictPort evita que Vite se mueva a otro puerto y rompa el mapeo Docker.
  server: {
    host: true,
    port: 5173,
    strictPort: true,
    // El SPA y la API comparten origen (como detras del nginx de
    // produccion): la cookie de sesion viaja sola y no hace falta CORS.
    proxy: {
      "/api": {
        // En Docker es http://backend:8000 (apps/frontend/.env). Sin prefijo
        // VITE_: la lee solo esta config, nunca llega al bundle.
        target: process.env.API_PROXY_TARGET ?? "http://localhost:8000",
        ws: true,
        // En false: el backend tiene que ver el Host y el Origin reales del
        // navegador. El WebSocket rechaza con 1008 un Origin distinto del de
        // CAS_SERVICE_URL (app/websocket/dependencies.py).
        changeOrigin: false,
      },
    },
  },
  test: {
    // Hace fallar los tests que piden claves de i18n inexistentes.
    setupFiles: ["./src/test/setup.ts"],
    // El valor de .env.example, fijo: los tests no dependen del .env local.
    env: { VITE_API_BASE_URL: "/api/v1" },
  },
});
