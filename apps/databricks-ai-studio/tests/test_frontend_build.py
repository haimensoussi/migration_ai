"""Frontend React precompile : empreinte des sources (Python == Node), controle de dist au deploiement, /api/health."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from react_poc.api import frontend as FE

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "react_poc" / "web" / "scripts"
NODE = shutil.which("node")


def _web(tmp: Path, crlf: bool = False) -> Path:
    w = tmp / "web"
    (w / "src" / "pages").mkdir(parents=True)
    nl = "\r\n" if crlf else "\n"
    (w / "index.html").write_bytes(f"<html>{nl}<div id=root></div>{nl}</html>{nl}".encode())
    (w / "package.json").write_bytes(b'{"name": "x"}\n')
    (w / "src" / "main.tsx").write_bytes(f"const a = '\u00e9t\u00e9';{nl}".encode())
    (w / "src" / "pages" / "A.tsx").write_bytes(b"export const A = 1;\n")
    return w


def _dist(w: Path, source_hash: str | None, assets=("assets/i.js",)):
    d = w / "dist"
    (d / "assets").mkdir(parents=True, exist_ok=True)
    (d / "index.html").write_text("".join(f'<script src="/{a}"></script>' for a in assets), encoding="utf-8")
    (d / "assets" / "i.js").write_text("x", encoding="utf-8")
    if source_hash:
        (d / "build-info.json").write_text(json.dumps({"source_hash": source_hash, "built_at": "t"}), encoding="utf-8")


def _check(w: Path):
    r = subprocess.run([NODE, str(SCRIPTS / "check-dist.mjs")], capture_output=True, text=True,
                       env={"DISCOVERY_WEB_DIR": str(w), "PATH": "/usr/bin:/bin"})
    return r.returncode, r.stdout + r.stderr


def test_hash_ignores_line_endings_and_covers_src(tmp_path):
    a, b = _web(tmp_path / "a"), _web(tmp_path / "b", crlf=True)
    assert FE.source_hash(a) == FE.source_hash(b)
    assert FE.source_files(a) == ["index.html", "package.json", "src/main.tsx", "src/pages/A.tsx"]
    before = FE.source_hash(a)[0]
    (a / "src" / "pages" / "A.tsx").write_text("export const A = 2;\n", encoding="utf-8")
    assert FE.source_hash(a)[0] != before


@pytest.mark.skipif(NODE is None, reason="node indisponible")
def test_node_and_python_compute_the_same_fingerprint(tmp_path):
    w = _web(tmp_path, crlf=True)
    out = subprocess.run([NODE, "--input-type=module", "-e",
                          f"import {{ sourceHash }} from '{(SCRIPTS / 'source-hash.mjs').as_uri()}';"
                          f"console.log(JSON.stringify(sourceHash({json.dumps(str(w))})))"],
                         capture_output=True, text=True, check=True).stdout
    node = json.loads(out)
    assert (node["hash"], node["files"]) == FE.source_hash(w)


@pytest.mark.skipif(NODE is None, reason="node indisponible")
def test_check_dist_blocks_missing_or_stale_builds(tmp_path):
    w = _web(tmp_path)
    code, msg = _check(w)
    assert code == 1 and "absent" in msg                                  # pas de dist
    _dist(w, FE.source_hash(w)[0], assets=("assets/i.js", "assets/manquant.css"))
    code, msg = _check(w)
    assert code == 1 and "manquant.css" in msg                            # asset reference absent
    shutil.rmtree(w / "dist")
    _dist(w, "0" * 64)
    code, msg = _check(w)
    assert code == 1 and "ne correspond pas" in msg                       # build d'une autre version
    _dist(w, FE.source_hash(w)[0])
    code, msg = _check(w)
    assert code == 0 and "a jour" in msg                                  # build conforme
    (w / "dist" / "build-info.json").unlink()
    code, msg = _check(w)
    assert code == 0 and "non verifiable" in msg                          # build sans empreinte : avertissement


def test_status_reports_freshness(tmp_path):
    w = _web(tmp_path)
    assert FE.status(w)["present"] is False
    _dist(w, FE.source_hash(w)[0])
    assert FE.status(w)["a_jour"] is True
    (w / "src" / "main.tsx").write_text("changed", encoding="utf-8")
    s = FE.status(w)
    assert s["a_jour"] is False and s["motif"] == "dist ne correspond pas aux sources"


def test_health_and_spa_fallback():
    fastapi = pytest.importorskip("fastapi")  # noqa: F841
    from fastapi.testclient import TestClient
    from react_poc.api import main as M
    c = TestClient(M.app)
    h = c.get("/api/health").json()
    assert h["ok"] is True and "present" in h["frontend"]
    assert c.get("/api/inconnue").status_code == 404
    if h["frontend"]["present"]:
        r = c.get("/transform/maker/agents")                              # route React profonde
        assert r.status_code == 200 and '<div id="root">' in r.text and r.headers["cache-control"] == "no-cache"
