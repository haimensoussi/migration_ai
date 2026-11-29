"""Couche 4 — IdentityProvider Databricks (V0.3, lot V3-02) : réutilise backend.security, sans nouvelle identité."""
from __future__ import annotations

from typing import Any

from backend.providers.identity import IdentityInfo


class DatabricksIdentityProvider:
    """current_user() lu auprès du warehouse ; nom affiché via l'API current-user (affichage seulement)."""

    def __init__(self, data: Any, workspace: Any, identity: str):
        self.data, self.workspace, self.identity = data, workspace, identity

    def whoami(self) -> IdentityInfo:
        email = self.data.current_user()
        name = ""
        if self.workspace is not None:
            from backend.security import user_display_name      # couche 4
            name = user_display_name(self.workspace)
        return IdentityInfo(email, name or email, "service" if self.identity == "app" else "utilisateur")

    def health(self) -> bool:
        return bool(self.data.current_user())
