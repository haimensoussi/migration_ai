"""F — Business Cockpit du Workspace (écran principal de MANAGE), assemblé à partir des moteurs existants.

KPI principal validé (C) et sa situation (strategy_growth : Business Assessment), objectifs de la WorkforceSpec
mesurés par objectives.measure (réalisé, cible, écart), décisions et actions du périmètre (A), alertes des équipes
déployées. Aucun chiffre n'est estimé ici : ce qui n'est pas mesurable est déclaré « non mesuré » avec sa raison.
"""
from __future__ import annotations

from typing import Any, Iterable

from backend.eia import objectives as ob


def objectives_status(objs: Iterable[dict], principal_id: str, series: dict[str, float]) -> list[dict]:
    """Objectifs : seuls les objectifs validés par un humain sont suivis ; mesure sur le KPI principal."""
    out = []
    for o in objs or []:
        row: dict[str, Any] = {"objectif": o.get("description") or o.get("id"), "kpi": o.get("kpi_ref"),
                               "statut": o.get("statut") or "a_valider", "cible": None, "realise": None,
                               "ecart": None, "ecart_pct": None, "situation": ""}
        if row["statut"] != "valide":
            row["situation"] = "objectif non validé : non suivi"
        elif o.get("kpi_ref") != principal_id:
            row["situation"] = "non mesuré ici : KPI différent du KPI principal"
        elif not series:
            row["situation"] = "non mesuré : aucune donnée du KPI principal"
        else:
            try:
                m = ob.measure(o, series)
                row.update(cible=m.get("cible"), realise=(m.get("reel") or {}).get("valeur"), ecart=m.get("ecart"),
                           ecart_pct=m.get("ecart_pct"), situation=m.get("statut") or "")
            except ob.ObjectiveError as e:
                row["situation"] = f"non mesuré : {e}"
        out.append(row)
    return out


def assemble(*, principal: dict | None, assessment: dict | None, kpi_error: str, objectives: list[dict],
             decisions: list[dict], actions: list[dict], alerts: dict | None, workforce_live: dict | None) -> dict:
    open_dec = list(decisions or [])          # boîte du Decision Center déjà filtrée : décisions en attente
    running = [a for a in actions if a.get("status") not in ("executee", "annulee")]
    return {
        "kpi_principal": principal, "situation": assessment, "kpi_info": kpi_error,
        "objectifs": objectives,
        "ecarts": [o for o in objectives if o.get("ecart") is not None],
        "decisions": {"a_prendre": len(open_dec), "liste": [{k: d.get(k) for k in ("decision_id", "title", "status")}
                                                           for d in open_dec[:10]]},
        "actions": {"en_cours": len(running), "liste": [{k: a.get(k) for k in ("action_id", "title", "level", "status")}
                                                         for a in running[:10]]},
        "alertes": alerts,
        "ai_workforce": {"operationnelle": bool((workforce_live or {}).get("operationnelle")),
                         "reste": (workforce_live or {}).get("reste") or []},
    }
