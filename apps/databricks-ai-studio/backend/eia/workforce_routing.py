"""EIA Factory L02 — Dynamic Workforce Routing : nombre minimal d'employés pour une demande (déterministe, 0 LLM).

1. Capacités demandées : mots de la demande rapprochés du vocabulaire générique des capacités (aucun métier).
2. Un porteur par capacité dans le domaine visé (employé qui possède la capacité ; manager exclu sauf planification).
3. Fermeture par les dépendances des contrats (livrables amont des missions retenues) : seuls les producteurs nécessaires.
4. Manager ajouté seulement pour une demande transverse (stratégie, croissance, planification ou au moins 4 employés).
5. Vagues d'exécution : les employés sans dépendance entre eux peuvent travailler en parallèle.
Une demande simple mobilise un seul employé, sans orchestration.
"""
from __future__ import annotations

from backend import business_skills as BS
from backend.eia import workforce_spec as ws

KEYWORDS = {
    "analytics": "analyse analyser pourquoi baisse hausse evolution chiffre combien quel quelle quels montant total "
                 "repartition diagnostic cause causes",
    "reporting": "rapport reporting excel synthese tableau export",
    "visualization": "graphique carte courbe visualiser",
    "monitoring": "surveiller alerte alertes anomalie anomalies suivi kpi",
    "prediction": "prevoir prevois prevision previsions prochains prochain futur tendance anticiper",
    "simulation": "simuler simulation scenario scenarios what",
    "optimization": "optimiser optimisation ameliorer marge marges allocation budget rentabilite",
    "strategy": "strategie strategique swot positionnement",
    "growth": "croissance developper developpement conquete opportunites marche marches acquisition",
    "innovation": "innovation innover nouveau nouveaux",
    "planning": "planifier planning calendrier jalons gantt",
    "project_management": "projet projets taches dependances",
    "action": "plan actions action responsabilites mettre oeuvre",
    "automation": "automatiser automatisation workflow workflows campagne campagnes declencher",
    "communication": "envoyer email mail message notifier informer",
    "evaluation": "bilan evaluer evaluation roi mesurer realise",
    "learning": "apprendre enseignement ameliorations",
    "governance": "conformite audit gouvernance lineage tracabilite",
}
TRANSVERSE = {"strategy", "growth", "planning"}


def capabilities_in(request: str) -> list[str]:
    words = BS._tok(request)
    return [c for c, kw in KEYWORDS.items() if words & BS._tok(kw)]


def _domain(request: str, spec: dict, domain: str | None) -> str:
    doms = (spec.get("domaine") or {}).get("domaines") or []
    if domain:
        return domain
    words = BS._tok(request)
    for d in doms:
        if words & BS._tok(" ".join([d.get("nom") or "", d.get("cle") or "",
                                     *[str(t).rsplit(".", 1)[-1].replace("_", " ") for t in d.get("tables") or []]])):
            return d["cle"]
    return doms[0]["cle"] if doms else ""


def route(request: str, spec: dict, domain: str | None = None) -> dict:
    caps = capabilities_in(request) or ["analytics"]
    dk = _domain(request, spec, domain)
    emps = {e["id"]: e for e in spec["employes"] if not dk or dk in (e["contexte"].get("domaines") or [])}
    missions = [m for m in spec["missions"] if not dk or m.get("domaine") == dk]
    producer = {d["id"]: d["producteur"] for d in spec["livrables"]}
    chosen, carriers, missing = [], {}, []
    for c in caps:
        cands = [e for e in emps.values() if c in e["capacites"] and (e.get("role") != "manager" or c == "planning")]
        if not cands:
            missing.append(c)
            continue
        best = sorted(cands, key=lambda e: (ws.MAIN_OUTPUT.get(e["template"], ("",))[0] != c, e.get("mutualise", False)))[0]
        carriers[c] = best["id"]
        if best["id"] not in chosen:
            chosen.append(best["id"])
    deps: dict[str, set[str]] = {k: set() for k in emps}
    for m in missions:                               # dépendances entre employés via les livrables amont
        for up in m["entree"].get("livrables_amont") or []:
            p = producer.get(up)
            if p and p != m["employe"] and m["employe"] in deps:
                deps[m["employe"]].add(p)
    todo = list(chosen)
    while todo:
        k = todo.pop()
        for p in sorted(deps.get(k, ())):
            if p in emps and p not in chosen and emps[p].get("role") != "manager":
                chosen.append(p)
                todo.append(p)
    if TRANSVERSE & set(caps) or len(chosen) >= 4:
        mgr = next((t["manager"] for t in spec.get("equipes") or [] if t.get("domaine") == dk), None)
        if mgr and mgr not in chosen:
            chosen.insert(0, mgr)
    waves, placed = [], set()
    rest = [k for k in chosen if emps.get(k, {}).get("role") != "manager"]
    while rest:
        wave = [k for k in rest if not (deps.get(k, set()) & set(rest)) or deps.get(k, set()) <= placed]
        wave = wave or rest[:1]
        waves.append(wave)
        placed |= set(wave)
        rest = [k for k in rest if k not in placed]
    expected = [d["id"] for d in spec["livrables"] if d["producteur"] in chosen and (not dk or d.get("domaine") == dk)
                and d["capacite"] in set(caps) | {ws.MAIN_OUTPUT.get(emps.get(d["producteur"], {}).get("template"), ("",))[0]}]
    limits = [f"{c} : {ws.capability(c).get('limite') or 'capacité ' + ws.capability(c)['statut']}"
              for c in caps if ws.capability(c)["statut"] != "disponible"]
    return {"demande": request, "domaine": dk, "capacites": caps, "porteurs": carriers, "employes": chosen,
            "mode": "aucun" if not chosen else "direct" if len(chosen) == 1 else "collaboratif", "vagues": waves,
            "livrables_attendus": expected, "capacites_sans_porteur": missing, "limites": limits,
            "appels_modele_routage": 0}
