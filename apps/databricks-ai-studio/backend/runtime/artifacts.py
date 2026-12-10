"""V1 L5 (OPT-13) — Partage d'artefacts entre espaces et Workspaces, par référence (art://A-...).

Un artefact est un résumé (jamais de lignes brutes) : découverte, carte, graphique, rapport, Skill. Visibilité :
privé (auteur), workspace (membres du Workspace), entreprise (tous). Lecture filtrée par les Workspaces accessibles.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from dataclasses import dataclass
from typing import Any, Callable, Iterable

from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError

KINDS = ("decouverte", "table", "carte", "graphique", "rapport", "skill", "blueprint",
         "livrable")                     # EIA Factory L02 : Business Deliverables Registry (backend.eia.deliverables)
VISIBILITY = ("prive", "workspace", "entreprise")
MAX_PAYLOAD = 40000


@dataclass
class ArtifactStore:
    data: Any
    table: Callable[[str], str]

    @property
    def t(self) -> str:
        return self.table("shared_artifacts")

    def share(self, *, kind: str, title: str, owner: str, payload: dict, workspace_key: str = "",
              visibility: str = "workspace", nature: str = "inconnu", source_ref: str = "") -> dict:
        if kind not in KINDS or visibility not in VISIBILITY:
            raise ProviderConfigError(f"Artefact invalide (type {kind!r}, visibilité {visibility!r}).")
        if visibility == "workspace" and not workspace_key:
            raise ProviderConfigError("Partage Workspace sans Workspace actif.")
        body = json.dumps(payload, ensure_ascii=False, default=str)
        if len(body) > MAX_PAYLOAD:
            raise ProviderConfigError("Artefact trop volumineux : partagez un résumé, pas des données brutes.")
        row = {"artifact_id": "A-" + uuid.uuid4().hex[:10].upper(), "kind": kind, "title": title[:300],
               "workspace_key": workspace_key, "visibility": visibility, "owner": owner, "nature": nature,
               "source_ref": source_ref[:300], "payload_json": body,
               "created_at": dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)}
        self.data.upsert(self.t, [row], keys=["artifact_id"])
        return {**row, "ref": f"art://{row['artifact_id']}"}

    def _visible(self, r: dict, user: str, keys: set[str] | None) -> bool:
        if (r.get("owner") or "").lower() == (user or "").lower():
            return True
        v = r.get("visibility")
        return v == "entreprise" or (v == "workspace" and (keys is None or r.get("workspace_key") in keys))

    def list(self, user: str, workspace_keys: Iterable[str] | None = None, kind: str = "") -> list[dict]:
        keys = set(workspace_keys) if workspace_keys is not None else None
        try:
            rows = self.data.query(f"SELECT * FROM {self.t} ORDER BY created_at DESC LIMIT 300").get("rows") or []
        except DataNotFound:
            return []
        return [{**r, "ref": f"art://{r['artifact_id']}"} for r in rows
                if self._visible(r, user, keys) and (not kind or r.get("kind") == kind)]

    def get(self, ref: str, user: str, workspace_keys: Iterable[str] | None = None) -> dict:
        aid = ref.replace("art://", "")
        rows = self.data.query(f"SELECT * FROM {self.t} WHERE artifact_id = :a", {"a": aid}).get("rows") or []
        if not rows:
            raise DataNotFound(f"Artefact introuvable : {ref}.")
        r = rows[0]
        if not self._visible(r, user, set(workspace_keys) if workspace_keys is not None else None):
            raise DataPermissionError("Artefact non partagé avec vous.")
        return {**r, "payload": json.loads(r.get("payload_json") or "{}"), "ref": f"art://{aid}"}
