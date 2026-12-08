import { writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath, URL } from "node:url";
import react from "@vitejs/plugin-react";
import { defineConfig, type Plugin } from "vite";
import { sourceHash } from "./scripts/source-hash.mjs";

// Empreinte des sources ecrite dans dist/build-info.json : verifiee au deploiement (scripts/check-dist.mjs)
// et exposee par /api/health. Calculee au debut du build : elle decrit exactement le code compile.
function buildInfo(): Plugin {
  const web = fileURLToPath(new URL(".", import.meta.url));
  let src = { hash: "", files: 0 };
  return {
    name: "discovery-build-info",
    apply: "build",
    buildStart() { src = sourceHash(web); },
    closeBundle() {
      writeFileSync(join(web, "dist", "build-info.json"), `${JSON.stringify({
        source_hash: src.hash, source_files: src.files, built_at: new Date().toISOString(), node: process.version,
      }, null, 2)}\n`);
    },
  };
}

// En developpement, Vite relaie /api vers FastAPI (meme origine : pas de CORS, SSE conserve).
const api = process.env.DISCOVERY_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react(), buildInfo()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: { port: 5173, proxy: { "/api": { target: api, changeOrigin: true } } },
  build: { outDir: "dist", chunkSizeWarningLimit: 1500 },
});
