// Controle du frontend precompile au deploiement Databricks Apps (script "build" du package.json racine).
// Aucune installation npm : on verifie seulement react_poc/web/dist.
// Echec si : index.html absent, fichier reference par index.html absent, ou empreinte de build-info.json
// differente des sources. Sans build-info.json (build anterieur a l'empreinte) : avertissement seulement.
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";
import { sourceHash } from "./source-hash.mjs";

export function checkDist(webDir) {
  const dist = join(webDir, "dist");
  const index = join(dist, "index.html");
  if (!existsSync(index)) return { ok: false, message: `${index} absent : compilez le frontend (npm run build) et committez dist.` };
  const refs = [...readFileSync(index, "utf8").matchAll(/(?:src|href)="\/([^"]+)"/g)].map((m) => m[1]);
  const missing = refs.filter((r) => !existsSync(join(dist, r)));
  if (missing.length) return { ok: false, message: `Fichiers references par dist/index.html absents : ${missing.join(", ")}` };
  const infoPath = join(dist, "build-info.json");
  const src = sourceHash(webDir);
  if (!existsSync(infoPath)) {
    return { ok: true, warning: true, message: `dist present (${refs.length} fichiers references), sans build-info.json : empreinte non verifiable. Empreinte des sources : ${src.hash}` };
  }
  const info = JSON.parse(readFileSync(infoPath, "utf8"));
  if (info.source_hash !== src.hash) {
    return { ok: false, message: `dist ne correspond pas aux sources : build ${info.source_hash} (${info.built_at}), sources ${src.hash}. Recompilez et committez dist.` };
  }
  return { ok: true, message: `dist a jour : empreinte ${src.hash} (${src.files} fichiers, compile le ${info.built_at}).` };
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) {
  const r = checkDist(process.env.DISCOVERY_WEB_DIR || fileURLToPath(new URL("..", import.meta.url)));
  console[r.ok ? (r.warning ? "warn" : "log") : "error"](`[DISCOVERY] ${r.message}`);
  process.exit(r.ok ? 0 : 1);
}
