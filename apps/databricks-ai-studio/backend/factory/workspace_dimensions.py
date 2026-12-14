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


def link_plans(workspace_id: str, sources: list[str] | tuple[str, ...], plans: list[dict],
               explicit_only: bool = False) -> list[dict]:
    """Plans rattachés : désignation explicite (context.workspace_id) ou sources communes avec le Workspace.
    explicit_only (C03, Workspace autonome) : seuls les plans désignés par le Workspace, jamais un plan existant
    qui partage ses tables."""
    src = {s.lower() for s in sources or ()}
    out = []
    for p in plans:
        ctx = _ctx(p.get("context"))
        tables = plan_tables(ctx)
        common = sorted(src & tables)
        explicit = (ctx.get("workspace_id") or "") == workspace_id
        if not (explicit or (common and not explicit_only)):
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


def dimensions(workspace: dict, plans: list[dict], *, n4_configure: bool = False, autopilot_planifie: bool = False) -> dict:
    """Modules des 4 dimensions. `workspace` : {sources, org_ref, kpis, travaux} ; `plans` : link_plans + `workforce`."""
    main = next((p for p in plans if p.get("workforce")), plans[0] if plans else None)
    wf = (main or {}).get("workforce")
    wid = workspace.get("workspace_id")
    if wid:                       # C04 : Workspace autonome, les modules s'ouvrent dans ses onglets (aucun plan affiché)
        base = f"/workspaces/{wid}"
        wf_route = f"{base}?tab=BUILD" if main else None
        plan_route = f"{base}?tab=BUILD"
        no_plan = "EIA Factory du Workspace non initialisée : onglet BUILD."
        no_wf = "AI Workforce non construite : onglet BUILD (Discovery puis AI Workforce Architecture)."
        grow_route = f"{base}?tab=GROW"     # F : GROW s'ouvre dans le Workspace (route /grow conservée, plus liée ici)
        # Recette UX : chaque module s'ouvre dans l'onglet qui le porte (WORK, MANAGE), pas dans BUILD.
        work_route = f"{base}?tab=WORK" if main else None
        manage_route = f"{base}?tab=MANAGE" if main else None
        team_route = f"{base}?tab=BUILD"
    else:
        grow_route = "/grow"
        wf_route = f"/transform/plans/{main['plan_id']}/workforce" if main else None
        plan_route = f"/transform/plans/{main['plan_id']}" if main else "/transform/plans"
        no_plan = "Aucun plan de transformation ne partage les sources de ce Workspace : créez-en un dans l'EIA Factory."
        no_wf = "WorkforceSpec V2 non construite : onglet Build & Deploy de l'EIA Factory."
        work_route = manage_route = wf_route
        team_route = "/transform/eia-factory"
    nsrc, org = len(workspace.get("sources") or []), bool(workspace.get("org_ref"))
    actif = bool(wf and wf.get("statut") == "active")
    valides = (wf or {}).get("objectifs_valides", 0)
    autopilot_cond = [c for c, ok in (("WorkforceSpec active", actif), ("objectif validé par un humain", valides > 0)) if not ok]

    build = [
        _m("BUILD01", "EIA Factory", wf_route or plan_route, "disponible" if main else "a_configurer",
           ("EIA Factory du Workspace" if wid else f"Plan : {main['nom']} ({main['lien']})") if main else no_plan,
           "Transformation Center, AiWorkforce (MIG07)"),
        _m("BUILD02", "AI Employee Builder", "/transform/maker/agents", "disponible",
           f"{wf['employes']} AI Employees dans la WorkforceSpec" if wf else "Agent Builder existant", "Agent Builder, templates AG"),
        _m("BUILD03", "AI Workforce", team_route, "disponible",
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
        _m("WORK01", "AI Workforce", work_route, "disponible" if (wf or org) else "a_configurer",
           "Organigramme et Agent Mesh" if (wf or org) else "Organisation non générée", "OrgChart (MIG07), Agent Mesh"),
        _m("WORK02", "AI Employee Profile", work_route, "disponible" if wf else "a_configurer",
           "Fiche de poste, expertise, autonomie" if wf else no_wf, "EmployeeCard (MIG07)"),
        _m("WORK03", "Mission Center", "/run/missions", "disponible",
           f"{wf['missions']} mission(s) dans la WorkforceSpec" if wf else "Missions EIA", "Mission Contracts, Autopilot"),
        _m("WORK04", "Business Deliverables", None, "disponible" if wf else "a_configurer",
           "Catalogue des livrables possibles et livrables réellement produits (ci-dessous)" if wf else no_wf,
           "DeliverableRegistry (MIG04)"),
        _m("WORK05", "Activity Center", None, "disponible",
           "Journal du Workspace et événements EIA des plans rattachés, filtrables (ci-dessous)", "wf_journal, eia_events"),
        _m("WORK06", "Communication Hub", "/hakim", "partiel",
           "HAKIM et notifications internes ; aucun envoi externe prouvé", "HAKIM, Action Center"),
        _m("WORK07", "Automation & Action Center", "/run/actions", "disponible", "Préparer, valider, exécuter, vérifier",
           "Action Center (N3, N4, liste blanche)"),
    ]
    manage = [
        # LOT05 : un Workspace construit par son EIA Factory (WorkforceSpec) a un cockpit, même sans organisation
        # du portail historique (org_ref) ; ses KPI viennent de la Discovery du Workspace (KPI principal à choisir).
        _m("MANAGE01", "Business Cockpit", None, "disponible" if (org or wf) else "a_configurer",
           "KPI réels calculés avec vos droits" if org else ("KPI de la Discovery du Workspace : choisir le KPI principal "
           "(MANAGE)" if wf else "Discovery et AI Workforce non construites : KPI indisponibles"), "cockpits.business_cockpit"),
        _m("MANAGE02", "Business Objectives", manage_route, "disponible" if wf else "a_configurer",
           f"{wf['objectifs_saisis']} objectif(s) saisi(s), {valides} validé(s)" if wf else no_wf, "objectives (MIG04)"),
        _m("MANAGE03", "HAKIM Autopilot", manage_route, "disponible" if wf and not autopilot_cond else ("partiel" if wf else "a_configurer"),
           (("Prêt à surveiller les objectifs validés : " + ("déclenchement planifié configuré" if autopilot_planifie else
             "déclenchement manuel uniquement (aucun job planifié autorisé)"))
            if not autopilot_cond else "Prérequis : " + ", ".join(autopilot_cond))
           if wf else no_wf, "autopilot (MIG05-06)"),
        _m("MANAGE04", "Decision Center", "/run/decisions", "disponible", "Décisions, justifications, validations", "Decision Center"),
        _m("MANAGE05", "Workforce Performance", None, "disponible" if wf else "a_configurer",
           "Missions, livrables et exécutions mesurées par AI Employee ; gains non mesurés affichés comme tels" if wf else no_wf,
           "agent_kpi_daily, DeliverableRegistry"),
        _m("MANAGE06", "Monitoring Center", "/governance/monitoring", "disponible", "Services, exécutions, erreurs", "Monitoring"),
        _m("MANAGE07", "Governance & Security", "/governance/policies", "disponible",
           f"N0-N3 actifs · N4 {'préautorisé (liste fermée)' if n4_configure else 'fermé'} · N5 désactivé", "Politiques, autonomy"),
    ]
    grow = [
        _m("GROW01", "Business Assessment", grow_route, "disponible", "Situation, écarts, risques", "GROW, assessment"),
        _m("GROW02", "Growth Opportunities", grow_route, "disponible", "Leviers et segments réels, sans lien causal affirmé",
           "Livrable growth (MIG05)"),
        _m("GROW03", "Prediction Center", (grow_route if wid else wf_route) or "/grow", "disponible" if wf else "partiel",
           "Méthode, erreur de test et fiabilité affichées", "forecast"),
        _m("GROW04", "Simulation Center", (grow_route if wid else wf_route) or "/grow", "disponible" if wf else "partiel",
           "Scénarios comparés, hypothèses explicites", "simulation"),
    ]
    mods = {"BUILD": build, "WORK": work, "MANAGE": manage, "GROW": grow}
    return {d: {"titre": TITRES[d], "modules": mods[d],
                "prets": sum(1 for x in mods[d] if x["etat"] == "disponible"), "total": len(mods[d])} for d in DIMENSIONS}


# --- WS02 : vues WORK04 (livrables), WORK05 (activité), MANAGE05 (performance) -------------------------------------
def _employees(spec: dict) -> dict[str, dict]:
    return {e["id"]: e for e in spec.get("employes") or []}


def _name(emps: dict, eid: str) -> str:
    e = emps.get(eid) or {}
    return (e.get("fiche_poste") or {}).get("intitule") or (e.get("identite") or {}).get("nom") or eid or ""


def produced_for(spec: dict, records: list[dict]) -> list[dict]:
    """Livrables publiés qui appartiennent à cette WorkforceSpec (contrat, mission, objectif ou producteur connus)."""
    ids = {d["id"] for d in spec.get("livrables") or []}
    missions = {m.get("id") for m in spec.get("missions") or []}
    objs = {o.get("id") for o in spec.get("objectifs") or []}
    emps = set(_employees(spec))
    return [r for r in records if r.get("id") in ids or r.get("mission") in missions or r.get("objectif") in objs
            or r.get("producteur") in emps]


def _result_summary(res: object, limit: int = 140) -> str:
    """F : aperçu lisible du résultat structuré d'un livrable (clés et valeurs simples, tronqué)."""
    if not isinstance(res, dict):
        return "" if res is None else str(res)[:limit]
    parts = [f"{k} : {v}" for k, v in res.items() if isinstance(v, (str, int, float, bool))]
    parts += [f"{k} : {len(v)} élément(s)" for k, v in res.items() if isinstance(v, (list, dict))]
    s = " · ".join(parts)
    return s if len(s) <= limit else s[: limit - 1] + "…"


def deliverables_view(spec: dict, records: list[dict]) -> dict:
    """WORK04 : distingue le catalogue (contrats de la spec) des livrables réellement produits (registre, preuve >= L1)."""
    emps = _employees(spec)
    prod = produced_for(spec, records)
    last = {}
    for r in prod:
        if int(r.get("version") or 0) >= int((last.get(r["id"]) or {}).get("version") or 0):
            last[r["id"]] = r
    catalogue = [{"Livrable": d.get("nom") or d["id"], "Capacité": d.get("capacite"), "Producteur": _name(emps, d.get("producteur")),
                  "Mission": d.get("mission"), "Preuve cible": d.get("preuve_cible"), "Format": d.get("format"),
                  "Produit": f"v{last[d['id']]['version']}" if d["id"] in last else "non"} for d in spec.get("livrables") or []]
    produits = [{"Livrable": r.get("nom") or r["id"], "Version": r.get("version"), "Producteur": _name(emps, r.get("producteur")),
                 "Mission": r.get("mission") or "", "Objectif": r.get("objectif") or "", "Produit le": r.get("produit_le") or "",
                 "Preuve": r.get("preuve"), "Validation": r.get("validation"),
                 "Sources": ", ".join(str(s).split(".")[-1] for s in (r.get("sources") or [])[:5]),
                 "Résultat": _result_summary(r.get("resultat")), "ref": r.get("ref", "")}
                for r in sorted(prod, key=lambda x: x.get("produit_le", ""), reverse=True)]
    return {"catalogue": catalogue, "produits": produits, "possibles": len(catalogue), "produits_distincts": len(last),
            "versions": len(prod), "valides": sum(1 for r in prod if r.get("validation") == "valide")}


def activity_view(events: list[dict], journal: list[dict], *, kind: str = "", since: str = "", limit: int = 200) -> dict:
    """WORK05 : journal du Workspace + événements EIA (architecture, autopilote), du plus récent au plus ancien."""
    rows = [{"Date": str(e.get("created_at") or "")[:19], "Type": e.get("object_type") or "", "Objet": e.get("object_id") or "",
             "Événement": e.get("event_type") or "", "Acteur": e.get("actor") or ""} for e in events]
    rows += [{"Date": str(j.get("date") or "")[:19], "Type": "workspace", "Objet": j.get("detail") or "",
              "Événement": j.get("action") or "", "Acteur": j.get("acteur") or ""} for j in journal]
    types = sorted({r["Type"] for r in rows if r["Type"]})
    rows = [r for r in rows if (not kind or r["Type"] == kind) and (not since or r["Date"] >= since)]
    rows.sort(key=lambda r: r["Date"], reverse=True)
    return {"lignes": rows[:limit], "total": len(rows), "types": types}


def performance_view(spec: dict, deployment: dict | None, kpi_by_agent: dict[str, dict], records: list[dict],
                     days: int = 30) -> dict:
    """MANAGE05 : contribution mesurée par AI Employee. Les gains (temps, valeur) ne sont jamais estimés ici."""
    emps = _employees(spec)
    handle_to_agent = {a.get("handle"): a.get("agent_id") for a in (deployment or {}).get("agents") or []}
    key_to_agent = {a.get("cle"): a.get("agent_id") for a in (deployment or {}).get("agents") or []}
    prod = produced_for(spec, records)
    lignes = []
    for eid, e in emps.items():
        # le nom d'appel déployé peut différer (suffixe anti-collision) : la clé d'employé fait foi
        agent = key_to_agent.get(eid) or handle_to_agent.get((e.get("identite") or {}).get("handle"))
        k = kpi_by_agent.get(agent or "") or {}
        mine = [r for r in prod if r.get("producteur") == eid]
        lignes.append({"AI Employee": _name(emps, eid), "Rôle": (e.get("fiche_poste") or {}).get("role") or e.get("role") or "",
                       "Agent déployé": "oui" if agent else "non",
                       "Missions": sum(1 for m in spec.get("missions") or [] if m.get("employe") == eid),
                       "Livrables produits": len(mine), "Validés": sum(1 for r in mine if r.get("validation") == "valide"),
                       "Rejetés": sum(1 for r in mine if r.get("validation") == "rejete"),
                       "Actions L3": sum(1 for r in mine if r.get("preuve") == "L3"),
                       f"Conversations ({days} j)": k.get("conversations", 0), "Appels d'outils": k.get("appels_outils", 0),
                       "Succès outils": k.get("taux_succes_outils"), "Latence moy. (ms)": k.get("latence_moy_ms")})
    metier_keys = ("AI Employee", "Rôle", "Missions", "Livrables produits", "Validés", "Rejetés", "Actions L3")
    tech_keys = ("AI Employee", "Agent déployé", f"Conversations ({days} j)", "Appels d'outils", "Succès outils",
                 "Latence moy. (ms)")
    return {"lignes": lignes, "fenetre_jours": days,
            # F : performance métier (production, validation, preuve) distincte de la performance technique (exécution)
            "metier": [{k: x[k] for k in metier_keys} for x in lignes],
            "technique": [{k: x[k] for k in tech_keys} for x in lignes],
            "mesure": "Exécutions mesurées (agent_kpi_daily) et livrables publiés (registre).",
            "non_mesure": "Temps économisé, coûts et valeur métier : non mesurés, aucune estimation affichée."}
