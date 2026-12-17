"""Outil render_dashboard : dashboard métier interactif dans le Chat, composé des moteurs existants.

- Chaque panneau est un visuel de render_chart (build_chart : requête contrôlée, lecture seule, tables de l'agent),
  y compris planning (gantt) et simulateur ; chaque groupe d'indicateurs est un render_kpi.
- Aucun nouveau moteur : composition, puis affichage par les composants du Chat (filtre commun côté navigateur).
- Un panneau en erreur est signalé sans bloquer les autres ; le dashboard échoue seulement si rien n'est affichable.
"""
from __future__ import annotations

import datetime as dt

from backend.tool_registry import ToolContext, ToolError
from tools.chart_tools import INTERACTIVE_KINDS, build_chart, summary
from tools.report_tools import render_kpi

MAX_PANELS = 8
MAX_KPI_GROUPS = 4


def _panel_summary(v: dict) -> dict:
    s = summary(v)
    keep = ("titre", "type", "lignes", "tronque", "statistiques_y", "planning", "simulation", "attention")
    out = {k: s[k] for k in keep if k in s}
    if s.get("apercu_complet") and len(v["lignes"]) <= 12:
        out["apercu"] = s["apercu"]
    return out


def render_dashboard(ctx: ToolContext, titre: str, panneaux: list | None = None, indicateurs: list | None = None,
                     description: str = "") -> dict:
    panneaux, indicateurs = list(panneaux or []), list(indicateurs or [])
    if not panneaux and not indicateurs:
        raise ToolError("Dashboard vide : au moins un panneau (requête + type) ou un groupe d'indicateurs.")
    if len(panneaux) > MAX_PANELS:
        raise ToolError(f"{MAX_PANELS} panneaux au plus.")
    if len(indicateurs) > MAX_KPI_GROUPS:
        raise ToolError(f"{MAX_KPI_GROUPS} groupes d'indicateurs au plus.")
    panels, kpis, errors = [], [], []
    for i, p in enumerate(panneaux, 1):
        p = p if isinstance(p, dict) else {}
        name = str(p.get("titre") or f"Panneau {i}")
        try:
            if not str(p.get("requete") or "").strip():
                raise ToolError("requête manquante")
            panels.append(build_chart(ctx, name, p["requete"], p.get("type") or "tableau", p.get("x") or "",
                                      p.get("y") or "", p.get("couleur") or "", p.get("limite") or 200,
                                      p.get("fin") or "", p.get("leviers"), INTERACTIVE_KINDS))
        except ToolError as e:
            errors.append(f"Panneau {i} « {name} » : {e}")
    for i, k in enumerate(indicateurs, 1):
        k = k if isinstance(k, dict) else {}
        try:
            if not k.get("requete") or not k.get("valeur"):
                raise ToolError("requete et valeur requises")
            kpis.append(render_kpi(ctx, k["requete"], k["valeur"], k.get("titre") or "", k.get("libelle") or "",
                                   k.get("reference") or "", k.get("format") or "nombre", k.get("unite") or "",
                                   k.get("sens") or "neutre", k.get("libelle_reference") or ""))
        except ToolError as e:
            errors.append(f"Indicateurs {i} « {k.get('titre') or ''} » : {e}")
    if not panels and not kpis:
        raise ToolError("Aucun panneau affichable. " + " ; ".join(errors))
    board = {"type": "dashboard", "titre": titre or "Dashboard", "description": str(description or "")[:400],
             "panneaux": panels, "kpis": [k["_ui_kpi"] for k in kpis], "erreurs": errors,
             "requete": "", "colonnes": [], "lignes": [], "tronque": any(p["tronque"] for p in panels),
             "cree_le": dt.datetime.now().isoformat(timespec="seconds")}
    out = {"titre": board["titre"], "panneaux": [_panel_summary(p) for p in panels],
           "indicateurs": [{"titre": k["titre"], "indicateurs": k["indicateurs"]} for k in kpis],
           "affichage": ("Le dashboard s'affiche sous la réponse : l'utilisateur peut filtrer, trier, changer de type "
                         "de graphique et ajuster les simulateurs sans nouvelle requête."),
           "note": "Valeurs calculées par l'application : ne citer que ces chiffres.", "_ui_chart": board}
    if errors:
        out["erreurs"] = errors
    return out
