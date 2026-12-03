"""V1.1 I5a — Modèles des pages Factory (L03) et Workspace (L13), sans Streamlit : les pages ne font qu'afficher.

- SERVICES : les 13 services de la Factory, chacun vers une page enregistrée dans la navigation (aucun lien mort).
- factory_home() : cartes des Workspaces et bandeau d'indicateurs (S08).
- workspace_home() : bandeau contextuel (S48), 4 dimensions (S47), organigramme (S57), travaux récents (S50).
Toutes les valeurs viennent des manifestes, du journal et de l'organisation liée : rien n'est codé en dur.
"""
from __future__ import annotations

from backend import org_chart as OC
from backend.factory import validation as V

FACTORY_HOME = "views/factory_home.py"
WORKSPACE_HOME = "views/workspace_home.py"

# (libellé, page, description) — 13 services, pages V1 réutilisées et pages V1.1.
SERVICES: list[tuple[str, str, str]] = [
    ("Accueil Factory", FACTORY_HOME, "Vue d'ensemble des Workspaces"),
    ("Accueil Workspace", WORKSPACE_HOME, "Les 4 dimensions du Workspace actif"),
    ("HakimAI", "views/hakim.py", "Créer, configurer et faire évoluer les Workspaces"),
    ("Transformation", "views/transformation.py", "Découverte des données et plan de transformation"),
    ("Team Builder", "views/team_builder.py", "Équipes d'agents métier"),
    ("Agent Builder", "views/agent_builder.py", "Conception d'agents"),
    ("Catalogue d'agents", "views/agent_catalog.py", "Modèles et agents disponibles"),
    ("Tool Builder", "views/tool_catalog.py", "Outils des agents"),
    ("Knowledge Center", "views/knowledge_center.py", "Documents et connaissances"),
    ("Agent Mesh", "views/agent_mesh.py", "Organisation des agents"),
    ("Centre de décisions", "views/decisions.py", "Validations humaines"),
    ("Cockpits", "views/factory_cockpit.py", "Business et Enterprise Cockpit des Workspaces"),   # I5c
    ("Monitoring", "views/monitoring.py", "Suivi technique"),
]
DIMENSIONS = ("Intelligence", "Données", "Performances", "Collaboration")
MAX_RECENT = 5


def factory_home(service, org_ref_known=lambda ref: False) -> dict:
    cards = []
    for w in service.workspaces():
        rep = V.report(service.engine, w["workspace_id"])
        m = service.engine.get(w["workspace_id"])
        cards.append({**w, "conformite": f"{rep['conformes']}/{rep['total']}", "conforme": rep["conforme"],
                      "organisation": bool(m.org_ref) and org_ref_known(m.org_ref)})
    active = [c for c in cards if c["statut"] != "archive"]
    kpis = [("Workspaces actifs", len(active)), ("Workspaces archivés", len(cards) - len(active)),
            ("Capacités activées", sum(len(c["capacites"]) for c in active)),
            ("Workspaces conformes", f"{sum(c['conforme'] for c in active)}/{len(active)}")]
    return {"cartes": cards, "kpis": kpis, "services": SERVICES}


def _journal(service, workspace_id: str) -> list[dict]:
    rows = [j for j in service.engine.store.journal if j[1] == workspace_id]
    return [{"date": j[0], "action": j[2], "detail": j[3]} for j in reversed(rows)]


def workspace_home(service, workspace_id: str, org: dict | None = None, layers=OC.LAYERS) -> dict:
    m = service.engine.get(workspace_id)
    rep = V.report(service.engine, workspace_id)
    journal = _journal(service, workspace_id)
    eia = (org or {}).get("eia") or {}
    tree = OC.tree(org, layers) if org else None
    principal = tree["noeuds"][tree["racine"]]["nom"] if tree else None
    dims = {
        "Intelligence": {"valeur": len(eia.get("agents") or {}), "libelle": "agents générés par AG10",
                         "detail": f"Manager principal : {principal}" if principal else "Organisation non générée"},
        "Données": {"valeur": len(m.sources), "libelle": "sources référencées",
                    "detail": "Aucune copie de données (Zero Data Ingestion)"},
        "Performances": {"valeur": f"{rep['conformes']}/{rep['total']}", "libelle": "contrôles conformes",
                         "detail": f"{len(m.caps())} capacité(s) activée(s)"},
        "Collaboration": {"valeur": len(eia.get("equipes") or []), "libelle": "équipes",
                          "detail": f"{len(eia.get('validations_humaines') or [])} validation(s) humaine(s) prévue(s)"},
    }
    return {"bandeau": {"nom": m.name, "domaine": m.domain, "statut": m.status, "revision": m.revision,
                        "derniere_activite": journal[0] if journal else None},
            "dimensions": dims, "organigramme": OC.svg(org, layers) if org else None, "principal": principal,
            "travaux": journal[:MAX_RECENT]}
