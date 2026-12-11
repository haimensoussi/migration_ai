"""V1 L11 — Recette globale par parcours (A, B, E, G) + transverses, harnais hors ligne et synthèse JSON.

Usage : python tests/recette_v1.py            -> exécute et imprime la synthèse (statut par parcours, critère de sortie)
        python tests/recette_v1.py --liste    -> plan de recette seul (parcours -> fichiers de tests)
Critère de sortie V1 : 0 bloquant (tous les parcours verts et harnais hors ligne complet).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARCOURS = {
    "A": {"titre": "Transformation complète (connexion -> ... -> apprentissage)",
          "tests": ["tests/test_v1_l5_transformation_center.py", "tests/test_v1_l6_team_builder.py",
                    "tests/test_v1_l9_action_center.py", "tests/test_v1_l10_learning.py"]},
    "B": {"titre": "Question / analyse (HAKIM, équipe, réponse citée)",
          "tests": ["tests/test_v1_l3_system_agents.py", "tests/test_v1_l7a_knowledge_center.py",
                    "tests/test_v2_runtime_opt.py"]},
    "E": {"titre": "Construire un composant (Find Skills -> brouillon -> test -> publication)",
          "tests": ["tests/test_v1_l8_marketplace.py", "tests/test_v1_l6_team_builder.py"]},
    "G": {"titre": "Demande hors droits ou refusée (explication, demande d'accès)",
          "tests": ["tests/test_v1_l4_governance.py", "tests/test_v1_l7b_knowledge_security.py",
                    "tests/test_v1_l2_workspaces.py"]},
    "T": {"titre": "Transverses (design, navigation, OPT-04)",
          "tests": ["tests/test_v1_l11_recette.py", "tests/test_lot0_navigation_coverage.py"]},
}


def _pytest(files: list[str]) -> dict:
    t0 = time.monotonic()
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--color=no", *files],
                       cwd=ROOT, capture_output=True, text=True)
    tail = (r.stdout.strip().splitlines() or [""])[-1]
    n = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|skipped|errors?)", tail)}
    return {"reussis": n.get("passed", 0), "echecs": n.get("failed", 0) + n.get("error", 0) + n.get("errors", 0),
            "ignores": n.get("skipped", 0), "duree_s": round(time.monotonic() - t0, 1), "resume": tail,
            "echecs_detail": [ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))][:20]}


def main() -> int:
    if "--liste" in sys.argv:
        print(json.dumps({"parcours": PARCOURS}, ensure_ascii=False))
        return 0
    out: dict = {"parcours": {}}
    for k, p in PARCOURS.items():
        res = _pytest(p["tests"])
        out["parcours"][k] = {**p, **res, "statut": "vert" if res["echecs"] == 0 and res["reussis"] else "rouge"}
    h = subprocess.run([sys.executable, "tests/offline_harness.py"], cwd=ROOT, capture_output=True, text=True)
    try:
        steps = json.loads(h.stdout[h.stdout.index("{"):])["etapes"]
        out["harnais"] = {"ok": sum(s.get("statut") == "ok" for s in steps), "total": len(steps)}
    except ValueError:
        out["harnais"] = {"ok": 0, "total": 0, "erreur": h.stderr[-500:]}
    out["bloquants"] = [k for k, v in out["parcours"].items() if v["statut"] != "vert"] + \
        ([] if out["harnais"]["total"] and out["harnais"]["ok"] == out["harnais"]["total"] else ["harnais"])
    out["critere_sortie_v1"] = "atteint" if not out["bloquants"] else "non atteint"
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not out["bloquants"] else 1


if __name__ == "__main__":
    sys.exit(main())
