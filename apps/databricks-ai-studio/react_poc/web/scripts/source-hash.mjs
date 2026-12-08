// Empreinte des sources du frontend : meme algorithme que react_poc/api/frontend.py (source_hash).
// sha256 sur chaque fichier (chemin POSIX relatif trie, NUL, contenu avec CRLF -> LF, NUL).
import { createHash } from "node:crypto";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { join } from "node:path";

export const ROOT_FILES = ["index.html", "package.json", "vite.config.ts", "tsconfig.json", "tailwind.config.js",
  "postcss.config.js", "components.json"];

function walk(base, rel, out) {
  for (const name of readdirSync(join(base, rel))) {
    const r = rel ? `${rel}/${name}` : name;
    if (statSync(join(base, r)).isDirectory()) walk(base, r, out);
    else out.push(r);
  }
  return out;
}

export function sourceFiles(webDir) {
  const files = ROOT_FILES.filter((f) => existsSync(join(webDir, f)));
  if (existsSync(join(webDir, "src"))) walk(webDir, "src", files);
  return files.sort();
}

export function sourceHash(webDir) {
  const h = createHash("sha256");
  const files = sourceFiles(webDir);
  for (const f of files) {
    const body = readFileSync(join(webDir, f)).toString("latin1").replace(/\r\n/g, "\n");
    h.update(f, "utf8").update("\0").update(body, "latin1").update("\0");
  }
  return { hash: h.digest("hex"), files: files.length };
}
