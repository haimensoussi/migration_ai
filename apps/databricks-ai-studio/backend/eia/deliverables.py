"""EIA Factory L02 — Business Deliverables Registry (« Produce Once — Use Everywhere »).

Extension du registre d'artefacts existant (runtime.artifacts.ArtifactStore, table shared_artifacts, type « livrable ») :
aucun nouveau moteur ni nouvelle table. Un livrable publié porte son contrat de sortie, son résultat structuré
(résumé, jamais de lignes brutes), sa preuve (L0 texte, L1 calcul, L2 préparation, L3 action réelle), sa
validité et son historique de réutilisation. Avant de recalculer, un employé cherche un livrable compatible :
même capacité, même périmètre, encore valide, visible par l'utilisateur et non rejeté.
"""
from __future__ import annotations

import datetime as dt
import json
from typing import Any, Iterable

from backend.eia import workforce_spec as ws

KIND = "livrable"
VALIDATION = ("a_valider", "valide", "rejete")


class DeliverableError(ValueError):
    pass


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


def _iso(t: dt.datetime) -> str:
    return t.isoformat(timespec="seconds")


def scope_of(contract: dict) -> dict:
    return {"domaine": contract.get("domaine", ""), "sources": sorted(contract.get("sources") or [])}


def make_record(contract: dict, result: dict, *, proof: str, producer: str = "", version: int = 1,
                valid_hours: float | None = 24, assumptions: Iterable[str] = (), artifact_ref: str = "",
                now: dt.datetime | None = None, plan_id: str = "") -> dict:
    """Production d'un livrable conforme à son contrat. Un texte seul (L0) n'est jamais « produit »."""
    if proof not in ws.PROOFS:
        raise DeliverableError(f"Niveau de preuve inconnu : {proof}")
    if proof == "L0":
        raise DeliverableError("Une description textuelle (L0) ne constitue pas un livrable produit.")
    if not isinstance(result, dict) or not result:
        raise DeliverableError("Résultat structuré obligatoire.")
    t = now or _now()
    return {"id": contract["id"], "type": contract.get("capacite"), "nom": contract.get("nom"),
            "producteur": producer or contract.get("producteur"), "mission": contract.get("mission"),
            "objectif": contract.get("objectif", ""), "perimetre": scope_of(contract), "version": version,
            "produit_le": _iso(t), "sources": list(contract.get("sources") or []), "hypotheses": list(assumptions),
            "resultat": result, "artefact": artifact_ref, "validation": "a_valider", "preuve": proof,
            "confidentialite": contract.get("confidentialite", "interne"), "qualite": list(contract.get("qualite") or []),
            "valide_jusqu_au": _iso(t + dt.timedelta(hours=valid_hours)) if valid_hours else "",
            "dependances": list(contract.get("dependances") or []), "reutilisations": [],
            "plan_id": plan_id or contract.get("plan_id") or ""}     # A1 : rattachement au Workspace (plan technique)


def make_text_record(contract: dict, text: str, *, producer: str = "", sources: Iterable[str] = (),
                     now: dt.datetime | None = None, plan_id: str = "", demande: str = "") -> dict:
    """LOT04 (décision utilisateur 14/12) : réponse d'un AI Employee à sa mission, enregistrée comme livrable
    « produit, non calculé (L0) », toujours à valider par un humain. Jamais réutilisé comme résultat calculé."""
    text = (text or "").strip()
    if not text:
        raise DeliverableError("Réponse vide : aucun livrable à enregistrer.")
    t = now or _now()
    return {"id": contract["id"], "type": contract.get("capacite"), "nom": contract.get("nom"),
            "producteur": producer or contract.get("producteur"), "mission": contract.get("mission"),
            "objectif": contract.get("objectif", ""), "perimetre": scope_of(contract), "version": 1,
            "produit_le": _iso(t), "sources": list(sources or contract.get("sources") or []), "hypotheses": [],
            "resultat": {"texte": text[:20000], "demande": demande[:2000]}, "artefact": "", "validation": "a_valider",
            "preuve": "L0", "nature": "reponse_agent", "confidentialite": contract.get("confidentialite", "interne"),
            "qualite": list(contract.get("qualite") or []), "valide_jusqu_au": "", "dependances": [],
            "reutilisations": [], "plan_id": plan_id or contract.get("plan_id") or ""}


class DeliverableRegistry:
    def __init__(self, store: Any):
        self.store = store

    def publish(self, record: dict, owner: str, workspace_key: str = "", visibility: str = "workspace",
                allow_text: bool = False) -> dict:
        if record.get("preuve") == "L0" and not (allow_text and record.get("nature") == "reponse_agent"):
            raise DeliverableError("Une description textuelle (L0) ne constitue pas un livrable produit.")
        return self.store.share(kind=KIND, title=f"{record.get('nom') or record['id']} v{record['version']}", owner=owner,
                                payload=record, workspace_key=workspace_key, visibility=visibility,
                                nature=record["preuve"], source_ref=f"{record['id']}@{record['version']}")

    def _records(self, user: str, keys: Iterable[str] | None) -> list[tuple[dict, dict]]:
        out = []
        for r in self.store.list(user, keys, kind=KIND):
            try:
                out.append((r, json.loads(r.get("payload_json") or "{}")))
            except ValueError:
                continue
        return out

    def records(self, user: str, workspace_keys: Iterable[str] | None = None) -> list[dict]:
        """Toutes les versions publiées visibles par l'utilisateur (même règle de visibilité), avec leur référence."""
        return [{**p, "ref": r["ref"]} for r, p in self._records(user, workspace_keys)]

    def find_compatible(self, contract: dict, user: str, workspace_keys: Iterable[str] | None = None,
                        now: dt.datetime | None = None) -> dict | None:
        """Livrable réutilisable : même type et périmètre, encore valide, visible, non rejeté ; le plus récent."""
        t, scope = _iso(now or _now()), scope_of(contract)
        ok = [(r, p) for r, p in self._records(user, workspace_keys)
              if p.get("type") == contract.get("capacite") and p.get("perimetre") == scope
              and p.get("preuve") != "L0" and p.get("validation") != "rejete" and p.get("valide_jusqu_au", "") > t]
        if not ok:
            return None
        r, p = max(ok, key=lambda x: x[1].get("produit_le", ""))
        return {**p, "ref": r["ref"]}

    def _row(self, ref: str) -> tuple[dict, dict]:
        aid = ref.replace("art://", "")
        rows = self.store.data.query(f"SELECT * FROM {self.store.t} WHERE artifact_id = :a", {"a": aid}).get("rows") or []
        if not rows:
            raise DeliverableError(f"Livrable introuvable : {ref}")
        row = dict(rows[0])
        return row, json.loads(row.get("payload_json") or "{}")

    def _put(self, row: dict, payload: dict) -> None:
        row["payload_json"] = json.dumps(payload, ensure_ascii=False, default=str)
        row.pop("ref", None)
        self.store.data.upsert(self.store.t, [row], keys=["artifact_id"])

    def mark_reused(self, ref: str, by: str, mission: str = "", now: dt.datetime | None = None) -> None:
        """Historique de réutilisation (même artefact, payload mis à jour)."""
        row, p = self._row(ref)
        p.setdefault("reutilisations", []).append({"par": by, "mission": mission, "le": _iso(now or _now())})
        self._put(row, p)

    # -- MIG04 : versions, validation, traçabilité -------------------------------------------------------------
    def versions(self, deliverable_id: str, user: str, workspace_keys: Iterable[str] | None = None) -> list[dict]:
        """Versions publiées d'un livrable (la plus récente d'abord), avec leur référence."""
        out = [{**p, "ref": r["ref"]} for r, p in self._records(user, workspace_keys) if p.get("id") == deliverable_id]
        return sorted(out, key=lambda p: (int(p.get("version") or 0), p.get("produit_le", "")), reverse=True)

    def publish_version(self, record: dict, owner: str, workspace_key: str = "", visibility: str = "workspace",
                        workspace_keys: Iterable[str] | None = None, allow_text: bool = False) -> dict:
        """Nouvelle version (n+1) : l'ancienne reste consultable et est référencée (remplace)."""
        prev = self.versions(record["id"], owner, workspace_keys if workspace_keys is not None else
                             ([workspace_key] if workspace_key else None))
        if record.get("plan_id"):                       # A1 : la numérotation des versions reste propre au Workspace
            prev = [p for p in prev if p.get("plan_id") == record["plan_id"]]
        rec = {**record, "version": int(prev[0].get("version") or 0) + 1 if prev else 1,
               "remplace": prev[0]["ref"] if prev else ""}
        return {**rec, "ref": self.publish(rec, owner, workspace_key, visibility, allow_text=allow_text)["ref"]}

    def decide(self, ref: str, verdict: str, by: str, motif: str = "", now: dt.datetime | None = None) -> dict:
        """Niveau de validation d'un livrable : valide ou rejete (motif obligatoire), historisé."""
        if verdict not in ("valide", "rejete"):
            raise DeliverableError("Verdict : valide ou rejete.")
        if verdict == "rejete" and not motif.strip():
            raise DeliverableError("Motif obligatoire pour un rejet.")
        row, p = self._row(ref)
        if p.get("producteur") and p["producteur"] == by:
            raise DeliverableError("Le producteur ne valide pas son propre livrable.")
        p.setdefault("validations", []).append({"de": p.get("validation"), "vers": verdict, "par": by, "motif": motif,
                                                "le": _iso(now or _now())})
        p["validation"] = verdict
        self._put(row, p)
        return {**p, "ref": ref}


def lineage(record: dict) -> dict:
    """Traçabilité d'un livrable produit : producteur, mission, objectif, sources, hypothèses, version, validation."""
    return {k: record.get(k) for k in ("id", "producteur", "mission", "objectif", "sources", "hypotheses", "version",
                                       "remplace", "produit_le", "preuve", "validation", "valide_jusqu_au",
                                       "dependances")}
