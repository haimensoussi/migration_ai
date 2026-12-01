"""V1 L9 (FB10) — Cockpit KPI par domaine : dernière valeur, variations, tendance, prévision et alertes.

Lecture seule sous l'identité de l'utilisateur ; seuils et prévisions affichés avec leur statut (« à valider »).
OPT-05 : cache court des résultats SQL identiques (même utilisateur, même requête) pour un cockpit réactif.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import time
from dataclasses import asdict
from typing import Any

from backend.eia import alerting as AL
from backend.eia import forecast as FC
from backend.eia import kpi as K


class ResultCache:
    """OPT-05 : réutilise un résultat SQL identique pendant `ttl` secondes (clé = utilisateur + requête)."""

    def __init__(self, client: Any, user: str, ttl: int = 300, store: dict | None = None, clock=time.monotonic):
        self.client, self.user, self.ttl, self.clock = client, user, ttl, clock
        self.store = store if store is not None else {}
        self.hits = self.misses = 0

    def query(self, statement: str, params=None, row_limit=None):
        key = hashlib.sha256(f"{self.user}|{statement}|{params}|{row_limit}".encode()).hexdigest()
        hit = self.store.get(key)
        if hit and self.clock() - hit[0] < self.ttl:
            self.hits += 1
            return hit[1]
        self.misses += 1
        res = self.client.query(statement, params, row_limit=row_limit) if params else \
            self.client.query(statement, row_limit=row_limit)
        self.store[key] = (self.clock(), res)
        return res


def trend(series: dict[str, float], window: int = 3) -> str:
    vals = [series[p] for p in sorted(series)][-window:]
    if len(vals) < 2:
        return "indéterminée"
    d = vals[-1] - vals[0]
    tol = abs(vals[0]) * 0.005 if vals[0] else 0      # ±0,5 % : stable (proposition à valider)
    return "hausse" if d > tol else "baisse" if d < -tol else "stable"


def kpi_card(cfg: Any, kpi_id: str, source: Any, today: dt.date, horizon: int = 3) -> dict:
    kdef = cfg.kpi(kpi_id)
    card = {"kpi": kpi_id, "libelle": kdef.get("label", kpi_id), "unite": kdef.get("unit", ""),
            "sens": kdef.get("direction", ""), "erreurs": []}
    try:
        data = source.fetch(cfg, kpi_id, today)
    except Exception as e:  # noqa: BLE001 - un KPI indisponible n'empêche pas le cockpit
        card["erreurs"].append(f"Lecture : {e}")
        return card
    series = K.by_dimension(data.points).get("", {}) or {}
    if not series:                                           # KPI par dimension : total ou moyenne par période
        agg: dict[str, list] = {}
        for p in data.points:
            agg.setdefault(p["period"], []).append(p["value"])
        rate = card["unite"] in K.RATE_UNITS
        series = {k: (sum(v) / len(v) if rate else sum(v)) for k, v in agg.items()}
    card.update(K.compare(series, 1, card["unite"]))
    card["tendance"] = trend(series)
    card["serie"] = [{"periode": p, "valeur": series[p]} for p in sorted(series)]
    card["source"] = data.evidence.source if data.evidence else ""
    try:
        per = sorted(series)
        run = FC.forecast(per, [series[p] for p in per], horizon, metric=kpi_id)
        f = run.forecast
        card["prevision"] = {"methode": f.method, "fiable": f.reliable, "note": f.reliability_note,
                             "erreur_test_pct": f.backtest_error_pct,
                             "points": [asdict(p) if hasattr(p, "__dataclass_fields__") else p for p in f.points]}
    except Exception as e:  # noqa: BLE001
        card["prevision"] = {"indisponible": str(e)}
    alerts = []
    for rule in [r for r in cfg.rules if r.get("kpi") == kpi_id]:
        try:
            got, _ = AL.evaluate_rule(cfg, rule, data)
            alerts += [{"severite": a.severity, "titre": a.title, "message": a.message, "statut_regle": a.rule_status}
                       for a in got]
        except Exception as e:  # noqa: BLE001
            card["erreurs"].append(f"Règle {rule.get('id')} : {e}")
    card["alertes"] = sorted(alerts, key=lambda a: -AL.SEV_RANK.get(a["severite"], 0))
    return card


def cockpit(cfg: Any, source: Any, today: dt.date | None = None, horizon: int = 3) -> dict:
    today = today or dt.date.today()
    cards = [kpi_card(cfg, k["id"], source, today, horizon) for k in cfg.kpis]
    return {"equipe": cfg.team_id, "nom": cfg.name, "kpis": cards,
            "alertes": sum(len(c.get("alertes") or []) for c in cards),
            "critiques": sum(1 for c in cards for a in c.get("alertes") or [] if a["severite"] == "critique"),
            "statut_seuils": "à valider" if any(r.get("status") == "a_valider" for r in cfg.rules) else "validés"}
