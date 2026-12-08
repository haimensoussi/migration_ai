"""V1.1 I5c (L18) — Business Cockpit d'un Workspace (S63) et Enterprise Cockpit transverse (S65, socle).

Business Cockpit : les KPI candidats de l'organisation liée, calculés à la lecture avec les droits de l'utilisateur
(Zero Data Ingestion), par la carte KPI V1 (backend.cockpit.kpi_card : dernière valeur, variations, tendance,
prévision). Aucune règle d'alerte ni seuil : ils n'existent qu'après validation métier.
Enterprise Cockpit : agrégats sur tous les Workspaces ; la vue Growth & Strategy est prévue en V3.
"""
from __future__ import annotations

import datetime as dt
import re
from types import SimpleNamespace

from backend import cockpit as C
from backend.eia import kpi as K
from backend.factory import validation as V

MAX_KPIS = 12
NO_THRESHOLD = "Aucun seuil : à définir et valider par le responsable métier"
GROWTH_STRATEGY = "Growth & Strategy (objectifs d'entreprise, trajectoires, arbitrages) : prévu en V3"
_TABLE = re.compile(r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")


def quote(full_name: str) -> str:
    if not _TABLE.match(full_name or ""):
        raise ValueError(f"Nom de table invalide : {full_name}")
    return ".".join(f"`{p}`" for p in full_name.split("."))


class CandidateConfig:
    """Configuration au contrat lu par kpi_card (kpi(), kpis, rules), construite sur les KPI candidats."""

    def __init__(self, team_id: str, name: str, candidates: list[dict]):
        self.team_id, self.name = team_id, name
        self.kpis = list(candidates)
        self.rules: list[dict] = []                 # aucune règle sans validation métier
        self._by = {k["id"]: k for k in self.kpis}

    def kpi(self, kpi_id: str) -> dict:
        return self._by[kpi_id]


class CandidateSource:
    """Exécute la requête du KPI candidat ({alias} -> table source) ; mois en cours et futurs exclus."""

    def __init__(self, sql):
        self.sql = sql

    def fetch(self, cfg, kpi_id: str, today: dt.date):
        k = cfg.kpi(kpi_id)
        q = k["sql"].replace("{" + k["alias"] + "}", quote(k["table"]))
        if "{" in q:
            raise ValueError("Requête du KPI incomplète (référence de table non résolue)")
        pts, _ = K.to_points(self.sql.query(q).get("rows") or [], k.get("grain") or "mois")
        pts, _ = K.drop_incomplete(pts, today)
        return SimpleNamespace(points=pts, evidence=SimpleNamespace(source=k["table"]))


def select(candidates: list[dict], limit: int = MAX_KPIS) -> list[dict]:
    """Au plus `limit` KPI, répartis entre les tables (une par table à tour de rôle), ordre stable."""
    by: dict[str, list[dict]] = {}
    for k in candidates:
        by.setdefault(k.get("table", ""), []).append(k)
    out, i = [], 0
    while len(out) < limit and any(i < len(v) for v in by.values()):
        out += [v[i] for v in by.values() if i < len(v)][:limit - len(out)]
        i += 1
    return out


def business_cockpit(manifest, org: dict | None, sql, today: dt.date | None = None, limit: int = MAX_KPIS) -> dict:
    today = today or dt.date.today()
    out = {"workspace": manifest.name, "kpis": [], "non_calcules": 0, "seuils": NO_THRESHOLD, "info": ""}
    if not org:
        out["info"] = "Organisation non liée : générez-la depuis le Factory Portal (onglet Organisation)."
        return out
    cands = [k for k in org.get("kpi_candidats") or [] if k.get("sql") and k.get("table") and k.get("alias")]
    if not cands:
        out["info"] = ("Aucun KPI calculable dans l'organisation liée (organisation liée avant I5c ou sources sans "
                       "axe temporel) : régénérez-la depuis le Factory Portal.")
        return out
    chosen = select(cands, limit)
    cfg = CandidateConfig(manifest.workspace_id, manifest.name, chosen)
    src = CandidateSource(sql)
    for k in chosen:
        card = C.kpi_card(cfg, k["id"], src, today)
        card.update(statut="à valider", table=k["table"], formule=k.get("formula") or "", limites=k.get("limits") or "")
        out["kpis"].append(card)
    out["non_calcules"] = len(cands) - len(chosen)
    out["en_erreur"] = sum(1 for c in out["kpis"] if c.get("erreurs"))
    return out


def enterprise_cockpit(service, registry) -> dict:
    rows = []
    for w in service.workspaces():
        m = service.engine.get(w["workspace_id"])
        rep = V.report(service.engine, m.workspace_id)
        org = registry.find(m.org_ref) if m.org_ref else None
        eia = (org or {}).get("eia") or {}
        pending = sum(1 for p in service.workflows.proposals.values()
                      if p.workspace_id == m.workspace_id and p.status == "proposee")
        rows.append({"Workspace": m.name, "Domaine": m.domain, "Statut": m.status,
                     "Conformité": f"{rep['conformes']}/{rep['total']}", "conforme": rep["conforme"],
                     "Organisation": "liée" if org else ("non chargée" if m.org_ref else "non générée"),
                     "Agents": len(eia.get("agents") or {}), "Équipes": len(eia.get("equipes") or []),
                     "KPI candidats": len((org or {}).get("kpi_candidats") or []), "Propositions en attente": pending})
    active = [r for r in rows if r["Statut"] != "archive"]
    # S77 : monitoring des workflows via le LEDGER (non critique)
    try:
        from backend.runtime.metering import LEDGER
        wf_summary = LEDGER.workflow_summary()
    except Exception:  # noqa: BLE001
        wf_summary = []
    total_runs = sum(a["runs"] for a in wf_summary)
    total_reprises = sum(a["reprises"] for a in wf_summary)
    totals = [("Workspaces actifs", len(active)), ("Organisations liées", sum(r["Organisation"] == "liée" for r in active)),
              ("Agents", sum(r["Agents"] for r in active)), ("KPI candidats", sum(r["KPI candidats"] for r in active)),
              ("Workspaces conformes", f"{sum(r['conforme'] for r in active)}/{len(active)}"),
              ("Propositions en attente", sum(r["Propositions en attente"] for r in active)),
              ("Workflows exécutés", total_runs),
              ("Taux de reprise", f"{total_reprises}/{total_runs}" if total_runs else "0/0")]
    return {"totaux": totals, "workspaces": [{k: v for k, v in r.items() if k != "conforme"} for r in rows],
            "monitoring": wf_summary, "growth_strategy": GROWTH_STRATEGY}
