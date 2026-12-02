"""V1.1 L16 — Organigramme dynamique des agents métiers (S57 rendu, S58 détail, S59 filtre et zoom).

Données : l'organisation liée au Workspace (backend.eia_factory), jamais une liste d'agents codée en dur.
- Racine : manager métier principal (chef de l'équipe la plus large) ; autres managers au niveau suivant ;
  agents sous leur(s) manager(s) (un agent mutualisé apparaît une fois, relié à plusieurs managers) ; outils en option.
- SVG autonome : viewBox (zoom natif du navigateur), aucun script, textes échappés. Fonctions pures, aucune table.
Le branchement sur l'accueil de chaque Workspace (S47, L13) est réalisé en I5.
"""
from __future__ import annotations

from html import escape

LAYERS = ("managers", "agents", "outils")
W, H, GAP_X, GAP_Y, PAD = 190, 52, 24, 70, 20
COLORS = {"racine": "#0B3D91", "manager": "#1F6FB2", "agent": "#2E8B57", "outil": "#8A8A8A"}


def _tool_name(t) -> str:
    if isinstance(t, dict):
        return str(t.get("nom") or t.get("name") or t.get("tool_id") or "outil")
    return str(t)


def tree(org: dict, layers=LAYERS) -> dict:
    """Nœuds {cle: {cle, type, nom, role, niveau}} et liens [(parent, enfant)] pour les couches demandées."""
    layers = tuple(layers)
    bad = [x for x in layers if x not in LAYERS]
    if bad or "managers" not in layers:
        raise ValueError(f"Couches possibles : {', '.join(LAYERS)} (managers obligatoire)")
    eia = org.get("eia") or {}
    teams = [e for e in eia.get("equipes") or [] if e.get("chef_handle")]
    if not teams:
        raise ValueError("Organisation sans équipe : rien à afficher")
    agents = eia.get("agents") or {}
    principal = max(teams, key=lambda e: len(e.get("membres") or []))
    nodes, edges = {}, []
    for e in [principal] + [t for t in teams if t is not principal]:
        chef = e.get("chef") or {}
        nodes[e["chef_handle"]] = {"cle": e["chef_handle"], "type": "racine" if e is principal else "manager",
                                   "nom": chef.get("nom") or e["chef_handle"], "role": e.get("nom") or "",
                                   "niveau": 0 if e is principal else 1}
        if e is not principal:
            edges.append((principal["chef_handle"], e["chef_handle"]))
    if "agents" in layers:
        for e in teams:
            for key in e.get("membres") or []:
                a = agents.get(key)
                if a is None:
                    continue
                nodes.setdefault(key, {"cle": key, "type": "agent", "nom": a.get("nom") or key,
                                       "role": a.get("categorie_nom") or "", "niveau": 2})
                edges.append((e["chef_handle"], key))
        if "outils" in layers:
            for key in [k for k, n in nodes.items() if n["type"] == "agent"]:
                for t in agents[key].get("outils") or []:
                    tk = f"outil:{_tool_name(t)}"
                    nodes.setdefault(tk, {"cle": tk, "type": "outil", "nom": _tool_name(t), "role": "Outil",
                                          "niveau": 3})
                    edges.append((key, tk))
    return {"racine": principal["chef_handle"], "noeuds": nodes, "liens": list(dict.fromkeys(edges))}


def svg(org: dict, layers=LAYERS, selected: str | None = None) -> str:
    t = tree(org, layers)
    levels: dict[int, list] = {}
    for n in t["noeuds"].values():
        levels.setdefault(n["niveau"], []).append(n)
    rows = [levels[k] for k in sorted(levels)]
    width = PAD * 2 + max(len(r) for r in rows) * (W + GAP_X) - GAP_X
    height = PAD * 2 + len(rows) * (H + GAP_Y) - GAP_Y
    pos = {}
    for i, row in enumerate(rows):
        span = len(row) * (W + GAP_X) - GAP_X
        x0 = (width - span) / 2
        for j, n in enumerate(row):
            pos[n["cle"]] = (x0 + j * (W + GAP_X), PAD + i * (H + GAP_Y))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width:.0f} {height:.0f}" '
           f'width="100%" role="img" aria-label="Organigramme des agents" font-family="sans-serif">']
    for a, b in t["liens"]:
        (xa, ya), (xb, yb) = pos[a], pos[b]
        out.append(f'<line x1="{xa + W / 2:.0f}" y1="{ya + H:.0f}" x2="{xb + W / 2:.0f}" y2="{yb:.0f}" '
                   'stroke="#B0B7C3" stroke-width="1.5"/>')
    for key, n in t["noeuds"].items():
        x, y = pos[key]
        stroke = ' stroke="#F5A623" stroke-width="3"' if key == selected else ""
        out.append(f'<g id="{escape(key, quote=True)}"><title>{escape(n["nom"])} — {escape(n["role"])}</title>'
                   f'<rect x="{x:.0f}" y="{y:.0f}" width="{W}" height="{H}" rx="8" fill="{COLORS[n["type"]]}"{stroke}/>'
                   f'<text x="{x + W / 2:.0f}" y="{y + 21:.0f}" fill="#fff" font-size="13" text-anchor="middle">'
                   f'{escape(n["nom"][:28])}</text>'
                   f'<text x="{x + W / 2:.0f}" y="{y + 39:.0f}" fill="#E8EEF7" font-size="10" text-anchor="middle">'
                   f'{escape(n["role"][:34])}</text></g>')
    out.append("</svg>")
    return "".join(out)


def detail(org: dict, key: str) -> dict:
    """Panneau latéral : nom, rôle, Skills (étapes du cycle portées), outils, tables, KPI, équipes."""
    eia = org.get("eia") or {}
    for e in eia.get("equipes") or []:
        if e.get("chef_handle") == key:
            chef = e.get("chef") or {}
            return {"cle": key, "type": "manager", "nom": chef.get("nom") or key,
                    "role": chef.get("categorie_nom") or "Team Manager", "mission": e.get("mission") or "",
                    "equipe": e.get("nom"), "membres": list(e.get("membres") or []),
                    "skills": ["Coordonner", "Déléguer"], "outils": []}
    a = (eia.get("agents") or {}).get(key)
    if a is None:
        raise ValueError(f"Nœud inconnu : {key}")
    skills = [c["etape"] for d in eia.get("domaines") or [] for c in d.get("cycle") or [] if c.get("porteur") == key]
    return {"cle": key, "type": "agent", "nom": a.get("nom") or key, "role": a.get("categorie_nom") or "",
            "mission": a.get("mission") or "", "skills": list(dict.fromkeys(skills)),
            "outils": [_tool_name(t) for t in a.get("outils") or []], "tables": list(a.get("tables") or []),
            "kpis": list(a.get("kpis") or []), "equipes": list(a.get("equipes") or [])}
