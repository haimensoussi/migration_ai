"""EIA Factory L01 — WorkforceSpec : contrat central d'architecture de l'AI Workforce (version 1.0).

La WorkforceSpec est construite à partir des résultats existants (découverte, Data Mesh validé, conception EIA de
mesh_architect.design_eia) : elle ne relance ni découverte ni appel au modèle. Elle décrit employés, équipes,
objectifs, contrats de mission, contrats d'entrée et de sortie, livrables et preuves ; elle est stockée dans la
partie « eia » de l'architecture (eia_architectures), sans nouvelle table.

Règles :
- chaque élément porte son origine : decouvert (lu dans les données), deduit (calculé), hypothese (à confirmer par
  le métier), saisi (fourni par l'utilisateur) ; aucun seuil ni valeur cible n'est inventé ;
- aucun métier n'est codé : les rôles viennent des nœuds de design_eia, les capacités du catalogue générique ;
- un livrable n'est jamais « produit » à la construction : preuve L0 jusqu'à sa production réelle (lots L02-L03) ;
- même entrée (empreinte identique) : la spec existante est réutilisée telle quelle ; sinon nouvelle version.
Phase 2 : workspace_id et org_ref sont prévus dans le contrat, sans développement.
"""
from __future__ import annotations

import copy
import json
from typing import Any, Iterable

from backend.eia import agent_models as am
from backend.eia import org_designer as od
from backend.eia.contracts import TRIGGERS, fingerprint

# 2.0 (MIG01) : AI Employee = fiche de poste + Business Expertise Profile + Business Autonomy Profile ; N4 encadré.
SPEC_VERSION = "2.0"
ORIGINS = ("decouvert", "deduit", "hypothese", "saisi")
PILLARS = ("RUN", "TRANSFORM", "GROW")
MISSION_TYPES = ("ponctuelle", "recurrente", "evenementielle")
AUTONOMY = ("N0", "N1", "N2", "N3", "N4")    # N4 : actions réversibles préautorisées (backend.eia.autonomy)
AUTONOMY_DISABLED = ("N5",)
PROOFS = ("L0", "L1", "L2", "L3")      # texte, calcul, préparation, action réelle
CAP_STATUS = ("disponible", "partiel", "a_construire")

# Catalogue générique des capacités de production (§13) : statut constaté dans le code le 10/12/2026.
# producteurs = identifiants d'outils existants (tools.catalog) ; aucun moteur par métier.
CAPABILITIES: tuple[dict, ...] = (
    {"id": "analytics", "nom": "Analytics", "piliers": ["RUN"], "templates": ["AG01"],
     "producteurs": ["execute_sql", "get_table_profile", "render_chart", "render_kpi"], "statut": "disponible",
     "livrables": ["rapport analytique", "tableau", "graphique"], "preuve_max": "L1"},
    {"id": "reporting", "nom": "Reporting", "piliers": ["RUN"], "templates": ["AG01", "AG06"],
     "producteurs": ["export_excel", "generate_report"], "statut": "disponible",
     "livrables": ["classeur Excel", "rapport exécutif"], "preuve_max": "L1"},
    {"id": "visualization", "nom": "Visualization", "piliers": ["RUN"], "templates": ["AG01"],
     "producteurs": ["render_chart", "render_map", "render_smartart"], "statut": "disponible",
     "livrables": ["graphique", "carte", "schéma"], "preuve_max": "L1"},
    {"id": "monitoring", "nom": "Monitoring", "piliers": ["RUN"], "templates": ["AG01", "AG08"],
     "producteurs": ["eia_kpi", "eia_apercu_cycle", "render_kpi"], "statut": "disponible",
     "livrables": ["KPI", "alertes"], "preuve_max": "L1"},
    {"id": "prediction", "nom": "Prediction", "piliers": ["RUN", "TRANSFORM"], "templates": ["AG02"],
     "producteurs": ["eia_forecast"], "statut": "disponible",
     "livrables": ["prévision avec fiabilité mesurée (backtest)"], "preuve_max": "L1"},
    {"id": "simulation", "nom": "Simulation", "piliers": ["TRANSFORM", "GROW"], "templates": ["AG02", "AG03"],
     "producteurs": [], "statut": "partiel", "lot": "L03", "compute": ["scenario", "scenario_choice"],
     "limite": "Hypothèses saisies appliquées à la prévision de référence (backend.eia.simulation) ; pas de modèle "
               "causal ; pas encore d'outil HAKIM dédié.",
     "livrables": ["simulateur what-if", "comparateur de scénarios"], "preuve_max": "L1"},
    {"id": "optimization", "nom": "Optimization", "piliers": ["TRANSFORM"], "templates": ["AG03"],
     "producteurs": ["eia_affectation"], "statut": "partiel", "lot": "L03",
     "livrables": ["affectation des ressources", "scénario optimisé (L03)"], "preuve_max": "L1"},
    {"id": "strategy", "nom": "Strategy", "piliers": ["GROW"], "templates": ["AG03"],
     "producteurs": ["generate_report"], "statut": "partiel",
     "livrables": ["rapport stratégique"], "preuve_max": "L0"},
    {"id": "growth", "nom": "Growth", "piliers": ["GROW"], "templates": ["AG03"],
     "producteurs": ["generate_report"], "statut": "partiel",
     "livrables": ["plan de croissance", "opportunités"], "preuve_max": "L0"},
    {"id": "innovation", "nom": "Innovation", "piliers": ["GROW"], "templates": ["AG03"],
     "producteurs": ["kc_rechercher"], "statut": "partiel",
     "livrables": ["étude d'opportunité"], "preuve_max": "L0",
     "limite": "Aucune source externe autorisée configurée (http_call sur liste blanche)."},
    {"id": "planning", "nom": "Planning", "piliers": ["TRANSFORM"], "templates": ["AG04", "AG06"],
     "producteurs": ["eia_preparer_mission", "render_smartart"], "statut": "partiel",
     "livrables": ["planning", "jalons"], "preuve_max": "L2", "limite": "Aucun outil Gantt dédié."},
    {"id": "project_management", "nom": "Project Management", "piliers": ["TRANSFORM"],
     "templates": ["AG04", "AG06"], "producteurs": ["eia_preparer_mission", "eia_suivi_mission"],
     "statut": "partiel", "livrables": ["tâches", "dépendances"], "preuve_max": "L2"},
    {"id": "action", "nom": "Action", "piliers": ["RUN", "TRANSFORM", "GROW"], "templates": ["AG04"],
     "producteurs": ["eia_preparer_mission", "eia_suivi_mission"], "statut": "disponible",
     "livrables": ["plan d'action", "responsabilités"], "preuve_max": "L2"},
    {"id": "automation", "nom": "Automation", "piliers": ["RUN", "TRANSFORM"], "templates": ["AG04"],
     "producteurs": ["run_job", "flux_suivi"], "statut": "partiel",
     "livrables": ["workflow exécutable", "planification"], "preuve_max": "L3",
     "limite": "L3 seulement avec un job autorisé (AI_STUDIO_JOB_ALLOWLIST) ou un Flux publié."},
    {"id": "communication", "nom": "Communication", "piliers": ["RUN"], "templates": ["AG04", "AG01"],
     "producteurs": ["office_send"], "statut": "partiel",
     "livrables": ["message", "notification"], "preuve_max": "L3",
     "limite": "Power Automate Smart Office uniquement ; ni SMS, ni WhatsApp, ni téléphonie."},
    {"id": "evaluation", "nom": "Evaluation", "piliers": ["RUN", "TRANSFORM"], "templates": ["AG05"],
     "producteurs": ["eia_bilan_mission", "eia_kpi"], "statut": "disponible",
     "livrables": ["bilan prévu / réalisé"], "preuve_max": "L1"},
    {"id": "learning", "nom": "Learning", "piliers": PILLARS, "templates": ["AG05"],
     "producteurs": ["eia_bilan_mission"], "statut": "partiel",
     "livrables": ["enseignements à valider", "plan correctif"], "preuve_max": "L1"},
    {"id": "governance", "nom": "Governance", "piliers": ["RUN"], "templates": ["AG08"],
     "producteurs": ["get_table_lineage", "describe_table", "eia_apercu_cycle"], "statut": "partiel",
     "livrables": ["rapport de conformité", "traçabilité"], "preuve_max": "L1"},
)

# Livrable principal attendu de chaque template (type générique ; le contenu métier vient des Skills en L02).
MAIN_OUTPUT = {"AG01": ("analytics", "Diagnostic du périmètre"), "AG02": ("prediction", "Prévisions des KPI"),
               "AG03": ("strategy", "Recommandations priorisées"), "AG04": ("action", "Plan d'action"),
               "AG05": ("evaluation", "Bilan prévu / réalisé"), "AG06": ("planning", "Plan de mission de l'équipe"),
               "AG08": ("governance", "Rapport de conformité")}
# Étape du cycle -> (type de mission, déclencheur, niveau d'autonomie, politique d'approbation)
STEP_RULES = {"CAPTER": ("recurrente", "planifie", "N0", "aucune (lecture)"),
              "COMPRENDRE": ("recurrente", "planifie", "N0", "aucune (lecture)"),
              "PRÉDIRE": ("recurrente", "planifie", "N1", "aucune (calcul publié avec sa fiabilité)"),
              "ARBITRER": ("evenementielle", "evenement", "N1", "décision humaine (Decision Center)"),
              "EXÉCUTER": ("ponctuelle", "delegation", "N3", "validation humaine avant exécution"),
              "APPRENDRE": ("evenementielle", "evenement", "N1", "enseignement validé par un humain")}


STEP_ORDER = {"COORDONNER": -1, "CAPTER": 0, "COMPRENDRE": 1, "PRÉDIRE": 2, "ARBITRER": 3, "DÉCIDER": 4,
              "EXÉCUTER": 5, "APPRENDRE": 6}

# C05 — AI Strategy & Growth Manager : spécialisation de l'AG03 existant (aucun nouveau template, aucun AG11).
# Les 7 livrables stratégiques sont calculés par backend.eia.strategy_growth à partir des moteurs existants.
STRATEGY_FUNCTION = "strategy_growth"
STRATEGY_TITLE = "AI Strategy & Growth Manager"
STRATEGY_MARK = "strategy_growth@1"           # entre dans l'empreinte : une spec antérieure est reconstruite
STRATEGY_RESPONSIBILITIES = (
    "Analyser la performance du domaine", "Comprendre les facteurs de croissance et de décroissance",
    "Identifier les opportunités de croissance", "Anticiper les évolutions", "Simuler des scénarios stratégiques",
    "Comparer les options possibles", "Proposer et prioriser une stratégie de croissance",
    "Construire un plan de développement", "Coordonner les AI Employees concernés",
    "Proposer des actions aux décideurs", "Suivre les résultats", "Mesurer l'impact des décisions")
# (clé, livrable, capacité, étape du cycle, templates collaborateurs, preuve cible)
STRATEGY_DELIVERABLES = (
    ("business_assessment", "Business Assessment", "analytics", "COMPRENDRE", ("AG01",), "L1"),
    ("growth_opportunities", "Growth Opportunities", "growth", "COMPRENDRE", ("AG01",), "L1"),
    ("business_forecast", "Business Forecast", "prediction", "PRÉDIRE", ("AG02",), "L1"),
    ("strategic_scenarios", "Strategic Scenarios", "simulation", "PRÉDIRE", ("AG02",), "L1"),
    ("growth_strategy", "Growth Strategy", "strategy", "ARBITRER", (), "L1"),
    ("business_development_plan", "Business Development Plan", "planning", "ARBITRER", ("AG04", "AG06"), "L2"),
    ("business_impact_assessment", "Business Impact Assessment", "evaluation", "APPRENDRE", ("AG05",), "L1"),
)
STRATEGY_COLLABORATORS = ("AG01", "AG02", "AG04", "AG05", "AG06", "AG07")


class SpecError(ValueError):
    pass


def capability(cap_id: str) -> dict:
    c = next((x for x in CAPABILITIES if x["id"] == cap_id), None)
    if c is None:
        raise SpecError(f"Capacité inconnue : {cap_id}")
    return c


def capabilities_for(code: str) -> list[str]:
    return [c["id"] for c in CAPABILITIES if code in c["templates"]]


def check_catalog(known_tools: Iterable[str]) -> list[str]:
    """Chaque producteur déclaré doit exister dans le registre d'outils (aucune capacité fictive)."""
    known = set(known_tools)
    errs = [f"{c['id']} : producteur inconnu {p}" for c in CAPABILITIES for p in c["producteurs"] if p not in known]
    errs += [f"{c['id']} : template inconnu {t}" for c in CAPABILITIES for t in c["templates"] if t not in am.CATEGORIES]
    errs += [f"{c['id']} : statut {c['statut']}" for c in CAPABILITIES if c["statut"] not in CAP_STATUS]
    return errs


def inputs_fingerprint(discovery: dict, mesh: dict, eia: dict, objectives: Any = ()) -> str:
    """Empreinte des entrées : mêmes tables, colonnes, découpage, conception et objectifs -> même spec."""
    tables = sorted((t.get("table"), tuple(sorted(c.get("nom", "") for c in t.get("colonnes") or [])))
                    for t in (discovery or {}).get("tables") or [])
    doms = sorted((d.get("cle"), tuple(sorted(d.get("tables") or []))) for d in (mesh or {}).get("domaines") or [])
    agents = sorted((k, a.get("categorie"), tuple(a.get("equipes") or [])) for k, a in ((eia or {}).get("agents") or {}).items())
    return fingerprint(SPEC_VERSION, json.dumps([tables, doms, agents, list(objectives or []), STRATEGY_MARK],
                                                sort_keys=True, default=str))


def _strategy_growth(employees: dict[str, dict], missions: list[dict], deliverables: list[dict],
                     teams: list[dict]) -> list[str]:
    """C05 : l'AG03 devient l'AI Strategy & Growth Manager (missions et 7 livrables stratégiques, collaboration).

    Un seul porteur des livrables par spec (le premier AG03, mutualisé à la conception) ; renvoie les avertissements.
    """
    ag03 = [e for e in employees.values() if e["template"] == "AG03"]
    if not ag03:
        return ["Aucun AG03 dans la conception : AI Strategy & Growth Manager absent (relancez la conception AG10)."]
    lead = ag03[0]
    emp = lead["id"]
    dom = next((m["domaine"] for m in missions if m["employe"] == emp), "")
    for e in ag03:
        e["fonction"] = STRATEGY_FUNCTION
        e["role_metier"] = STRATEGY_TITLE if e is lead else f"{STRATEGY_TITLE} ({e.get('role_metier') or e['id']})"
        e["responsabilites"] = list(STRATEGY_RESPONSIBILITIES)
    by_tpl: dict[str, list[str]] = {}
    for e in employees.values():
        if e["id"] != emp:
            by_tpl.setdefault(e["template"], []).append(e["id"])
    lead["collaboration"] += [k for t in STRATEGY_COLLABORATORS for k in by_tpl.get(t, [])]
    managers = [t["manager"] for t in teams if emp in t["membres"]]
    prev_mid = ""
    for key, name, cap, step, collab, proof in STRATEGY_DELIVERABLES:
        mid, did = f"m-{emp}-sg-{key}"[:100], f"d-{emp}-sg-{key}"[:100]
        if any(m["id"] == mid for m in missions):
            continue
        mtype, trig, auto, appr = STEP_RULES[step]
        # dépendances = données amont seulement (AG01, AG02) ; AG04 / AG05 / AG06 sont des collaborateurs en aval
        ups = [d["id"] for d in deliverables
               if d["producteur"] in {k for t in collab if t in ("AG01", "AG02") for k in by_tpl.get(t, [])}]
        c = capability(cap)
        inputs = {"id": f"in-{mid}", "sources": lead["contexte"]["tables"], "kpis": lead["contexte"]["kpis"],
                  "documents": [], "connaissances": [], "parametres": [], "hypotheses": [],
                  "livrables_amont": sorted(set(ups)), "formats": ["tables Delta (source)"], "qualite": [],
                  "fraicheur": "", "permissions": "droits de l'utilisateur (lecture à la source)", "dependances": [],
                  "disponibilite": "", "origine": "deduit"}
        missions.append({"id": mid, "objectif": "", "type": "ponctuelle", "employe": emp, "declencheur": "demande",
                         "etape": step, "domaine": dom, "entree": inputs, "skills": [], "outils": lead["outils"],
                         "sortie": did, "dependances": [prev_mid] if prev_mid else [], "priorite": "haute",
                         "echeance": "", "budget": None, "criteres_reussite": [], "autonomie": auto if auto != "N3" else "N1",
                         "approbation": appr if auto != "N3" else "décision humaine (Decision Center)",
                         "erreurs": "échec tracé, jamais silencieux", "escalade": "AI Manager puis HAKIM",
                         "suivi": lead["kpi"], "statut": "a_valider", "origine": "deduit", "fonction": STRATEGY_FUNCTION})
        deliverables.append({"id": did, "nom": name, "capacite": cap, "producteur": emp, "domaine": dom,
                             "mission": mid, "entree": inputs["id"], "skills": [], "sources": inputs["sources"],
                             "outils": list(c["producteurs"]), "format": "livrable calculé (strategy_growth)",
                             "schema": {}, "qualite": [], "frequence": "à la demande", "declencheurs": ["demande"],
                             "consommateurs": list(managers), "reutilisation": "même périmètre, droits et validité",
                             "validite": "", "confidentialite": "interne", "validation": "à valider",
                             "tracabilite": {"mission": mid, "sources": inputs["sources"]}, "hypotheses": [],
                             "limites": ["Aucun lien causal démontré ; recommandations soumises à décision humaine."],
                             "preuve": "L0", "preuve_cible": proof, "statut": "a_produire", "origine": "deduit",
                             "fonction": STRATEGY_FUNCTION, "cle_strategique": key})
        lead["missions"].append(mid)
        lead["entrees"].append(inputs["id"])
        lead["sorties"].append(did)
        prev_mid = mid
    lead["declencheurs"] = sorted(set(lead["declencheurs"]) | {"demande"})
    return [] if len(ag03) == 1 else [f"{len(ag03)} AG03 : mutualisez AG03 à la conception pour un seul AI Strategy & Growth Manager."]


def _objectives(given: Any, mesh: dict, eia: dict) -> list[dict]:
    out = []
    for i, o in enumerate(given or [], 1):
        o = dict(o)
        out.append({"id": o.get("id") or f"obj-{i}", "description": str(o.get("description") or "")[:300],
                    "domaine": o.get("domaine") or "", "responsable": o.get("responsable") or "",
                    "kpi_ref": o.get("kpi_ref") or "", "valeur_initiale": o.get("valeur_initiale"),
                    "valeur_cible": o.get("valeur_cible"), "echeance": o.get("echeance") or "",
                    "budget": o.get("budget"), "contraintes": list(o.get("contraintes") or []),
                    "priorite": o.get("priorite") or "moyenne", "parent_id": o.get("parent_id") or "",
                    "contribution_cible": o.get("contribution_cible"), "employes": list(o.get("employes") or []),
                    "missions": [], "kpi_suivi": list(o.get("kpi_suivi") or []),
                    "criteres_reussite": list(o.get("criteres_reussite") or []), "statut": "a_valider",
                    "origine": "saisi"})
    if out:
        return out
    for d in (mesh or {}).get("domaines") or []:        # candidats : un objectif de pilotage par KPI, sans cible
        for k in d.get("kpis") or []:
            kid = k if isinstance(k, str) else k.get("id", "")
            out.append({"id": f"obj-{d['cle']}-{kid}"[:80], "description": f"Piloter {kid} ({d['nom']})",
                        "domaine": d["cle"], "responsable": "", "kpi_ref": kid, "valeur_initiale": None,
                        "valeur_cible": None, "echeance": "", "budget": None, "contraintes": [], "priorite": "moyenne",
                        "parent_id": "", "contribution_cible": None, "employes": [], "missions": [],
                        "kpi_suivi": [kid], "criteres_reussite": [], "statut": "a_valider", "origine": "hypothese"})
    return out


def _employee(key: str, a: dict, manager: str = "") -> dict:
    code = a["categorie"]
    return {"id": key, "identite": {"nom": a.get("nom"), "handle": a.get("handle"), "description": a.get("mission", "")},
            "role_metier": a.get("nom"), "template": code, "template_nom": am.CATEGORIES[code]["nom"],
            "statut_template": am.MODELS[code].status if code in am.MODELS else "inconnu",
            "capacites": capabilities_for(code), "responsabilites": [a.get("mission", "")] if a.get("mission") else [],
            "skills": [], "contexte": {"tables": list(a.get("tables") or []), "kpis": list(a.get("kpis") or []),
                                       "domaines": list(a.get("domaines") or [])},
            "objectifs": [], "missions": [], "entrees": [], "sorties": [], "outils": list(a.get("outils") or []),
            "collaboration": [], "equipes": list(a.get("equipes") or []), "manager": manager,
            "declencheurs": [], "kpi": list(a.get("kpis") or []), "valeur": {"estimee": None, "simulee": None,
                                                                          "mesuree": None},
            "autonomie": a.get("autonomie", ""), "gouvernance": {"deployable": bool(a.get("deployable")),
                                                                "raison": a.get("raison", "")},
            "apprentissage": {}, "mutualise": bool(a.get("mutualise")), "reutilise": a.get("reutilise"),
            "origine": "deduit", "justification": a.get("justification", "")}


def build(*, plan_id: str, discovery: dict, mesh: dict, eia: dict, objectives: Any = (), owner: str = "",
          previous: dict | None = None, workspace_id: str = "", org_ref: str = "", now: str = "") -> dict:
    """WorkforceSpec à partir de la conception EIA existante. Même empreinte que `previous` : `previous` inchangée."""
    if not (eia or {}).get("agents"):
        raise SpecError("Aucune conception EIA : lancez d'abord la conception (AG10).")
    fp = inputs_fingerprint(discovery, mesh, eia, objectives)
    if previous and previous.get("fingerprint") == fp:
        return {**previous, "reutilisee": True}
    employees: dict[str, dict] = {}
    teams = []
    for e in eia.get("equipes") or []:
        chef = e["chef"]
        mid = f"chef-{e['cle']}"
        employees[mid] = _employee(mid, {"categorie": chef["categorie"], "nom": chef["nom"], "handle": chef["handle"],
                                         "mission": e.get("mission", ""), "autonomie": chef.get("autonomie", ""),
                                         "domaines": [e["domaine"]], "equipes": [e["cle"]], "deployable": True})
        employees[mid]["role"] = "manager"
        teams.append({"id": e["cle"], "nom": e["nom"], "handle": e["handle"], "domaine": e["domaine"],
                      "manager": mid, "membres": list(e["membres"]), "mission": e.get("mission", ""), "origine": "deduit"})
    manager_of = {k: t["manager"] for t in teams for k in t["membres"]}
    for k, a in eia["agents"].items():
        employees[k] = _employee(k, a, manager_of.get(k, ""))
        employees[k]["role"] = "employe"
    missions, deliverables, links = [], [], []
    for v in eia.get("domaines") or []:
        for st in v.get("cycle") or []:
            emp = st.get("porteur")
            if not st.get("couvert") or emp not in employees:
                continue
            mtype, trig, auto, appr = STEP_RULES.get(st["etape"], ("ponctuelle", "demande", "N1", "validation humaine"))
            step = od._ascii(st["etape"]).lower()
            mid = f"m-{emp}-{v['domaine']}-{step}"[:100]
            if any(m["id"] == mid for m in missions):
                continue
            code = employees[emp]["template"]
            cap, title = MAIN_OUTPUT.get(code, ("reporting", "Livrable"))
            did = f"d-{emp}-{v['domaine']}-{step}"[:100]
            inputs = {"id": f"in-{mid}", "sources": employees[emp]["contexte"]["tables"],
                      "kpis": employees[emp]["contexte"]["kpis"], "documents": [], "connaissances": [],
                      "parametres": [], "hypotheses": [], "livrables_amont": [], "formats": ["tables Delta (source)"],
                      "qualite": [], "fraicheur": "", "permissions": "droits de l'utilisateur (lecture à la source)",
                      "dependances": [], "disponibilite": "", "origine": "deduit"}
            missions.append({"id": mid, "objectif": "", "type": mtype, "employe": emp, "declencheur": trig,
                             "etape": st["etape"], "domaine": v["domaine"], "entree": inputs, "skills": [],
                             "outils": employees[emp]["outils"], "sortie": did, "dependances": [], "priorite": "moyenne",
                             "echeance": "", "budget": None, "criteres_reussite": [], "autonomie": auto,
                             "approbation": appr, "erreurs": "échec tracé, jamais silencieux",
                             "escalade": "chef d'équipe puis HAKIM", "suivi": employees[emp]["kpi"],
                             "statut": "a_valider", "origine": "deduit"})
            c = capability(cap)
            deliverables.append({"id": did, "nom": f"{title} — {v['nom']}", "capacite": cap, "producteur": emp,
                                 "domaine": v["domaine"],
                                 "mission": mid, "entree": inputs["id"], "skills": [], "sources": inputs["sources"],
                                 "outils": list(c["producteurs"]), "format": c["livrables"][0], "schema": {},
                                 "qualite": [], "frequence": "selon le déclencheur", "declencheurs": [trig],
                                 "consommateurs": [], "reutilisation": "même périmètre, droits et validité",
                                 "validite": "", "confidentialite": "interne", "validation": "à valider",
                                 "tracabilite": {"mission": mid, "sources": inputs["sources"]},
                                 "hypotheses": [], "limites": [c["limite"]] if c.get("limite") else [],
                                 "preuve": "L0", "preuve_cible": c["preuve_max"], "statut": "a_produire",
                                 "origine": "deduit"})
            employees[emp]["missions"].append(mid)
            employees[emp]["entrees"].append(inputs["id"])
            employees[emp]["sorties"].append(did)
            employees[emp]["declencheurs"] = sorted(set(employees[emp]["declencheurs"]) | {trig})
        team = next((t for t in teams if t["domaine"] == v["domaine"]), None)
        if team:                                        # le manager (AG06) planifie et coordonne les missions de l'équipe
            mgr, cap = team["manager"], "planning"
            mid, did = f"m-{mgr}-plan"[:100], f"d-{mgr}-plan"[:100]
            c = capability(cap)
            missions.append({"id": mid, "objectif": "", "type": "ponctuelle", "employe": mgr, "declencheur": "demande",
                             "etape": "COORDONNER", "domaine": v["domaine"],
                             "entree": {"id": f"in-{mid}", "sources": [], "kpis": [], "documents": [],
                                        "connaissances": [], "parametres": ["demande ou objectif"], "hypotheses": [],
                                        "livrables_amont": [], "formats": ["WorkforceSpec"], "qualite": [],
                                        "fraicheur": "", "permissions": "droits de l'utilisateur",
                                        "dependances": [], "disponibilite": "", "origine": "deduit"},
                             "skills": [], "outils": [], "sortie": did, "dependances": [], "priorite": "haute",
                             "echeance": "", "budget": None, "criteres_reussite": [], "autonomie": "N1",
                             "approbation": "aucune décision métier (coordination)",
                             "erreurs": "échec tracé, jamais silencieux", "escalade": "HAKIM", "suivi": [],
                             "statut": "a_valider", "origine": "deduit"})
            deliverables.append({"id": did, "nom": f"{MAIN_OUTPUT['AG06'][1]} — {v['nom']}", "capacite": cap,
                                 "producteur": mgr, "domaine": v["domaine"], "mission": mid, "entree": f"in-{mid}",
                                 "skills": [], "sources": [], "outils": list(c["producteurs"]),
                                 "format": c["livrables"][0], "schema": {}, "qualite": [], "frequence": "à la demande",
                                 "declencheurs": ["demande"], "consommateurs": list(team["membres"]),
                                 "reutilisation": "même périmètre, droits et validité", "validite": "",
                                 "confidentialite": "interne", "validation": "à valider",
                                 "tracabilite": {"mission": mid, "sources": []}, "hypotheses": [],
                                 "limites": [c["limite"]] if c.get("limite") else [], "preuve": "L0",
                                 "preuve_cible": c["preuve_max"], "statut": "a_produire", "origine": "deduit"})
            employees[mgr]["missions"].append(mid)
            employees[mgr]["sorties"].append(did)
            employees[mgr]["declencheurs"] = ["demande"]
            employees[mgr]["collaboration"] = list(team["membres"])
        for f in v.get("flux") or []:                   # collaboration : livrables du producteur consommés en aval
            a, b = f.get("de"), f.get("vers")
            if a in employees and b in employees:
                links.append({"de": a, "vers": b, "objet": f.get("objet", ""), "domaine": v["domaine"]})
                employees[a]["collaboration"].append(b)
    step_of = {m["id"]: STEP_ORDER.get(m["etape"], 0) for m in missions}
    for l in links:                                    # livrables du producteur (même domaine) -> consommateur
        ups = [d for d in deliverables if d["producteur"] == l["de"] and d["domaine"] == l["domaine"]]
        for d in ups:
            if l["vers"] not in d["consommateurs"] and l["vers"] != d["producteur"]:
                d["consommateurs"].append(l["vers"])
        for m in missions:
            if m["employe"] == l["vers"] and m["domaine"] == l["domaine"] and l["vers"] != l["de"]:
                # dépendance seulement vers une étape antérieure du cycle : les retours d'apprentissage (APPRENDRE ->
                # CAPTER) restent des liens de collaboration, sans cycle de dépendances
                prior = [d for d in ups if step_of.get(d["mission"], 0) < step_of.get(m["id"], 0)]
                m["entree"]["livrables_amont"] = sorted(set(m["entree"]["livrables_amont"]) | {d["id"] for d in prior})
                m["dependances"] = sorted(set(m["dependances"]) | {d["mission"] for d in prior})
    sg_warnings = _strategy_growth(employees, missions, deliverables, teams)          # C05
    for e in employees.values():                       # MIG01 : fiche de poste ; profils remplis par MIG02 / MIG03
        e["fiche_poste"] = job_description(e)
        e["expertise"], e["autonomie_profil"] = {}, {}
    objs = _objectives(objectives, mesh, eia)
    for o in objs:
        o["employes"] = o["employes"] or [k for k, e in employees.items()
                                         if o["kpi_ref"] and o["kpi_ref"] in e["kpi"]]
        for k in o["employes"]:
            if k in employees and o["id"] not in employees[k]["objectifs"]:
                employees[k]["objectifs"].append(o["id"])
    for e in employees.values():
        for c in e["collaboration"][:]:
            if e["collaboration"].count(c) > 1:
                e["collaboration"].remove(c)
    opt = eia.get("optimisation") or {}
    caps_used = sorted({c for e in employees.values() for c in e["capacites"]})
    def _cov(p: str) -> dict:                          # couverture honnête : calcul/action, texte seul, à construire
        cs = [c for c in CAPABILITIES if p in c["piliers"] and c["id"] in caps_used]
        return {"verifiable": sorted(c["id"] for c in cs if c["statut"] != "a_construire" and c["preuve_max"] != "L0"),
                "texte_seulement": sorted(c["id"] for c in cs if c["statut"] != "a_construire" and c["preuve_max"] == "L0"),
                "a_construire": sorted(c["id"] for c in cs if c["statut"] == "a_construire"),
                "non_couvert": sorted(c["id"] for c in CAPABILITIES if p in c["piliers"] and c["id"] not in caps_used)}
    coverage = {p: _cov(p) for p in PILLARS}
    version = 1 if not previous else int(previous.get("version") or 0) + 1
    return {"spec_version": SPEC_VERSION, "version": version, "parent_version": previous.get("version") if previous else None,
            "plan_id": plan_id, "fingerprint": fp, "statut": "brouillon", "owner": owner, "cree_le": now,
            "workspace_id": workspace_id, "org_ref": org_ref, "reutilisee": False,
            "domaine": {"entreprise": eia.get("entreprise"), "tables": list(eia.get("objets") or []),
                        "domaines": [{"cle": d.get("cle"), "nom": d.get("nom"), "tables": d.get("tables")}
                                     for d in (mesh or {}).get("domaines") or []], "origine": "decouvert"},
            "objectifs": objs, "employes": list(employees.values()), "equipes": teams, "missions": missions,
            "livrables": deliverables, "liens": links, "workflows": [],
            "couverture": coverage,
            "capacites_manquantes": [c["id"] for c in CAPABILITIES if c["statut"] == "a_construire"],
            "couts": {"agents_sans_optimisation": opt.get("agents_sans_optimisation"),
                      "agents_optimises": opt.get("agents_optimises"), "managers": len(teams),
                      "estimation": "à calculer (L03, metering)"},
            "risques": list(eia.get("avertissements") or []) + sg_warnings, "evaluation": {}, "valeur": {}, "preuves": [],
            "evolution": {"parent_version": previous.get("version") if previous else None, "changements": []},
            "validations_humaines": list(eia.get("validations_humaines") or [])}


def validate(spec: dict, known_tools: Iterable[str] | None = None) -> list[str]:
    """Cohérence du contrat : références, origines, autonomie, aucune cible inventée. Liste vide = conforme."""
    errs = []
    for k in ("spec_version", "version", "fingerprint", "employes", "equipes", "missions", "livrables", "objectifs"):
        if k not in spec:
            errs.append(f"Champ obligatoire absent : {k}")
    if errs:
        return errs
    emp = {e["id"] for e in spec["employes"]}
    mis = {m["id"] for m in spec["missions"]}
    dels = {d["id"] for d in spec["livrables"]}
    objs = {o["id"] for o in spec["objectifs"]}
    for coll, name in ((spec["employes"], "employé"), (spec["missions"], "mission"), (spec["livrables"], "livrable"),
                       (spec["objectifs"], "objectif")):
        ids = [x["id"] for x in coll]
        if len(ids) != len(set(ids)):
            errs.append(f"Identifiants de {name} en double")
        errs += [f"{name} {x['id']} : origine {x.get('origine')}" for x in coll if x.get("origine") not in ORIGINS]
    for e in spec["employes"]:
        if e["template"] not in am.CATEGORIES:
            errs.append(f"{e['id']} : template inconnu {e['template']}")
        if e.get("manager") and e["manager"] not in emp:
            errs.append(f"{e['id']} : manager inconnu {e['manager']}")
        if known_tools is not None:
            errs += [f"{e['id']} : outil inconnu {t}" for t in e["outils"] if t not in set(known_tools)]
    for t in spec["equipes"]:
        errs += [f"{t['id']} : membre inconnu {m}" for m in t["membres"] + [t["manager"]] if m not in emp]
    for m in spec["missions"]:
        if m["employe"] not in emp:
            errs.append(f"{m['id']} : employé inconnu")
        if m["sortie"] not in dels:
            errs.append(f"{m['id']} : livrable inconnu")
        if m["type"] not in MISSION_TYPES or m["declencheur"] not in TRIGGERS or m["autonomie"] not in AUTONOMY:
            errs.append(f"{m['id']} : type, déclencheur ou autonomie hors contrat")
        if m["autonomie"] == "N3" and "validation humaine" not in m["approbation"]:
            errs.append(f"{m['id']} : exécution N3 sans validation humaine")
        if m["autonomie"] == "N4" and "préautorisé" not in m["approbation"]:
            errs.append(f"{m['id']} : N4 sans périmètre préautorisé")
        errs += [f"{m['id']} : dépendance inconnue {d}" for d in m["dependances"] if d not in mis]
    for d in spec["livrables"]:
        if d["producteur"] not in emp or d["mission"] not in mis:
            errs.append(f"{d['id']} : producteur ou mission inconnu")
        if d["preuve"] not in PROOFS:
            errs.append(f"{d['id']} : niveau de preuve {d['preuve']}")
        if d["statut"] == "produit" and d["preuve"] == "L0":
            errs.append(f"{d['id']} : un texte seul (L0) ne vaut pas livrable produit")
        errs += [f"{d['id']} : consommateur inconnu {c}" for c in d["consommateurs"] if c not in emp]
    for o in spec["objectifs"]:
        if o.get("parent_id") and o["parent_id"] not in objs:
            errs.append(f"{o['id']} : objectif parent inconnu")
        if o.get("valeur_cible") is not None and o.get("origine") != "saisi":
            errs.append(f"{o['id']} : valeur cible non fournie par l'utilisateur")
    if str(spec.get("spec_version")) == SPEC_VERSION:
        errs += [f"{e['id']} : fiche de poste absente" for e in spec["employes"] if not e.get("fiche_poste")]
    return errs


def job_description(e: dict) -> dict:
    """Fiche de poste déduite de la conception (aucun métier codé) : identité, rôle, responsabilités, périmètre."""
    ctx = e.get("contexte") or {}
    return {"intitule": e.get("role_metier") or (e.get("identite") or {}).get("nom") or e["id"],
            "role": "AI Manager" if e.get("role") == "manager" else "AI Employee",
            "responsabilites": list(e.get("responsabilites") or []), "perimetre": list(ctx.get("domaines") or []),
            "donnees": list(ctx.get("tables") or []), "kpi": list(e.get("kpi") or []),
            "capacites": list(e.get("capacites") or []), "manager": e.get("manager", ""),
            "template": e.get("template"), "template_nom": e.get("template_nom"), "origine": "deduit",
            **({"fonction": e["fonction"]} if e.get("fonction") else {})}


def upgrade(spec: dict) -> dict:
    """Migration 1.x -> 2.0 sans perte (identifiants, missions, livrables conservés) ; idempotente."""
    if str(spec.get("spec_version")) == SPEC_VERSION:
        return spec
    s = copy.deepcopy(spec)
    for e in s.get("employes") or []:
        e.setdefault("fiche_poste", job_description(e))
        e.setdefault("expertise", {})
        e.setdefault("autonomie_profil", {})
    s["migration"] = {"de": spec.get("spec_version"), "vers": SPEC_VERSION}
    s["spec_version"] = SPEC_VERSION
    return s
