"""Secure Connections (V0.3, lot V3-01) : références de secrets, jamais de valeurs.

Une référence désigne OÙ lire un secret, au moment de l'appel et dans l'adaptateur seulement :
* ``env:NOM``          variable d'environnement (ressource secret de Databricks Apps, poste local) ;
* ``secret:scope/clé`` secret Databricks lu par un lecteur fourni par l'hébergement (couche 4).
Le Core, les profils Workspace et l'interface ne manipulent que ces références : aucune valeur n'est stockée,
journalisée ni affichée. Module sans SDK et sans réseau.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Callable, Optional

from backend.providers.errors import ProviderConfigError

_ENV = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
_PART = re.compile(r"^[A-Za-z0-9_.\-]{1,128}$")
# Motifs de valeurs de secret saisies par erreur à la place d'une référence (clés d'API, jetons).
_LOOKS_LIKE_VALUE = re.compile(r"^(sk-|dapi|ghp_|xox[abp]-|eyJ)|^[A-Za-z0-9+/=_\-]{40,}$")

SecretReader = Callable[[str, str], Optional[str]]   # (scope, clé) -> valeur, fourni par la couche 4


@dataclass(frozen=True)
class SecretRef:
    kind: str     # "env" | "secret"
    name: str     # NOM de variable, ou "scope/clé"

    def __post_init__(self) -> None:
        if self.kind == "env":
            if not _ENV.match(self.name or ""):
                raise ProviderConfigError(f"Nom de variable d'environnement invalide : {self.name!r}")
        elif self.kind == "secret":
            scope, _, key = (self.name or "").partition("/")
            if not (_PART.match(scope) and _PART.match(key)):
                raise ProviderConfigError("Référence de secret invalide : format attendu « secret:scope/clé ».")
        else:
            raise ProviderConfigError(f"Type de référence de secret inconnu : {self.kind!r} (env ou secret).")

    @classmethod
    def parse(cls, text: str) -> "SecretRef":
        raw = (text or "").strip()
        if _LOOKS_LIKE_VALUE.search(raw):
            raise ProviderConfigError("Une valeur de secret a été saisie : seule une référence est acceptée "
                                      "(env:NOM ou secret:scope/clé).")
        kind, sep, name = raw.partition(":")
        if not sep:
            raise ProviderConfigError("Référence de secret invalide : préfixe env: ou secret: attendu.")
        return cls(kind.strip().lower(), name.strip())

    def __str__(self) -> str:
        return f"{self.kind}:{self.name}"

    def __repr__(self) -> str:
        return f"SecretRef({self})"

    def is_configured(self, reader: SecretReader | None = None) -> bool:
        """Indique si la référence est résoluble, sans jamais renvoyer la valeur."""
        try:
            return bool(self.resolve(reader))
        except ProviderConfigError:
            return False

    def resolve(self, reader: SecretReader | None = None) -> str:
        """Valeur du secret, à n'utiliser que dans un adaptateur (couche 4), jamais stockée ni journalisée."""
        if self.kind == "env":
            value = os.environ.get(self.name, "")
        else:
            if reader is None:
                raise ProviderConfigError(f"Aucun lecteur de secrets disponible pour {self}.")
            scope, _, key = self.name.partition("/")
            try:
                value = reader(scope, key) or ""
            except Exception as e:     # le détail technique ne doit pas fuiter le secret
                raise ProviderConfigError(f"Secret {self} illisible ({type(e).__name__}).") from None
        if not value.strip():
            raise ProviderConfigError(f"Secret {self} absent ou vide.")
        return value


def redact(text: str, *values: str) -> str:
    """Masque les valeurs de secret éventuellement présentes dans un message d'erreur."""
    out = text or ""
    for v in values:
        if v and len(v) >= 4:
            out = out.replace(v, "***")
    return out
