"""C06 — AI Strategy & Growth Manager (AG03 spécialisé) : les 7 livrables stratégiques, CALCULÉS.

Aucun nouveau moteur : kpi (comparaisons, mois manquants), forecast (prévision + backtest), simulation (scénarios sur
la prévision de référence), KPI candidats de la découverte (team_builder) lus avec les droits de l'utilisateur.
Aucun appel au modèle, aucun chiffre inventé, aucun lien causal affirmé. Chaque livrable porte sa NATURE :
- observe : valeur réellement lue dans les données ;
- calcule : calcul déterministe sur ces valeurs (preuve L1) ;
- simulation : application d'hypothèses (déduites des données, à valider) à la prévision de référence ;
- recommandation : proposition construite à partir des calculs, soumise à décision humaine (Decision Center).
Un impact n'est « observé » qu'après une action réellement exécutée et vérifiée (L3) : sinon il est simulé.
"""
from __future__ import annotations

import datetime as dt
import re
from typing import Any

from backend.eia import forecast as F
from backend.eia import kpi as K
from backend.eia import simulation as sim
from backend.eia.workforce_spec import STRATEGY_DELIVERABLES, STRATEGY_FUNCTION, STRATEGY_TITLE

NATURES = {"observe": "Valeur réellement observée dans les données",
           "calcule": "Calcul déterministe sur les valeurs observées (L1)",
           "simulation": "Hypothèses déduites des données appliquées à la prévision de référence (à valider)",
           "recommandation": "Proposition construite à partir des calculs, soumise à décision humaine"}
NATURE_OF = {"business_assessment": "calcule", "growth_opportunities": "calcule", "business_forecast": "calcule",
             "strategic_scenarios": "simulation", "growth_strategy": "recommandation",
             "business_development_plan": "recommandation", "business_impact_assessment": "calcule"}
TEXT_TYPES = ("string", "varchar", "char")
MAX_SEGMENT_VALUES = 50
MAX_SEGMENT_COLUMNS = 2
CAP_OF = {k: cap for k, _n, cap, *_ in STRATEGY_DELIVERABLES}


class StrategyError(ValueError):
    pass


def _q(name: str) -> str:
    return "`" + str(name).replace("`", "") + "`"


# --- Données : KPI candidats et segments ------------------------------------------------------------------------
def pick_kpi(candidates: list[dict], preferred: str = "") -> dict:
    """KPI analysé : celui demandé, sinon le total prévisible le plus long, sinon le plus long (aucun métier codé)."""
    if not candidates:
        raise StrategyError("Aucun KPI candidat : lancez la Discovery du Workspace.")
    if preferred:
        k = next((c for c in candidates if c["id"] == preferred), None)
        if k is None:
            raise StrategyError(f"KPI inconnu : {preferred}")
        return k
    return sorted(candidates, key=lambda c: (not c.get("previsible"), not c["id"].startswith("total_"),
                                             -(c.get("historique_mois") or 0), c["id"]))[0]


def segment_columns(discovery: dict, table: str) -> list[str]:
    """Colonnes texte à faible cardinalité (2 à 50 valeurs), bien remplies, non clés et non sensibles."""
    sensitive = {(s["table"], s["colonne"]) for s in discovery.get("donnees_sensibles") or []}
    t = next((x for x in discovery.get("tables") or [] if x.get("table") == table), None)
    out = []
    for c in (t or {}).get("colonnes") or []:
        typ = str(c.get("type") or "").lower()
        if (typ.startswith(TEXT_TYPES) and 2 <= (c.get("valeurs_distinctes") or 0) <= MAX_SEGMENT_VALUES
                and (c.get("remplissage_pct") or 0) >= 50 and not c.get("cle_candidate")
                and (table, c["nom"]) not in sensitive and not re.search(r"(^id_|_id$|^id$|_key$)", c["nom"].lower())):
            out.append(c["nom"])
    return out[:MAX_SEGMENT_COLUMNS]


def segment_kpi(kdef: dict, column: str) -> dict | None:
    """Même KPI ventilé par `column` (requête du candidat + dimension) ; None si la requête n'a pas la forme attendue."""
    sql = kdef["sql"]
    if sql.count("AS value FROM") != 1 or not sql.endswith(" ORDER BY period"):
        return None
    qd = _q(column)
    sql = sql.replace("AS value FROM", f"AS value, CAST({qd} AS STRING) AS dimension FROM")
    sql = sql[: -len(" ORDER BY period")] + f", {qd} ORDER BY period"
    sid = re.sub(r"[^a-z0-9_]+", "_", f"{kdef['id'][:26]}__{column.lower()[:10]}")
    return {**kdef, "id": sid, "label": f"{kdef.get('label', kdef['id'])} par {column}", "sql": sql,
            "formula": f"{kdef.get('formula', '')} ventilé par {column}"}


# --- Calculs ------------------------------------------------------------------------------------------------------
def _window(series: dict[str, float]) -> tuple[list[str], list[str]]:
    """Derniers w mois et w mois précédents (w = 12 si 24 mois d'historique, sinon la moitié de l'historique)."""
    ps = sorted(series)
    w = 12 if len(ps) >= 24 else max(1, len(ps) // 2)
    cur = ps[-w:]
    prev = [K.month_add(p, -w) for p in cur]
    return cur, prev


def _segments(series: dict[str, float], segments: dict[str, dict[str, dict[str, float]]]) -> list[dict]:
    cur, prev = _window(series)
    out = []
    for col, dims in segments.items():
        for d, s in dims.items():
            if not d:
                continue
            a, b = sum(s.get(m, 0.0) for m in cur), sum(s.get(m, 0.0) for m in prev)
            out.append({"dimension": col, "segment": d, "actuel": round(a, 2), "precedent": round(b, 2),
                        "variation": round(a - b, 2), "variation_pct": K.pct(a, b)})
    return sorted(out, key=lambda x: x["variation"])


def _producers(spec: dict | None) -> tuple[str, dict[str, str]]:
    emps = (spec or {}).get("employes") or []
    lead = next((e["id"] for e in emps if e.get("fonction") == STRATEGY_FUNCTION), "")
    lead = lead or next((e["id"] for e in emps if e.get("template") == "AG03"), "")
    caps: dict[str, str] = {}
    for e in emps:
        if e["id"] == lead:
            continue
        for c in e.get("capacites") or []:
            caps.setdefault(c, e["id"])
    return lead, caps


def compose(spec: dict | None, kdef: dict, series: dict[str, float],
            segments: dict[str, dict[str, dict[str, float]]] | None = None, *, horizon: int = 6,
            notes: dict | None = None, today: dt.date | None = None) -> dict:
    """Les 7 livrables stratégiques d'un KPI réel (série mensuelle globale) et de ses ventilations."""
    if len(series) < 2:
        raise StrategyError(f"Historique insuffisant pour {kdef['id']} : {len(series)} mois.")
    horizon = max(1, min(int(horizon), 12))
    ps = sorted(series)
    vals = [series[p] for p in ps]
    last = ps[-1]
    lead, caps = _producers(spec)
    unit = kdef.get("unit", "")
    cur, prev = _window(series)
    cur_tot, prev_tot = sum(series.get(m, 0.0) for m in cur), sum(series.get(m, 0.0) for m in prev)
    has_prev = all(m in series for m in prev)
    seg = _segments(series, segments or {})
    up, down = [s for s in seg if s["variation"] > 0][::-1][:3], [s for s in seg if s["variation"] < 0][:3]
    hyps, limits = [], ["Aucun lien causal démontré : variations observées, à interpréter par le métier."]

    assessment = {"kpi": kdef["id"], "libelle": kdef.get("label"), "formule": kdef.get("formula"),
                  "historique": {"debut": ps[0], "fin": last, "mois": len(ps)},
                  "derniere_valeur": {"periode": last, "valeur": series[last], "nature": "observe"},
                  "comparaison": K.compare(series, window=len(cur) if len(cur) in (1, 12) else 1, unit=unit),
                  "fenetre": {"mois": len(cur), "actuel": round(cur_tot, 2), "debut": cur[0], "fin": cur[-1],
                              "precedent": round(prev_tot, 2) if has_prev else None,
                              "variation_pct": K.pct(cur_tot, prev_tot) if has_prev else None, "nature": "calcule"},
                  "qualite": {"mois_manquants": K.missing_months(ps), **(notes or {})},
                  "limites": [kdef.get("limits", "")]}
    opportunities = {"methode": f"{len(cur)} derniers mois vs {len(cur)} mois précédents, par segment (données réelles)",
                     "segments_en_progression": up, "segments_en_recul": down,
                     "segments_analyses": len(seg), "dimensions": sorted((segments or {}).keys()),
                     "raison": "" if seg else "Aucune colonne de segmentation exploitable dans la table du KPI."}
    try:
        fr = F.forecast(ps, vals, horizon, metric=kdef["id"])
        f = fr.forecast
        forecast = {"methode": f.method, "fiable": f.reliable, "erreur_test_pct": f.backtest_error_pct,
                    "note": f.reliability_note, "hypotheses": list(f.assumptions),
                    "points": [{"periode": p.period, "valeur": p.value, "bas": p.lower, "haut": p.upper} for p in f.points],
                    "total": round(sum(p.value for p in f.points), 2)}
    except Exception as e:  # noqa: BLE001 - historique trop court ou irrégulier : livrable non calculable, tracé
        forecast = {"erreur": str(e)}
    start = K.month_add(last, 1)
    yoy = K.pct(cur_tot, prev_tot) if has_prev else None
    # reconquête : par dimension (une ventilation compte une seule fois le total), dimension au plus fort recul
    losses = {}
    for x in seg:
        if x["variation"] < 0:
            losses[x["dimension"]] = losses.get(x["dimension"], 0.0) - x["variation"]
    recover = round(max(losses.values()) / cur_tot * 100, 2) if losses and cur_tot > 0 else None
    scen_in = [{"nom": "Tendance actuelle", "hypotheses": [{"libelle": "Aucun changement", "variation_pct": 0,
                                                             "a_partir_de": start}]}]
    if yoy is not None and yoy != 0:
        scen_in.append({"nom": "Prolonger la dynamique observée", "hypotheses": [{
            "libelle": f"Variation observée sur {len(cur)} mois, appliquée à la prévision (déduite, à valider)",
            "variation_pct": max(-90.0, min(yoy, 1000.0)), "a_partir_de": start}]})
    if recover:
        scen_in.append({"nom": "Reconquête des segments en recul", "hypotheses": [{
            "libelle": "Retour des segments en recul à leur niveau précédent (déduit, à valider)",
            "variation_pct": min(recover, 1000.0), "a_partir_de": start}]})
    try:
        s = sim.simulate(ps, vals, horizon, scen_in, metric=kdef["id"])
        for x in s["scenarios"]:
            for h in x["hypotheses"]:
                h["origine"] = "deduit" if h["variation_pct"] else "saisi"
        choice = sim.choose(s, "max")
        scenarios = {"reference": {k: s["reference"][k] for k in ("methode", "fiable", "erreur_test_pct", "total")},
                     "scenarios": [{k: x[k] for k in ("nom", "hypotheses", "total", "ecart", "ecart_pct")}
                                   for x in s["scenarios"]], "comparaison": choice, "limites": s["limites"]}
        best = next((x for x in s["scenarios"] if x["nom"] == choice.get("retenu")), None)
        base_total = s["reference"]["total"]
    except Exception as e:  # noqa: BLE001
        scenarios, best, base_total = {"erreur": str(e)}, None, None

    axes = []
    if up:
        axes.append({"axe": "Amplifier les segments en progression", "segments": up, "priorite": 1 if not down else 2})
    if down:
        axes.append({"axe": "Reconquérir les segments en recul", "segments": down, "priorite": 1})
    if not axes:
        axes.append({"axe": "Consolider le niveau actuel", "segments": [], "priorite": 1,
                     "raison": opportunities["raison"] or "Aucun segment en variation sur la fenêtre."})
    axes.sort(key=lambda a: a["priorite"])
    gain = round(best["total"] - base_total, 2) if best and base_total is not None else None
    strategy = {"axes": axes, "scenario_propose": best["nom"] if best else None,
                "trajectoire": {"horizon_mois": horizon, "tendance": base_total, "proposee": best["total"] if best else None,
                                "gain_simule": gain, "nature": "simulation"},
                "risques": ([] if forecast.get("fiable") else ["Prévision de référence non fiable : trajectoire indicative."])
                + ([f"{len(down)} segment(s) en recul"] if down else []),
                "objectif_propose": {"kpi": kdef["id"], "valeur": best["total"] if best else None,
                                     "periode": f"{start} à {K.month_add(last, horizon)}", "origine": "deduit",
                                     "statut": "a_valider", "note": "Proposition : seule une cible saisie et validée par un humain est pilotée."},
                "validation": "décision humaine requise (Decision Center)"}
    owner = caps.get("action") or caps.get("planning") or lead
    actions = []
    for n, a in enumerate(axes, 1):
        for sgt in a["segments"] or [{}]:
            label = (f"{a['axe'].split(' ')[0]} « {sgt['segment']} » ({sgt['dimension']})" if sgt else a["axe"])
            actions.append({"action": label, "axe": a["axe"], "porteur": owner, "coordination": lead, "niveau": "N3",
                            "jalon": K.month_add(last, min(n * 2, horizon)), "base": sgt or None, "statut": "a_decider"})
    plan = {"actions": actions, "suivi": [kdef["id"]] + [f"{x['dimension']}={x['segment']}" for x in up + down],
            "validation": "décision humaine requise (Decision Center) ; exécution N3 après validation, N4 fermé, N5 désactivé"}
    impact = {"reference_figee": {"periode": last, "fenetre": assessment["fenetre"], "nature": "observe"},
              "impact_simule": {"scenario": best["nom"] if best else None, "gain": gain, "horizon_mois": horizon,
                                "nature": "simulation"},
              "impact_observe": None,
              "raison": "Aucune action exécutée et vérifiée (L3) : l'impact réel n'est pas encore mesurable.",
              "indicateurs": plan["suivi"]}
    content = {"business_assessment": assessment, "growth_opportunities": opportunities,
               "business_forecast": forecast, "strategic_scenarios": scenarios, "growth_strategy": strategy,
               "business_development_plan": plan, "business_impact_assessment": impact}
    livrables = []
    for key, name, cap, _step, _collab, proof in STRATEGY_DELIVERABLES:
        c = content[key]
        failed = "erreur" in c
        livrables.append({"cle": key, "nom": name, "capacite": cap, "nature": NATURE_OF[key],
                          "preuve": "L0" if failed else proof, "statut": "non_calculable" if failed else "calcule",
                          "producteur": lead or STRATEGY_TITLE, "collaborateur": caps.get(cap, ""),
                          "sources": [kdef.get("table", "")], "contenu": c, "hypotheses": hyps, "limites": limits})
    return {"manager": lead or None, "titre": STRATEGY_TITLE, "kpi": {k: kdef.get(k) for k in
            ("id", "label", "unit", "formula", "table", "axe_temporel", "periode", "statut")},
            "genere_le": (today or dt.date.today()).isoformat(), "natures": NATURES, "livrables": livrables,
            "autonomie": "N0-N3 ; N4 fermé ; N5 désactivé"}


def summary(pack: dict[str, Any]) -> list[dict]:
    """Une ligne par livrable (affichage, HAKIM)."""
    return [{"Livrable": x["nom"], "Nature": x["nature"], "Preuve": x["preuve"], "Statut": x["statut"],
             "Producteur": x["producteur"], "Collaborateur": x["collaborateur"] or "—"} for x in pack["livrables"]]
