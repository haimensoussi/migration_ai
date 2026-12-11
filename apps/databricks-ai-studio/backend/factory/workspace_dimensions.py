"""Workspace Integration : les 4 dimensions BUILD | WORK | MANAGE | GROW (composition pure, sans moteur ni table).

Le Workspace ne recrée rien : il rattache les plans de transformation qui partagent ses sources (ou qui le désignent
explicitement dans leur contexte), lit leur WorkforceSpec V2 et range les écrans existants dans 4 dimensions.
Chaque module porte un état calculé à partir de faits réels (sources, spec, objectifs validés, politique N4) :
`disponible`, `a_configurer`, `partiel` (capacité existante mais incomplète, avec la raison). Aucun libellé ou KPI
propre à un domaine métier n'est codé ici.
"""
from __future__ import annotations

import json
from typing import Any

DIMENSIONS = ("BUILD", "WORK", "MANAGE", "GROW")
TITRES = {"BUILD": "Construire mon organisation intelligente", "WORK": "Travailler avec mon AI Workforce",
          "MANAGE": "Piloter mon activité", "GROW": "Développer mon activité"}


def _ctx(v: Any) -> dict:
    if isinstance(v, dict):
        return v
    try:
        return json.loads(v) if v else {}
    except (TypeError, ValueError):
        return {}


def plan_tables(context: Any) -> set[str]:
    """Tables complètes (catalog.schema.table) du périmètre d'un plan, en minuscules."""
    per = _ctx(context).get("_perimetre") or {}
    cat, sch = per.get("catalogue") or "", per.get("schema") or ""
    return {f"{cat}.{sch}.{t}".lower() for t in per.get("tables") or [] if cat and sch and t}


def link_plans(workspace_id: str, sources: list[str] | tuple[str, ...], plans: list[dict]) -> list[dict]:
    """Plans rattachés : désignation explicite (context.workspace_id) ou sources communes avec le Workspace."""
    src = {s.lower() for s in sources or ()}
    out = []
    for p in plans:
        ctx = _ctx(p.get("context"))
        tables = plan_tables(ctx)
        common = sorted(src & tables)
        explicit = (ctx.get("workspace_id") or "") == workspace_id
        if not (explicit or common):
            continue
        out.append({"plan_id": p["plan_id"], "nom": p.get("name") or p["plan_id"], "statut": p.get("status") or "",
                    "lien": "explicite" if explicit else "sources communes", "sources_communes": common,
                    "recouvrement_pct": round(len(common) / len(tables) * 100) if tables else None})
    return sorted(out, key=lambda x: (x["lien"] != "explicite", -(x["recouvrement_pct"] or 0)))


def workforce_summary(workforce: dict | None) -> dict | None:
    """Résumé lisible d'un document WorkforceSpec V2 (active + préparation), sans recalcul."""
    spec = (workforce or {}).get("spec")
    if not spec:
        return None
    objs = spec.get("objectifs") or []
    saisis = [o for o in objs if o.get("origine") == "saisi"]          # les objectifs déduits ne sont que des hypothèses
    valides = [o for o in saisis if o.get("statut") == "valide"]
    emps = spec.get("employes") or []
    return {"spec_version": spec.get("spec_version"), "version": spec.get("version"), "statut": spec.get("statut"),
            "employes": len(emps), "managers": sum(1 for e in emps if e.get("role") == "AI Manager"
                                                     or (e.get("fiche_poste") or {}).get("role") == "AI Manager"),
            "equipes": len(spec.get("equipes") or []), "missions": len(spec.get("missions") or []),
            "livrables": len(spec.get("livrables") or []), "objectifs_saisis": len(saisis),
            "objectifs_valides": len(valides), "en_preparation": bool((workforce or {}).get("preparation")),
            "historique": len((workforce or {}).get("historique") or [])}


def _m(mid: str, titre: str, route: str | None, etat: str, detail: str, reutilise: str) -> dict:
    return {"id": mid, "titre": titre, "route": route, "etat": etat, "detail": detail, "reutilise": reutilise}


def dimensions(workspace: dict, plans: list[dict], *, n4_configure: bool = False) -> dict:
    """Modules des 4 dimensions. `workspace` : {sources, org_ref, kpis, travaux} ; `plans` : link_plans + `workforce`."""
    main = next((p for p in plans if p.get("workforce")), plans[0] if plans else None)
    wf = (main or {}).get("workforce")
    wf_route = f"/transform/plans/{main['plan_id']}/workforce" if main else None
    plan_route = f"/transform/plans/{main['plan_id']}" if main else "/transform/plans"
    nsrc, org = len(workspace.get("sources") or []), bool(workspace.get("org_ref"))
    no_plan = "Aucun plan de transformation ne partage les sources de ce Workspace : créez-en un dans l'EIA Factory."
    no_wf = "WorkforceSpec V2 non construite : onglet Build & Deploy de l'EIA Factory."
    actif = bool(wf and wf.get("statut") == "active")
    valides = (wf or {}).get("objectifs_valides", 0)
    autopilot_cond = [c for c, ok in (("WorkforceSpec active", actif), ("objectif validé par un humain", valides > 0)) if not ok]

    build = [
        _m("BUILD01", "EIA Factory", wf_route or plan_route, "disponible" if main else "a_configurer",
           f"Plan : {main['nom']} ({main['lien']})" if main else no_plan, "Transformation Center, AiWorkforce (MIG07)"),
        _m("BUILD02", "AI Employee Builder", "/transform/maker/agents", "disponible",
           f"{wf['employes']} AI Employees dans la WorkforceSpec" if wf else "Agent Builder existant", "Agent Builder, templates AG"),
        _m("BUILD03", "AI Team Builder", "/resources/teams", "disponible",
           f"{wf['equipes']} équipe(s), {wf['managers']} AI Manager(s)" if wf else "Team Builder existant", "Team Builder"),
        _m("BUILD04", "Knowledge Center", "/resources/knowledge", "disponible", "Collections, recherche, citations",
           "Knowledge Center"),
        _m("BUILD05", "Business Skills", "/transform/skills", "disponible", "SkillLLM et SkillCompute", "Catalogue de Skills"),
        _m("BUILD06", "AI Tools Center", "/transform/maker/tools", "disponible", "Registre d'outils et flux", "Registre d'outils"),
        _m("BUILD07", "Data Sources", None, "disponible" if nsrc else "a_configurer",
           f"{nsrc} source(s) autorisée(s)" if nsrc else "Aucune source autorisée dans le manifeste", "Manifeste du Workspace"),
        _m("BUILD08", "Marketplace", "/marketplace", "disponible", "Packs et blueprints", "Marketplace"),
        _m("BUILD09", "Versions et activation", wf_route, "disponible" if wf else "a_configurer",
           (f"Version {wf['spec_version']} v{wf['version']} · {wf['statut']}" + (" · version en préparation" if wf["en_preparation"] else ""))
           if wf else no_wf, "workforce_versions (MIG01)"),
    ]
    work = [
        _m("WORK01", "AI Workforce", wf_route, "disponible" if (wf or org) else "a_configurer",
           "Organigramme et Agent Mesh" if (wf or org) else "Organisation non générée", "OrgChart (MIG07), Agent Mesh"),
        _m("WORK02", "AI Employee Profile", wf_route, "disponible" if wf else "a_configurer",
           "Fiche de poste, expertise, autonomie" if wf else no_wf, "EmployeeCard (MIG07)"),
        _m("WORK03", "Mission Center", "/run/missions", "disponible",
           f"{wf['missions']} mission(s) dans la WorkforceSpec" if wf else "Missions EIA", "Mission Contracts, Autopilot"),
        _m("WORK04", "Business Deliverables", wf_route, "partiel",
           "Registre versionné existant ; vue centralisée par Workspace à venir", "DeliverableRegistry (MIG04)"),
        _m("WORK05", "Activity Center", None, "partiel",
           f"{len(workspace.get('travaux') or [])} activité(s) récente(s) ; filtres à venir", "Journal du Workspace"),
        _m("WORK06", "Communication Hub", "/hakim", "partiel",
           "HAKIM et notifications internes ; aucun envoi externe prouvé", "HAKIM, Action Center"),
        _m("WORK07", "Automation & Action Center", "/run/actions", "disponible", "Préparer, valider, exécuter, vérifier",
           "Action Center (N3, N4, liste blanche)"),
    ]
    manage = [
        _m("MANAGE01", "Business Cockpit", None, "disponible" if org else "a_configurer",
           "KPI réels calculés avec vos droits" if org else "Organisation non liée : KPI indisponibles", "cockpits.business_cockpit"),
        _m("MANAGE02", "Business Objectives", wf_route, "disponible" if wf else "a_configurer",
           f"{wf['objectifs_saisis']} objectif(s) saisi(s), {valides} validé(s)" if wf else no_wf, "objectives (MIG04)"),
        _m("MANAGE03", "HAKIM Autopilot", wf_route, "disponible" if wf and not autopilot_cond else ("partiel" if wf else "a_configurer"),
           ("Prêt à surveiller les objectifs validés" if not autopilot_cond else "Prérequis : " + ", ".join(autopilot_cond))
           if wf else no_wf, "autopilot (MIG05-06)"),
        _m("MANAGE04", "Decision Center", "/run/decisions", "disponible", "Décisions, justifications, validations", "Decision Center"),
        _m("MANAGE05", "Workforce Performance", None, "partiel", "Indicateurs d'exécution existants ; vue dédiée à venir",
           "Journaux d'exécution"),
        _m("MANAGE06", "Monitoring Center", "/governance/monitoring", "disponible", "Services, exécutions, erreurs", "Monitoring"),
        _m("MANAGE07", "Governance & Security", "/governance/policies", "disponible",
           f"N0-N3 actifs · N4 {'préautorisé (liste fermée)' if n4_configure else 'fermé'} · N5 désactivé", "Politiques, autonomy"),
    ]
    grow = [
        _m("GROW01", "Business Assessment", "/grow", "disponible", "Situation, écarts, risques", "GROW, assessment"),
        _m("GROW02", "Growth Opportunities", "/grow", "disponible", "Leviers et segments réels, sans lien causal affirmé",
           "Livrable growth (MIG05)"),
        _m("GROW03", "Prediction Center", wf_route or "/grow", "disponible" if wf else "partiel",
           "Méthode, erreur de test et fiabilité affichées", "forecast"),
        _m("GROW04", "Simulation Center", wf_route or "/grow", "disponible" if wf else "partiel",
           "Scénarios comparés, hypothèses explicites", "simulation"),
    ]
    mods = {"BUILD": build, "WORK": work, "MANAGE": manage, "GROW": grow}
    return {d: {"titre": TITRES[d], "modules": mods[d],
                "prets": sum(1 for x in mods[d] if x["etat"] == "disponible"), "total": len(mods[d])} for d in DIMENSIONS}
