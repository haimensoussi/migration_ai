"""V1.1 I5c — Sauvegarde des organisations liées dans eia_architectures (contrat V1 EiaRepository / SqlEiaStore).

Une ligne par organisation liée : arch_id = org_id (référence portée par le manifeste), plan_id = workspace_id,
statut eia_valide (architecture EIA validée par un humain identifié), mesh et eia en JSON, le reste de
l'organisation dans deployment.workspace_factory. Chaque décision est journalisée dans eia_events.
Liaison annulée (contrôle de conformité en échec) : statut retiree. Aucune suppression physique.
Les architectures V1 (Transformation Center) n'ont pas de bloc workspace_factory : elles ne sont jamais relues ici.
"""
from __future__ import annotations

import json

from backend.eia.store import EiaRepository
from backend.eia_factory import OrgError, OrgRegistry

TABLE = "eia_architectures"
SOURCE = "workspace_factory"
LINKED, RETIRED = "eia_valide", "retiree"


def _j(v) -> str:
    return json.dumps(v, ensure_ascii=False, default=str)


def from_row(row: dict | None) -> dict | None:
    """Organisation reconstituée à l'identique ; None pour une architecture V1 ou retirée."""
    if not row or row.get("status") == RETIRED:
        return None
    meta = (row.get("deployment") or {}).get(SOURCE)
    if not isinstance(meta, dict):
        return None
    return {**meta, "org_id": row["arch_id"], "workspace_id": row["plan_id"], "mesh": row.get("mesh") or {},
            "eia": row.get("eia") or {}}


class PersistentOrgRegistry(OrgRegistry):
    """OrgRegistry sauvegardé : mémoire (cache) + eia_architectures (source de vérité au redémarrage)."""

    def __init__(self, repo: EiaRepository):
        super().__init__()
        self.repo = repo
        self.last_error = ""

    def put(self, org: dict, user: str = "") -> str:
        if not user or user.startswith("agent:"):
            raise OrgError("Sauvegarde de l'organisation réservée à un utilisateur identifié")
        oid, wid = org["org_id"], org["workspace_id"]
        meta = {k: v for k, v in org.items() if k not in ("org_id", "workspace_id", "mesh", "eia")}
        meta.update(statut="validee", valide_par=user)
        cur = self.repo.architecture(oid)
        t = self.repo.clock()
        if cur is None:
            self.repo.s.insert(TABLE, {
                "arch_id": oid, "plan_id": wid, "name": f"Organisation AG10 - {wid}"[:120], "status": LINKED,
                "mesh": _j(org.get("mesh") or {}), "eia": _j(org.get("eia") or {}), "deployment": _j({SOURCE: meta}),
                "created_by": user, "created_at": t, "updated_by": user, "updated_at": t, "decided_by": user,
                "decided_at": t})
            self.repo.log("architecture", oid, LINKED, user, {"source": SOURCE, "workspace_id": wid})
        elif cur["status"] == RETIRED:
            self.repo.s.update(TABLE, {"arch_id": oid}, {"status": LINKED, "decided_by": user, "decided_at": t,
                                                        "updated_by": user, "updated_at": t})
            self.repo.log("architecture", oid, LINKED, user, {"source": SOURCE, "workspace_id": wid, "reprise": True})
        self.orgs[oid] = {**meta, "org_id": oid, "workspace_id": wid, "mesh": org.get("mesh") or {},
                          "eia": org.get("eia") or {}}
        return oid

    def find(self, org_id: str) -> dict | None:
        if not org_id:
            return None
        if org_id in self.orgs:
            return self.orgs[org_id]
        try:
            org = from_row(self.repo.architecture(org_id))
        except Exception as e:  # noqa: BLE001 - table illisible : la page affiche « contenu non chargé »
            self.last_error = str(e)[:300]
            return None
        if org is not None:
            self.orgs[org_id] = org
        return org

    def discard(self, org_id: str, user: str = "", reason: str = "") -> None:
        self.orgs.pop(org_id, None)
        cur = self.repo.architecture(org_id)
        if cur and cur["status"] != RETIRED:
            t = self.repo.clock()
            self.repo.s.update(TABLE, {"arch_id": org_id}, {"status": RETIRED, "decided_by": user or "factory",
                                                            "decided_at": t, "updated_by": user or "factory",
                                                            "updated_at": t})
            self.repo.log("architecture", org_id, RETIRED, user or "factory", {"source": SOURCE, "motif": reason})
