"""V1.1 — WF-AG05 Workspace Validation (service Python déterministe, 0 LLM) : 12 contrôles de conformité.

Chaque contrôle renvoie (ok, détail, réparable). Un contrôle en échec est une anomalie de conformité du Workspace
(pas une erreur technique). Les contrôles réparables sont traités par WF-REPAIR (lifecycle.repair).
"""
from __future__ import annotations

import json
from dataclasses import dataclass

from backend.factory import templates as T

REQUIRED_CONFIG = ("langue", "registre_kpi", "registre_skills", "registre_tools")
MAX_CONFIG_VALUE = 500                          # au-delà : soupçon de données métier embarquées
DATA_KEYS = ("rows", "data", "records", "dataframe", "valeurs")


@dataclass(frozen=True)
class Check:
    code: str
    label: str
    ok: bool
    detail: str = ""
    repairable: bool = False


def run(engine, workspace_id: str) -> list[Check]:
    m = engine.get(workspace_id)
    tpl = T.get(*m.template.split("@"))
    out = []

    def add(code, label, ok, detail="", repairable=False):
        out.append(Check(code, label, bool(ok), "" if ok else detail, repairable and not ok))

    miss = [c for c in tpl.ids() if c not in m.components]
    add("VC01", "Structure WS01-WS20 complète", not miss, f"manquants : {miss}", True)
    mand = [c.comp_id for c in tpl.components if c.mandatory and c.comp_id not in m.components]
    add("VC02", "Composants obligatoires", not mand, f"obligatoires absents : {mand}", True)
    bad = []
    for ref in m.assets:
        try:
            engine.assets.resolve(ref)
        except (KeyError, ValueError):
            bad.append(ref)
    add("VC03", "Registres initialisés (assets résolus)", not bad, f"références non résolues : {bad}")
    cfg = m.cfg()
    mc = [k for k in REQUIRED_CONFIG if k not in cfg]
    add("VC04", "Configuration standard", not mc, f"paramètres absents : {mc}", True)
    nav = engine.navigation(workspace_id)
    add("VC05", "Navigation générée", sum(len(v) for v in nav.values()) >= len(m.components),
        "menus incomplets", True)
    add("VC06", "AI Tools associés", any(a.startswith("tool:") for a in m.assets), "aucun outil associé", True)
    dep = []
    for c, v in m.caps().items():
        cap = engine.caps.get(c, v)
        if cap is None:
            dep.append(f"{c}@{v} absente du registre")
            continue
        others = {k: x for k, x in m.caps().items() if k != c}
        dep += [w for w in engine.caps.check(cap, {**others, c: v}, list(m.components), {"platform_admin"})
                if "dépendance" in w or "composant" in w]
    add("VC07", "Dépendances résolues", not dep, "; ".join(dep), True)
    others = [w for w in engine.store.manifests if w != workspace_id]
    blob = json.dumps({"a": m.assets, "c": m.config}, ensure_ascii=False)
    leak = [w for w in others if w in blob]
    add("VC08", "Isolation (aucune référence à un autre Workspace)", not leak, f"références croisées : {leak}")
    add("VC09", "Business Cockpit initialisé", "WS17" in m.components and "registre_kpi" in cfg,
        "WS17 ou registre KPI absent", True)
    add("VC10", "Agent Mesh initialisé", "WS12" in m.components, "WS12 absent", True)
    add("VC11", "Manifeste versionné", m.revision >= 1 and len(m.fingerprint()) == 16, "révision invalide")
    big = [k for k, v in cfg.items() if len(str(v)) > MAX_CONFIG_VALUE or k.lower() in DATA_KEYS]
    add("VC12", "Zero Data Ingestion", not big, f"paramètres suspects : {big}")
    return out


def report(engine, workspace_id: str) -> dict:
    checks = run(engine, workspace_id)
    ok = sum(c.ok for c in checks)
    return {"workspace_id": workspace_id, "conformes": ok, "total": len(checks), "conforme": ok == len(checks),
            "anomalies": [c.__dict__ for c in checks if not c.ok]}
