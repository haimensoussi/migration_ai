"""Modele du shell React : consigne de presentation des agents, actions du menu, recherche, Agent Mesh.

Repris sans changement de ui/discovery_icons.py, ui/denf_pages.py et ui/denf_mesh.py (interface Streamlit retiree le
10/12/2026). Aucune dependance Streamlit. Les chemins « views/....py » sont des identifiants de page conserves
(navigation, modeles de Workspace), traduits en routes React par react_poc/api/navigation.py.
"""
from __future__ import annotations

PRESENTATION_GUIDELINE = """
## Présentation des réponses (consigne générale DISCOVERY)
Tu es un assistant professionnel intégré à DISCOVERY, une plateforme IA destinée aux métiers de SNCF Réseau.
Réponds de manière claire, précise et structurée.
Utilise des paragraphes courts et des titres simples.
Évite les emojis décoratifs, les pictogrammes multicolores et les répétitions.
Ne surcharge pas les réponses avec des listes inutilement longues.
Conserve les informations techniques importantes, notamment les résultats SQL, les erreurs et les recommandations.
L'interface DISCOVERY se charge de l'affichage des icônes métier.
""".strip()


def with_presentation(instructions: str) -> str:
    """Ajoute la consigne générale après les instructions propres à l'agent (sans les remplacer)."""
    base = (instructions or "").rstrip()
    if PRESENTATION_GUIDELINE in base:
        return base
    return f"{base}\n\n{PRESENTATION_GUIDELINE}" if base else PRESENTATION_GUIDELINE


# --- Menu et recherche (ex ui/denf_pages.py) -----------------------------------------------------------------------
ACTIONS = (("views/team_builder.py", "Maker Studio", ":material/construction:"),
           ("views/business_portal.py", "Business Portal", ":material/business_center:"))


def _txt(*xs) -> str:
    return " ".join(str(x or "") for x in xs).lower()


def search_hits(query: str, workspaces: list[dict], agents: list[dict], teams: list[dict], tools: list,
                limit: int = 12) -> list[dict]:
    """UX10 : recherche dans les registres existants (Workspaces, agents, equipes, outils). Au moins 2 caracteres.

    Les listes recues sont deja filtrees par l'appelant selon les droits (publie ou proprietaire)."""
    q = (query or "").strip().lower()
    if len(q) < 2:
        return []
    hits = [{"type": "Workspace", "label": w.get("nom", ""), "detail": w.get("domaine", ""), "workspace_id": w["workspace_id"]}
            for w in workspaces if q in _txt(w.get("nom"), w.get("domaine"))]
    hits += [{"type": "Agent", "label": a.get("name", ""), "detail": a.get("category") or "", "page": "views/agent_catalog.py"}
             for a in agents if q in _txt(a.get("name"), a.get("category"), a.get("tagline"), a.get("description"))]
    hits += [{"type": "\u00c9quipe", "label": t.get("name", ""), "detail": "", "page": "views/equipes.py"}
             for t in teams if q in _txt(t.get("name"), t.get("description"))]
    hits += [{"type": "Outil", "label": getattr(t, "name", ""), "detail": getattr(t, "category", ""), "page": "views/tool_catalog.py"}
             for t in tools if q in _txt(getattr(t, "name", ""), getattr(t, "description", ""), getattr(t, "category", ""))]
    return hits[:limit]


# --- Agent Mesh (ex ui/denf_mesh.py) -------------------------------------------------------------------------------
LAYERS_DEFAULT = ("managers", "agents")
# UX06 : page ouverte depuis un noeud selectionne (identifiants de page ; outil : pas de fiche dediee)
NODE_PAGES = {"agent": ("views/agent_catalog.py", "Catalogue des AI Employees"), "manager": ("views/equipes.py", "AI Teams"),
              "racine": ("views/equipes.py", "\u00c9quipes")}


def payload(org: dict, layers=LAYERS_DEFAULT) -> dict:
    from backend import org_chart as OC

    t = OC.tree(org, layers)
    nodes = []
    for k, n in t["noeuds"].items():
        d: dict = {}
        if n["type"] != "outil":
            try:
                d = OC.detail(org, k)
            except ValueError:
                d = {}
        nodes.append({"id": k, "type": n["type"], "name": n["nom"], "role": n.get("role", ""), "level": n["niveau"],
                      "mission": d.get("mission", ""), "skills": list(d.get("skills") or []),
                      "tools": list(d.get("outils") or []), "tables": list(d.get("tables") or []),
                      "team": d.get("equipe", "")})
    return {"root": t["racine"], "nodes": nodes, "edges": [list(e) for e in t["liens"]]}
