"""Frontend React precompile (react_poc/web/dist) : empreinte des sources et etat du build.

Meme algorithme que react_poc/web/scripts/source-hash.mjs : sha256 sur chaque fichier source (chemin POSIX relatif
trie, NUL, contenu avec CRLF -> LF, NUL). dist/build-info.json est ecrit par Vite a la compilation.
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

WEB_DIR = Path(__file__).resolve().parents[1] / "web"
ROOT_FILES = ("index.html", "package.json", "vite.config.ts", "tsconfig.json", "tailwind.config.js",
              "postcss.config.js", "components.json")


def source_files(web: Path = WEB_DIR) -> list[str]:
    files = [f for f in ROOT_FILES if (web / f).is_file()]
    if (web / "src").is_dir():
        files += [p.relative_to(web).as_posix() for p in (web / "src").rglob("*") if p.is_file()]
    return sorted(files)


def source_hash(web: Path = WEB_DIR) -> tuple[str, int]:
    h = hashlib.sha256()
    files = source_files(web)
    for f in files:
        h.update(f.encode("utf-8") + b"\0" + (web / f).read_bytes().replace(b"\r\n", b"\n") + b"\0")
    return h.hexdigest(), len(files)


def status(web: Path = WEB_DIR) -> dict:
    """Etat du frontend servi : present, fichiers references, empreinte du build et des sources."""
    dist = web / "dist"
    index = dist / "index.html"
    if not index.is_file():
        return {"present": False, "a_jour": False, "motif": "dist/index.html absent"}
    refs = re.findall(r'(?:src|href)="/([^"]+)"', index.read_text(encoding="utf-8"))
    missing = [r for r in refs if not (dist / r).is_file()]
    info_path = dist / "build-info.json"
    info = json.loads(info_path.read_text(encoding="utf-8")) if info_path.is_file() else {}
    code = source_hash(web)[0] if (web / "src").is_dir() else None
    build = info.get("source_hash")
    out = {"present": True, "fichiers_references": refs, "fichiers_manquants": missing,
           "empreinte_build": build, "empreinte_sources": code, "compile_le": info.get("built_at")}
    if missing:
        out.update(a_jour=False, motif="fichiers references absents")
    elif build is None:
        out.update(a_jour=None, motif="build-info.json absent : empreinte non verifiable")
    else:
        out.update(a_jour=build == code, motif="" if build == code else "dist ne correspond pas aux sources")
    return out
