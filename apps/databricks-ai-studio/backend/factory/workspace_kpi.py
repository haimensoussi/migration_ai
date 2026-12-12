"""C — KPI principal du Workspace : choisi par l'utilisateur parmi les KPI candidats, puis validé.

Aucune sélection automatique : sans KPI principal validé, GROW demande de le choisir. Les candidats sont ceux déjà
déduits de la Discovery (team_builder.kpi_candidates, avec leur historique en mois). Si l'historique est
insuffisant, le blocage est expliqué et des alternatives sont proposées : autres KPI candidats assez longs, puis
schémas silver / gold du même domaine que l'utilisateur peut lire (liste fournie par l'appelant).
"""
from __future__ import annotations

import datetime as dt
from typing import Callable, Iterable

MIN_MONTHS = 2            # minimum des moteurs (strategy_growth.compose, forecast)
YOY_MONTHS = 13           # en dessous : comparaison annuelle et saisonnalité impossibles (avertissement)
LAYERS = ("_silver", "_gold")


class KpiChoiceError(ValueError):
    pass


def _months(c: dict) -> int:
    return int(c.get("historique_mois") or 0)


def candidates_view(cands: Iterable[dict]) -> list[dict]:
    out = []
    for c in cands or []:
        n = _months(c)
        out.append({"id": c["id"], "libelle": c.get("label") or c["id"], "table": c.get("table") or "",
                    "formule": c.get("formula") or "", "historique_mois": n, "previsible": bool(c.get("previsible")),
                    "eligible": n >= MIN_MONTHS,
                    "raison": "" if n >= MIN_MONTHS else f"Historique de {n} mois (minimum {MIN_MONTHS})."})
    return sorted(out, key=lambda x: (not x["eligible"], -x["historique_mois"], x["id"]))


def sibling_schemas(sources: Iterable[str], list_schemas: Callable[[str], Iterable[str]]) -> list[str]:
    """Schémas silver / gold du même domaine (ex. x_bronze → x_silver, x_gold) que l'utilisateur peut lister."""
    found = []
    for cat, sch in sorted({tuple(s.split(".")[:2]) for s in sources or [] if s.count(".") >= 2}):
        base = sch[: -len("_bronze")] if sch.endswith("_bronze") else ""
        if not base:
            continue
        try:
            visible = set(list_schemas(cat))
        except Exception:  # noqa: BLE001 - catalogue illisible : aucune alternative inventée
            continue
        found += [f"{cat}.{base}{suf}" for suf in LAYERS if f"{base}{suf}" in visible]
    return found


def alternatives(cands: Iterable[dict], current: str, sources: Iterable[str],
                 list_schemas: Callable[[str], Iterable[str]] | None = None) -> dict:
    kpis = [c for c in candidates_view(cands) if c["eligible"] and c["id"] != current][:5]
    return {"kpi": [{k: c[k] for k in ("id", "libelle", "historique_mois")} for c in kpis],
            "schemas": sibling_schemas(sources, list_schemas) if list_schemas else []}


def choose(cands: Iterable[dict], kpi_id: str, user: str, now: dt.datetime | None = None) -> dict:
    """Validation humaine du KPI principal ; refus explicite si l'historique est insuffisant."""
    c = next((x for x in cands or [] if x.get("id") == kpi_id), None)
    if c is None:
        raise KpiChoiceError(f"KPI inconnu parmi les candidats : {kpi_id}")
    n = _months(c)
    if n < MIN_MONTHS:
        raise KpiChoiceError(f"Historique insuffisant pour {c.get('label') or kpi_id} : {n} mois (minimum {MIN_MONTHS}).")
    t = (now or dt.datetime.now(dt.timezone.utc)).replace(microsecond=0).isoformat()
    return {"id": c["id"], "label": c.get("label") or c["id"], "table": c.get("table") or "",
            "formula": c.get("formula") or "", "historique_mois": n, "statut": "valide", "valide_par": user,
            "valide_le": t, "avertissements": [] if n >= YOY_MONTHS else
            [f"{n} mois d'historique : comparaison annuelle et saisonnalité non disponibles."]}


def principal(context: dict | None) -> dict | None:
    p = (context or {}).get("_kpi_principal") or None
    return p if p and p.get("statut") == "valide" else None
