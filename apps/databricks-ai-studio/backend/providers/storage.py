"""Contrat StorageProvider (V0.3, lot V3-04) : fichiers d'un espace autorisé, sans SDK.

Chemins absolus uniquement, sous une racine autorisée (ex. /Volumes/dataops_dev/ai_studio/), sans « .. » :
le Provider refuse tout accès hors de ce périmètre, en plus des droits de l'identité (Unity Catalog).
"""
from __future__ import annotations

import posixpath
import re
from typing import Protocol, Sequence, TypedDict, runtime_checkable

from backend.providers.errors import DataPermissionError, ProviderConfigError

_SAFE = re.compile(r"^/[A-Za-z0-9_\-./ ]+$")


class FileInfo(TypedDict):
    path: str
    name: str
    is_dir: bool
    size: int | None


@runtime_checkable
class StorageProvider(Protocol):
    def read(self, path: str) -> bytes: ...
    def write(self, path: str, data: bytes, overwrite: bool = False) -> None: ...
    def list(self, path: str) -> list[FileInfo]: ...
    def delete(self, path: str) -> None: ...
    def exists(self, path: str) -> bool: ...


def check_path(path: str, roots: Sequence[str]) -> str:
    """Chemin normalisé s'il est sous une racine autorisée ; sinon DataPermissionError."""
    raw = (path or "").strip()
    if not _SAFE.match(raw) or ".." in raw.split("/"):
        raise ProviderConfigError(f"Chemin de fichier invalide : {path!r}")
    norm = posixpath.normpath(raw)
    for root in roots:
        r = posixpath.normpath(root.rstrip("/"))
        if norm == r or norm.startswith(r + "/"):
            return norm
    raise DataPermissionError(f"Chemin hors du périmètre autorisé : {norm}")
