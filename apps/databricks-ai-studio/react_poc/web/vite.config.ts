import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// En developpement, Vite relaie /api vers FastAPI (meme origine : pas de CORS, SSE conserve).
const api = process.env.DISCOVERY_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, proxy: { "/api": { target: api, changeOrigin: true } } },
  build: { outDir: "dist", chunkSizeWarningLimit: 1500 },
});
