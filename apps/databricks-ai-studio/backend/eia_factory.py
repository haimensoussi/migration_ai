"""V1.1 L14 — EIA Factory : organisation métier générée depuis les données d'un Workspace (S52, S53).

- generate_org() : l'Enterprise Architect AG10 (backend.eia.mesh_architect, V1) conçoit le Data Mesh puis l'EIA à
  partir de la découverte (structure des tables) et des KPI candidats. Aucun agent prédéfini : agents et équipes
  découlent des données. Le Workspace Architect WF-AG02 n'intervient pas (environnement ≠ organisation).
- apply_org() : lie l'organisation au Workspace par référence (manifest.org_ref), après validation humaine, puis
  relance les contrôles VC01-VC12 (retour arrière si échec). Le manifeste ne contient jamais l'organisation.
- La construction des agents (AG09, org_designer.deploy, brouillons) et la publication restent inchangées.
Aucune fonction de ce module ne lit ni n'écrit de table : la découverte est fournie par l'appelant.
"""
from __future__ import annotations

import hashlib
import json

from backend.eia import mesh_architect as ma
from backend.eia import team_builder as tb
from backend.factory import validation as V

DESIGNER = "AG10"


class OrgError(ValueError):
    pass


def _fingerprint(obj) -> str:
    raw = json.dumps(obj, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:12]


def generate_org(workspace_id: str, discovery: dict, candidates: list[dict] | None = None, *, objectives=(),
                 enterprise: str = "", owner: str = "", filiere: str = "Transverse") -> dict:
    """Organisation proposée par AG10 (statut « à valider »). candidates=None : KPI candidats déduits de la structure."""
    if not workspace_id:
        raise OrgError("Workspace requis")
    if not [t for t in (discovery or {}).get("tables") or [] if "erreur" not in t]:
        raise OrgError("Aucune table exploitable dans la découverte : organisation non générée")
    cands = list(candidates) if candidates is not None else tb.kpi_candidates(discovery)
    mesh = ma.propose_mesh(discovery, cands, enterprise or workspace_id)
    eia = ma.design_eia(mesh, filiere=filiere, owner=owner)
    body = {"workspace_id": workspace_id, "objectifs": list(objectives), "mesh": mesh, "eia": eia}
    fp = _fingerprint(body)
    return {"org_id": f"org:{workspace_id}@{fp}", "concepteur": DESIGNER, "statut": "a_valider", "empreinte": fp,
            **body, "avertissements": list(eia.get("avertissements") or []),
            "kpi_candidats": cands}          # I5c : SQL des KPI pour le cockpit (hors empreinte : org_id inchangé)


def agent_keys(org: dict) -> list[str]:
    """Chefs et agents de l'organisation (tous issus de generate_org)."""
    eia = org.get("eia") or {}
    chefs = [e["chef_handle"] for e in eia.get("equipes") or [] if e.get("chef_handle")]
    return chefs + sorted((eia.get("agents") or {}).keys())


class OrgRegistry:
    """Organisations liées, par référence (mémoire). Version sauvegardée : backend/factory/org_store.py (I5c)."""

    def __init__(self):
        self.orgs: dict[str, dict] = {}

    def put(self, org: dict, user: str = "") -> str:
        self.orgs[org["org_id"]] = org
        return org["org_id"]

    def find(self, org_id: str) -> dict | None:
        return self.orgs.get(org_id) if org_id else None

    def known(self, org_id: str) -> bool:
        return self.find(org_id) is not None

    def discard(self, org_id: str, user: str = "", reason: str = "") -> None:
        """Liaison annulée (contrôle de conformité en échec) : l'organisation n'est plus référencée."""
        self.orgs.pop(org_id, None)

    def get(self, org_id: str) -> dict:
        org = self.find(org_id)
        if org is None:
            raise OrgError(f"Organisation inconnue : {org_id}")
        return org


def apply_org(engine, registry: OrgRegistry, workspace_id: str, org: dict, approved_by: str):
    """Lie l'organisation au Workspace (référence seule), après validation humaine ; idempotent."""
    if not approved_by:
        raise OrgError("Validation humaine requise (approved_by)")
    if org.get("workspace_id") != workspace_id:
        raise OrgError("Organisation générée pour un autre Workspace")
    if org.get("concepteur") != DESIGNER:
        raise OrgError("Organisation non conçue par l'EIA Architect (AG10)")
    m = engine.get(workspace_id)
    registry.put(org, approved_by)
    if m.org_ref == org["org_id"]:
        return m
    new = engine.store.save(m.evolve(org_ref=org["org_id"]), "org", f"{org['org_id']} par {approved_by} (AG10)")
    rep = V.report(engine, workspace_id)
    if not rep["conforme"]:
        engine.rollback(workspace_id, "organisation : contrôle de conformité en échec")
        registry.discard(org["org_id"], approved_by, "contrôle de conformité en échec")
        raise OrgError("Contrôle de conformité en échec : " + ", ".join(a["code"] for a in rep["anomalies"]))
    return new
