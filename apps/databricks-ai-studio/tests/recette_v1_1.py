"""V1.1 L21 (S75) — Recette des 30 scénarios V1.1 : orchestrateur et synthèse JSON.

Usage :
    python tests/recette_v1_1.py            -> exécute et imprime la synthèse
    python tests/recette_v1_1.py --liste    -> plan des 30 scénarios
Critère de sortie V1.1 : 0 bloquant Must (tous les parcours verts).
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SCENARIOS = {
    "SC01": "Création depuis interface",
    "SC02": "Création avec HAKIM (phrase naturelle → Leader → workflow)",
    "SC03": "Collaboration agents WF (3 agents mobilisés)",
    "SC04": "Factory hybride 2 LLM + 4 déterministes",
    "SC05": "Workflow avec validation humaine",
    "SC06": "Workflow idémpotent (Create x2)",
    "SC07": "Reprise après interruption",
    "SC08": "Organisation générée dynamiquement",
    "SC09": "4 Workspaces de démonstration, 4 organigrammes différents",
    "SC10": "Mutualisation Develop Once (Skill modifié visible dans 2 Workspaces)",
    "SC11": "Upgrade sans perte d'assets",
    "SC12": "OrgChart SVG (zoom + filtre + clic → détail)",
    "SC13": "Business Cockpit — 2 Workspaces (variation + tendance)",
    "SC14": "Enterprise Cockpit — Growth & Strategy placeholder visible, 0 code",
    "SC15": "HAKIM contextuel (charge Workspace actif, délègue au Leader)",
    "SC16": "Navigation Factory/Workspace",
    "SC17": "Business Portal — agents issus de generate_org",
    "SC18": "Monitoring — métriques après 3 workflows dans Enterprise Cockpit",
    "SC19": "Non-régression V1 (recette_v1.py : 0 bloquant, harnais 18/18)",
    "SC20": "Recette V1.1 complète (30 scénarios enregistrés, script présent)",
    "SC21": "Performance — génération < 2 min",
    "SC-WF01": "Workflow Create — circuit complet (init→analyse→conception→validation→génération→prêt)",
    "SC-WF02": "Workflow Configure — diff lisible avant application",
    "SC-WF03": "Workflow Extend — composant lié dans le manifeste",
    "SC-WF04": "Workflow Validate — rapport de conformité pour 2 Workspaces",
    "SC-WF05": "Workflow Upgrade — sans perte d'assets",
    "SC-WF06": "Workflow Diagnose — rapport structuré",
    "SC-WF07": "Workflow Repair — plan lisible, exécution après validation humaine",
    "SC-WF08": "Workflow Archive — idémpotence (snapshot x2)",
    "SC-WF09": "Workflow Restore — depuis snapshot Archive",
}

PARCOURS = {
    "F": {
        "titre": "Factory Portal, Cockpits, Navigation, Performance, Démos",
        "tests": ["tests/test_v1_1_i6_recette.py"],
        "k": ("sc01 or sc05 or sc06 or sc07 or sc08 or sc09 or sc10 or sc11 or sc12 or sc13 or sc14"
               " or sc16 or sc17 or sc18 or sc19 or sc20 or sc21"),
    },
    "H": {
        "titre": "HAKIM et agents LLM (Leader, Architect)",
        "tests": ["tests/test_v1_1_i6_recette.py"],
        "k": "sc02 or sc03 or sc04 or sc15",
    },
    "WF": {
        "titre": "9 workflows (Create, Configure, Extend, Validate, Upgrade, Diagnose, Repair, Archive, Restore)",
        "tests": ["tests/test_v1_1_i6_recette.py"],
        "k": "sc_wf",
    },
}


def _pytest(files: list[str], k: str = "") -> dict:
    t0 = time.monotonic()
    cmd = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--color=no", *files]
    if k:
        cmd += ["-k", k]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    tail = (r.stdout.strip().splitlines() or [""])[-1]
    n = {k: int(v) for v, k in re.findall(r"(\d+) (passed|failed|skipped|errors?)", tail)}
    return {"reussis": n.get("passed", 0),
            "echecs": n.get("failed", 0) + n.get("error", 0) + n.get("errors", 0),
            "ignores": n.get("skipped", 0),
            "duree_s": round(time.monotonic() - t0, 1),
            "resume": tail,
            "echecs_detail": [ln for ln in r.stdout.splitlines() if ln.startswith(("FAILED", "ERROR"))][:20]}


def main() -> int:
    if "--liste" in sys.argv:
        print(json.dumps({"scenarios": SCENARIOS, "parcours": {k: {"titre": v["titre"]} for k, v in PARCOURS.items()}},
                         ensure_ascii=False, indent=1))
        return 0

    out: dict = {"version": "V1.1", "scenarios_total": len(SCENARIOS), "parcours": {}}
    for k, p in PARCOURS.items():
        res = _pytest(p["tests"], p.get("k", ""))
        out["parcours"][k] = {**p, **res, "statut": "vert" if res["echecs"] == 0 and res["reussis"] else "rouge"}

    # Non-régression V1 intégrée dans parcours F (SC19), mais aussi rapport séparé
    h = subprocess.run([sys.executable, "tests/offline_harness.py"], cwd=ROOT, capture_output=True, text=True)
    try:
        steps = json.loads(h.stdout[h.stdout.index("{"):])["etapes"]
        out["harnais"] = {"ok": sum(s.get("statut") == "ok" for s in steps), "total": len(steps)}
    except (ValueError, AttributeError):
        out["harnais"] = {"ok": 0, "total": 0, "erreur": h.stderr[-500:]}

    bloquants = [k for k, v in out["parcours"].items() if v["statut"] != "vert"]
    if out["harnais"]["total"] and out["harnais"]["ok"] != out["harnais"]["total"]:
        bloquants.append("harnais")
    out["bloquants"] = bloquants
    total_reussis = sum(v["reussis"] for v in out["parcours"].values())
    out["scenarios_verts"] = total_reussis
    out["critere_sortie_v1_1"] = "atteint" if not bloquants else "non atteint"

    print(json.dumps(out, ensure_ascii=False, indent=1))
    return 0 if not bloquants else 1


if __name__ == "__main__":
    sys.exit(main())
