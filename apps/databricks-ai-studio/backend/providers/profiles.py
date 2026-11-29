"""Workspace Provider Profile (V0.3, lot V3-01) : choix des Providers et des modèles par Workspace.

Le profil ne contient que des NOMS de Providers, des références de modèles (« fournisseur:modèle ») et des
références de secrets : jamais de valeur secrète. Il est stocké via DataProvider (table provider_profiles) et
n'est modifiable que par un administrateur. Un Provider prévu, inconnu ou non validé est refusé.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from typing import Any, Mapping

from backend.providers import factory as F
from backend.providers.data import DataProvider
from backend.providers.errors import DataNotFound, DataPermissionError, ProviderConfigError
from backend.providers.secrets import SecretRef

TABLE = "provider_profiles"
MODEL_FAMILIES = ("llm", "embedding")


@dataclass(frozen=True)
class WorkspaceProviderProfile:
    workspace_id: str
    providers: Mapping[str, str] = field(default_factory=dict)   # famille -> nom du Provider
    models: Mapping[str, str] = field(default_factory=dict)      # llm | embedding -> "fournisseur:modèle"
    secrets: Mapping[str, str] = field(default_factory=dict)     # connexion -> "env:NOM" | "secret:scope/clé"
    updated_by: str = ""
    updated_at: str = ""

    def validate(self) -> "WorkspaceProviderProfile":
        if not (self.workspace_id or "").strip():
            raise ProviderConfigError("Profil sans identifiant de Workspace.")
        for family, name in self.providers.items():
            if family not in F.FAMILIES:
                raise ProviderConfigError(f"Famille de Provider inconnue : {family!r}")
            F.require_activable(family, name)
        for family, ref in self.models.items():
            if family not in MODEL_FAMILIES:
                raise ProviderConfigError(f"Choix de modèle non pris en charge pour {family!r}")
            from backend.providers.resolver import parse_model_ref   # import local : pas de cycle
            provider, _ = parse_model_ref(ref)
            F.require_activable(family, provider)
        for _, ref in self.secrets.items():
            SecretRef.parse(ref)
        return self

    def to_row(self) -> dict[str, Any]:
        return {"workspace_id": self.workspace_id,
                "providers_json": json.dumps(dict(self.providers), sort_keys=True),
                "models_json": json.dumps(dict(self.models), sort_keys=True),
                "secrets_json": json.dumps(dict(self.secrets), sort_keys=True),
                "updated_by": self.updated_by, "updated_at": self.updated_at}

    @classmethod
    def from_row(cls, row: Mapping[str, Any]) -> "WorkspaceProviderProfile":
        def load(k: str) -> dict:
            try:
                v = json.loads(row.get(k) or "{}")
                return v if isinstance(v, dict) else {}
            except (TypeError, ValueError):
                return {}
        return cls(str(row.get("workspace_id") or ""), load("providers_json"), load("models_json"),
                   load("secrets_json"), str(row.get("updated_by") or ""), str(row.get("updated_at") or ""))


class ProfileStore:
    """Lecture et écriture des profils via DataProvider (identité du compte de service de l'App)."""

    def __init__(self, data: DataProvider, full_name: str):
        self.data, self.table = data, full_name

    def get(self, workspace_id: str) -> WorkspaceProviderProfile | None:
        """Profil du Workspace, ou None (table absente ou aucun profil : la configuration globale s'applique)."""
        try:
            r = self.data.query(f"SELECT * FROM {self.table} WHERE workspace_id = :w", {"w": workspace_id},
                                row_limit=1)
        except DataNotFound:
            return None
        rows = r.get("rows") or []
        return WorkspaceProviderProfile.from_row(rows[0]) if rows else None

    def save(self, profile: WorkspaceProviderProfile, *, actor: str, is_admin: bool) -> WorkspaceProviderProfile:
        if not is_admin:
            raise DataPermissionError("Seul un administrateur peut modifier les Providers d'un Workspace.")
        now = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
        p = WorkspaceProviderProfile(profile.workspace_id, dict(profile.providers), dict(profile.models),
                                     dict(profile.secrets), actor, now.isoformat()).validate()
        row = {**p.to_row(), "updated_at": now.replace(tzinfo=None)}
        self.data.upsert(self.table, [row], keys=["workspace_id"])
        return p
