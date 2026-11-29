"""Contrat IdentityProvider (V0.3, lot V3-02) : qui est l'identité courante, sans SDK.

L'identité reste fournie par l'hébergement (jeton de l'utilisateur ou compte de service de l'App) : ce Provider ne
crée jamais d'identité, il la décrit. L'e-mail fait foi s'il vient de la source de données (current_user()),
jamais d'un en-tête.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True)
class IdentityInfo:
    email: str
    display_name: str
    kind: str            # utilisateur | service


@runtime_checkable
class IdentityProvider(Protocol):
    def whoami(self) -> IdentityInfo: ...


class StaticIdentityProvider:
    """Identité fixe pour les tests hors ligne."""

    def __init__(self, email: str, display_name: str = "", kind: str = "utilisateur"):
        self.info = IdentityInfo(email, display_name or email, kind)

    def whoami(self) -> IdentityInfo:
        return self.info

    def health(self) -> bool:
        return True
