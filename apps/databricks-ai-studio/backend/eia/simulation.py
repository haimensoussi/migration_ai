"""EIA Factory L03 — Simulation what-if et comparateur de scénarios (déterministe, preuve L1).

Prédire, simuler et optimiser restent distincts :
* prédire : forecast.forecast (méthode testée sur l'historique, fiabilité mesurée) ;
* simuler : appliquer à cette prévision de référence des hypothèses SAISIES (variation en %, à partir d'un mois) ;
  aucune hypothèse n'est inventée, aucun modèle causal n'est prétendu ;
* optimiser (choose) : retenir, parmi les scénarios simulés, celui qui sert l'objectif sous contraintes saisies ;
  c'est une comparaison de scénarios, pas un solveur.
"""
from __future__ import annotations

from backend.eia import forecast as F

NATURE = ("Simulation d'hypothèses saisies appliquées à la prévision de référence : ce n'est pas une prévision "
          "et aucun lien de cause à effet n'est démontré.")


class SimulationError(ValueError):
    pass


def _check(scenarios: list[dict]) -> None:
    if not scenarios:
        raise SimulationError("Au moins un scénario saisi est requis.")
    names = [str(s.get("nom") or "").strip() for s in scenarios]
    if not all(names) or len(set(names)) != len(names):
        raise SimulationError("Chaque scénario doit avoir un nom unique.")
    for s in scenarios:
        hyps = s.get("hypotheses") or []
        if not hyps:
            raise SimulationError(f"Scénario {s['nom']} : au moins une hypothèse saisie.")
        for h in hyps:
            if not str(h.get("libelle") or "").strip():
                raise SimulationError(f"Scénario {s['nom']} : chaque hypothèse doit être décrite.")
            v = h.get("variation_pct")
            if not isinstance(v, (int, float)) or isinstance(v, bool) or not -100 <= v <= 1000:
                raise SimulationError(f"Scénario {s['nom']} : variation_pct entre -100 et 1000 attendue.")


def simulate(periods: list[str], values: list[float], horizon: int, scenarios: list[dict], *, season_length: int = 12,
             metric: str = "", test_points: int = 6, max_error_pct: float = 15.0) -> dict:
    _check(scenarios)
    run = F.forecast(periods, values, horizon, season_length, test_points, max_error_pct, metric)
    fc = run.forecast
    base = [{"periode": p.period, "valeur": p.value} for p in fc.points]
    total0 = round(sum(p["valeur"] for p in base), 2)
    out = []
    for s in scenarios:
        pts = []
        for p in base:
            f = 1.0
            for h in s["hypotheses"]:
                if p["periode"] >= str(h.get("a_partir_de") or ""):
                    f *= 1 + h["variation_pct"] / 100
            pts.append({"periode": p["periode"], "valeur": round(p["valeur"] * f, 2)})
        tot = round(sum(p["valeur"] for p in pts), 2)
        out.append({"nom": s["nom"], "hypotheses": [{**h, "origine": "saisi"} for h in s["hypotheses"]], "points": pts,
                    "total": tot, "ecart": round(tot - total0, 2),
                    "ecart_pct": round((tot - total0) / abs(total0) * 100, 2) if total0 else None})
    return {"nature": NATURE, "preuve": "L1", "metrique": metric,
            "reference": {"methode": fc.method, "fiable": fc.reliable, "note": fc.reliability_note,
                          "erreur_test_pct": fc.backtest_error_pct, "points": base, "total": total0,
                          "hypotheses": list(fc.assumptions)},
            "scenarios": out,
            "limites": [NATURE] + ([] if fc.reliable else ["Prévision de référence non fiable : scénarios indicatifs."])}


def choose(result: dict, objective: str = "max", min_total: float | None = None, max_total: float | None = None) -> dict:
    """Scénario retenu parmi les scénarios simulés (objectif et bornes saisis par l'utilisateur)."""
    if objective not in ("max", "min"):
        raise SimulationError("Objectif : max ou min.")
    ok = [s for s in result["scenarios"] if (min_total is None or s["total"] >= min_total)
          and (max_total is None or s["total"] <= max_total)]
    excluded = [s["nom"] for s in result["scenarios"] if s not in ok]
    if not ok:
        return {"retenu": None, "exclus": excluded, "raison": "Aucun scénario ne respecte les contraintes saisies.",
                "nature": "Comparaison de scénarios saisis (pas un solveur)."}
    best = (max if objective == "max" else min)(ok, key=lambda s: s["total"])
    return {"retenu": best["nom"], "total": best["total"], "ecart": best["ecart"], "exclus": excluded,
            "raison": f"{'Plus haut' if objective == 'max' else 'Plus bas'} total parmi {len(ok)} scénario(s) admissible(s).",
            "nature": "Comparaison de scénarios saisis (pas un solveur).", "validation": "a_valider"}
