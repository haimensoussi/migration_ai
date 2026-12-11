"""MIG04 — Business Objectives mesurables et décomposition en missions (aucune cible ni seuil inventés).

Un objectif est SAISI par un humain : KPI, cible (valeur ou variation en % par rapport à une période de référence),
période cible, échéance, budget, contraintes, responsable, critères de réussite. La mesure sépare toujours :
* reel : valeurs lues dans les données (périodes achevées) ;
* projection : réel + prévision des mois restants (forecast.forecast, fiabilité mesurée) ;
* cible : calculée à partir de la saisie, jamais déduite.
La décomposition choisit, dans la WorkforceSpec, l'employé qui porte chaque capacité nécessaire : aucun employé,
aucune mission ni aucun résultat n'est codé en dur ; une capacité sans porteur est signalée non couverte.
"""
from __future__ import annotations

import copy
from typing import Any

from backend.eia import workforce_spec as ws
from backend.eia.kpi import month_add

# Cycle permanent CAPTER -> APPRENDRE : (étape, capacité, livrable, type de mission, autonomie, approbation)
CHAIN = (
    ("CAPTER", "monitoring", "Suivi de l'objectif (réel / cible)", "recurrente", "N0", "aucune (lecture)"),
    ("COMPRENDRE", "analytics", "Diagnostic des causes de l'écart", "evenementielle", "N0", "aucune (lecture)"),
    ("PRÉDIRE", "prediction", "Projection à échéance", "evenementielle", "N1", "aucune (calcul publié avec sa fiabilité)"),
    ("ARBITRER", "simulation", "Scénarios pour atteindre la cible", "evenementielle", "N1",
     "décision humaine (Decision Center)"),
    ("ARBITRER", "growth", "Leviers de croissance identifiés", "evenementielle", "N1", "décision humaine (Decision Center)"),
    ("DÉCIDER", "action", "Plan d'action", "evenementielle", "N2", "décision humaine (Decision Center)"),
    ("EXÉCUTER", "automation", "Action exécutée et vérifiée", "ponctuelle", "N3", "validation humaine avant exécution"),
    ("APPRENDRE", "evaluation", "Bilan prévu / réalisé", "evenementielle", "N1", "enseignement validé par un humain"),
)


class ObjectiveError(ValueError):
    pass


def _months(a: str, b: str) -> list[str]:
    if not a or not b or a > b:
        raise ObjectiveError(f"Période invalide : {a} -> {b}")
    out, p = [], a
    while p <= b:
        out.append(p)
        p = month_add(p, 1)
    return out


def normalize(o: dict) -> dict:
    """Objectif saisi : KPI, cible (valeur_cible OU variation_cible_pct + période de référence), période cible."""
    o = dict(o or {})
    if not o.get("kpi_ref"):
        raise ObjectiveError("Objectif sans KPI de référence.")
    if o.get("valeur_cible") is None and o.get("variation_cible_pct") is None:
        raise ObjectiveError("Cible absente : saisir valeur_cible ou variation_cible_pct (jamais déduite).")
    if o.get("variation_cible_pct") is not None and not (o.get("reference_debut") and o.get("reference_fin")):
        raise ObjectiveError("Une variation cible exige une période de référence (reference_debut, reference_fin).")
    if not (o.get("cible_debut") and o.get("cible_fin")):
        raise ObjectiveError("Période cible obligatoire (cible_debut, cible_fin).")
    _months(o["cible_debut"], o["cible_fin"])
    oid = o.get("id") or f"obj-{o['kpi_ref']}-{o['cible_fin']}"
    return {"id": oid, "description": str(o.get("description") or "")[:300], "domaine": o.get("domaine") or "",
            "responsable": o.get("responsable") or "", "kpi_ref": o["kpi_ref"], "agregation": o.get("agregation") or "somme",
            "valeur_initiale": o.get("valeur_initiale"), "valeur_cible": o.get("valeur_cible"),
            "variation_cible_pct": o.get("variation_cible_pct"), "reference_debut": o.get("reference_debut") or "",
            "reference_fin": o.get("reference_fin") or "", "cible_debut": o["cible_debut"], "cible_fin": o["cible_fin"],
            "echeance": o.get("echeance") or o["cible_fin"], "budget": o.get("budget"),
            "contraintes": list(o.get("contraintes") or []), "tolerance_pct": o.get("tolerance_pct"),
            "priorite": o.get("priorite") or "moyenne", "parent_id": o.get("parent_id") or "",
            "contribution_cible": o.get("contribution_cible"), "employes": list(o.get("employes") or []),
            "missions": [], "kpi_suivi": [o["kpi_ref"]], "criteres_reussite": list(o.get("criteres_reussite") or []),
            "kpi_dimensions": list(o.get("kpi_dimensions") or []),      # KPI déclinés (diagnostic, leviers)
            "valide_par": o.get("valide_par") or "", "valide_le": o.get("valide_le") or "",
            "statut": o.get("statut") or "a_valider", "origine": "saisi"}


def _agg(vals: list[float], how: str) -> float:
    return round(sum(vals) / len(vals), 2) if how == "moyenne" else round(sum(vals), 2)


def measure(o: dict, series: dict[str, float], forecast_points: list[dict] | None = None,
            last_complete: str = "") -> dict:
    """Situation de l'objectif. series : {AAAA-MM: valeur réelle} ; forecast_points : [{periode, valeur}]."""
    o = normalize(o)
    how = o["agregation"]
    last = last_complete or (max(series) if series else "")
    base = None
    if o["variation_cible_pct"] is not None:
        ref = _months(o["reference_debut"], o["reference_fin"])
        missing = [p for p in ref if p not in series]
        if missing:
            raise ObjectiveError(f"Référence incomplète : {len(missing)} mois sans donnée ({missing[0]}...)")
        base = _agg([series[p] for p in ref], how)
        target = round(base * (1 + o["variation_cible_pct"] / 100), 2)
    else:
        target = float(o["valeur_cible"])
    window = _months(o["cible_debut"], o["cible_fin"])
    done = [p for p in window if p in series and p <= last]
    rest = [p for p in window if p not in done]
    fc = {p["periode"]: p["valeur"] for p in forecast_points or []}
    no_fc = [p for p in rest if p not in fc]
    real = _agg([series[p] for p in done], how) if done else 0.0
    proj = _agg([series[p] for p in done] + [fc[p] for p in rest if p in fc], how) if (done or fc) else None
    gap = round(proj - target, 2) if proj is not None and not no_fc else None
    tol = o["tolerance_pct"]
    if gap is None:
        status = "projection_incomplete"
    elif gap >= 0:
        status = "en_ligne"
    elif tol is not None and abs(gap) <= abs(target) * tol / 100:
        status = "dans_la_tolerance"
    else:
        status = "en_retard"
    return {"objectif": o["id"], "kpi": o["kpi_ref"], "reference": base, "cible": target,
            "reel": {"valeur": real, "periodes": done, "nature": "données réelles"},
            "projection": {"valeur": proj, "periodes_prevues": [p for p in rest if p in fc],
                           "nature": "réel + prévision (hypothèse de méthode, fiabilité mesurée à part)"},
            "periodes_sans_prevision": no_fc, "ecart": gap,
            "ecart_pct": round(gap / abs(target) * 100, 2) if gap is not None and target else None,
            "progression_pct": round(real / target * 100, 2) if target and how == "somme" else None,
            "statut": status, "ecart_detecte": status == "en_retard",
            "rappel": "La cible est un objectif métier saisi, pas un résultat acquis."}


def _pick(spec: dict, cap: str, o: dict) -> str | None:
    cands = [e for e in spec["employes"] if cap in (e.get("capacites") or [])]
    if not cands:
        return None
    def score(e: dict) -> tuple:
        doms = (e.get("contexte") or {}).get("domaines") or []
        return (o["id"] in (e.get("objectifs") or []), o["kpi_ref"] in (e.get("kpi") or []),
                not o["domaine"] or o["domaine"] in doms, e.get("role") != "manager", -len(e.get("capacites") or []))
    return max(cands, key=score)["id"]


def decompose(o: dict, spec: dict) -> dict:
    """Missions de l'objectif (une par étape couverte), chaînées ; coordination par l'AI Manager de l'équipe."""
    o = normalize(o)
    missions, deliverables, uncovered, prev = [], [], [], None
    for n, (step, cap, title, mtype, auto, appr) in enumerate(CHAIN, 1):
        emp = _pick(spec, cap, o)
        if emp is None:
            uncovered.append({"etape": step, "capacite": cap, "raison": "aucun AI Employee ne porte cette capacité"})
            continue
        c = ws.capability(cap)
        mid, did = f"om-{o['id']}-{n}-{cap}"[:100], f"od-{o['id']}-{n}-{cap}"[:100]
        missions.append({"id": mid, "objectif": o["id"], "type": mtype, "employe": emp,
                         "declencheur": "objectif" if prev is None else "workflow", "etape": step,
                         "domaine": o["domaine"], "capacite": cap,
                         "entree": {"id": f"in-{mid}", "sources": [], "kpis": [o["kpi_ref"]], "documents": [],
                                    "connaissances": [], "parametres": ["objectif saisi"], "hypotheses": [],
                                    "livrables_amont": [prev[1]] if prev else [], "formats": [], "qualite": [],
                                    "fraicheur": "", "permissions": "droits de l'utilisateur mandant",
                                    "dependances": [prev[0]] if prev else [], "disponibilite": "", "origine": "deduit"},
                         "skills": [], "outils": list(c["producteurs"]), "sortie": did,
                         "dependances": [prev[0]] if prev else [], "priorite": o["priorite"], "echeance": o["echeance"],
                         "budget": o["budget"], "criteres_reussite": list(o["criteres_reussite"]), "autonomie": auto,
                         "approbation": appr, "erreurs": "échec tracé, jamais silencieux",
                         "escalade": "AI Manager puis HAKIM", "suivi": [o["kpi_ref"]], "statut": "a_valider",
                         "origine": "deduit"})
        deliverables.append({"id": did, "nom": f"{title} — {o['description'] or o['kpi_ref']}"[:200], "capacite": cap,
                             "producteur": emp, "domaine": o["domaine"], "mission": mid, "objectif": o["id"],
                             "entree": f"in-{mid}", "skills": [], "sources": [], "outils": list(c["producteurs"]),
                             "format": c["livrables"][0], "schema": {}, "qualite": [], "frequence": "selon l'objectif",
                             "declencheurs": ["objectif"], "consommateurs": [], "reutilisation": "même objectif et périmètre",
                             "validite": "", "confidentialite": "interne", "validation": "à valider",
                             "tracabilite": {"mission": mid, "objectif": o["id"]}, "hypotheses": [],
                             "limites": [c["limite"]] if c.get("limite") else [], "preuve": "L0",
                             "preuve_cible": c["preuve_max"], "statut": "a_produire", "origine": "deduit"})
        if prev and deliverables[-2]["producteur"] != emp:
            deliverables[-2]["consommateurs"].append(emp)
        prev = (mid, did)
    team = next((t for t in spec.get("equipes") or [] if not o["domaine"] or t.get("domaine") == o["domaine"]), None)
    emps = sorted({m["employe"] for m in missions})
    return {"objectif": {**o, "missions": [m["id"] for m in missions], "employes": emps},
            "missions": missions, "livrables": deliverables, "non_couvert": uncovered,
            "manager": team["manager"] if team else "", "collaborateurs": emps}


def apply(spec: dict, plan: dict) -> dict:
    """Nouvelle spec (copie) avec l'objectif, ses missions et ses livrables ; à activer via workforce_versions."""
    s = copy.deepcopy(spec)
    o = plan["objectif"]
    s["objectifs"] = [x for x in s["objectifs"] if x["id"] != o["id"]] + [o]
    old = {m["id"] for m in s["missions"] if m.get("objectif") == o["id"] and m["id"].startswith("om-")}
    old_out = {m["sortie"] for m in s["missions"] if m["id"] in old}
    s["missions"] = [m for m in s["missions"] if m["id"] not in old] + copy.deepcopy(plan["missions"])
    s["livrables"] = [d for d in s["livrables"] if d.get("mission") not in old] + copy.deepcopy(plan["livrables"])
    for e in s["employes"]:
        e["missions"] = [m for m in e.get("missions") or [] if m not in old]
        e["sorties"] = [d for d in e.get("sorties") or [] if d not in old_out]
        mine = [m["id"] for m in plan["missions"] if m["employe"] == e["id"]]
        if mine:
            e["missions"] += mine
            e["sorties"] = list(e.get("sorties") or []) + [m["sortie"] for m in plan["missions"] if m["employe"] == e["id"]]
            if o["id"] not in e.get("objectifs", []):
                e.setdefault("objectifs", []).append(o["id"])
            e["declencheurs"] = sorted(set(e.get("declencheurs") or []) | {"objectif", "workflow"})
    s["version"] = int(s.get("version") or 0) + 1
    s["parent_version"] = spec.get("version")
    return s
