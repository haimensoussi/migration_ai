"""A1 — Périmètre d'un Workspace : les ressources qui lui appartiennent, calculées côté serveur.

Aucun nouveau moteur : le périmètre est lu dans ce qui existe déjà (plan technique du Workspace, WorkforceSpec et
déploiement enregistrés dans l'architecture EIA). Les routes filtrent avec ces fonctions ; l'interface ne fait que
les appeler avec `?workspace=`. Une ressource est dans le périmètre si et seulement si un lien explicite la rattache
au Workspace (agent déployé, équipe déployée, plan technique, clé de Workspace) : jamais par recouvrement de noms.
"""
from __future__ import annotations

from typing import Any, Iterable


def scope(workspace_id: str, plan: dict | None, arch: dict | None) -> dict:
    """Périmètre : identifiants déployés (registre), employés de la spec, plan technique."""
    arch = arch or {}
    dep = arch.get("deployment") or {}
    spec = (arch.get("workforce") or {}).get("spec") or {}
    agents = [a for a in dep.get("agents") or [] if a.get("agent_id")]
    teams = [t for t in dep.get("equipes") or [] if t.get("team_id")]
    return {
        "workspace_id": workspace_id,
        "plan_id": (plan or {}).get("plan_id") or spec.get("plan_id") or "",
        "arch_id": arch.get("arch_id") or "",
        "agent_ids": sorted({a["agent_id"] for a in agents}),
        "handles": sorted({a["handle"] for a in agents if a.get("handle")}),
        "team_ids": sorted({t["team_id"] for t in teams}),
        "team_handles": sorted({t["handle"] for t in teams if t.get("handle")}),
        "employes": sorted({e["id"] for e in spec.get("employes") or [] if e.get("id")}),
        "deploiement": dep.get("statut") or ("brouillon" if agents else ""),
        "spec_statut": spec.get("statut") or "",
    }


def _keyed(row: dict, sc: dict) -> bool:
    return bool(sc.get("workspace_id")) and row.get("workspace_key") == sc["workspace_id"]


def decisions(rows: Iterable[dict], sc: dict) -> list[dict]:
    """Décisions demandées par un AI Employee déployé du Workspace, ou rattachées explicitement au Workspace."""
    ids = set(sc.get("agent_ids") or [])
    return [r for r in rows or [] if (r.get("agent_id") and r["agent_id"] in ids) or _keyed(r, sc)]


def actions(rows: Iterable[dict], sc: dict, decision_ids: Iterable[str]) -> list[dict]:
    """Actions et missions de l'Action Center issues d'une décision du périmètre, ou rattachées au Workspace."""
    dids = set(decision_ids or [])
    ids = set(sc.get("agent_ids") or [])
    return [r for r in rows or [] if (r.get("decision_id") and r["decision_id"] in dids)
            or (r.get("agent_id") and r["agent_id"] in ids) or _keyed(r, sc)]


def teams(available: Iterable[str], sc: dict) -> list[str]:
    """Équipes EIA consultables depuis le Workspace : uniquement celles qu'il a déployées."""
    mine = set(sc.get("team_ids") or []) | set(sc.get("team_handles") or [])
    return [t for t in available or [] if t in mine]


def deliverables(records: Iterable[dict], spec: dict) -> list[dict]:
    """Livrables du Workspace : seulement ceux produits pour SON plan technique (plan_id). Les identifiants
    d'employés et de contrats se répètent d'une spec à l'autre (ex. ag01-ventes) : ils ne suffisent jamais."""
    pid = (spec or {}).get("plan_id")
    return [r for r in records or [] if pid and r.get("plan_id") == pid]


def summary(sc: dict) -> dict[str, Any]:
    return {"agents": len(sc.get("agent_ids") or []), "equipes": len(sc.get("team_ids") or []),
            "employes": len(sc.get("employes") or []), "deploiement": sc.get("deploiement") or "aucun"}
