"""Couche 4 — StorageProvider sur les Volumes Unity Catalog (API Files), identité de la session (V3-04)."""
from __future__ import annotations

import io
from typing import Any, Sequence

from backend.providers.errors import DataError, DataNotFound, DataPermissionError, ProviderConfigError
from backend.providers.storage import FileInfo, check_path


def _translate(e: Exception, path: str) -> Exception:
    name, text = type(e).__name__, str(e)
    if name in ("NotFound", "ResourceDoesNotExist") or "NOT_FOUND" in text or "404" in text:
        return DataNotFound(f"Fichier introuvable : {path}")
    if name in ("PermissionDenied", "Unauthenticated") or "PERMISSION_DENIED" in text or "403" in text:
        return DataPermissionError(f"Accès refusé à {path} pour l'identité courante.")
    return DataError(f"Opération fichier en échec sur {path} ({name}).")


class DatabricksVolumeStorage:
    def __init__(self, files_api: Any, roots: Sequence[str]):
        self.files, self.roots = files_api, tuple(roots)

    def read(self, path: str) -> bytes:
        p = check_path(path, self.roots)
        try:
            return self.files.download(p).contents.read()
        except Exception as e:
            raise _translate(e, p) from None

    def write(self, path: str, data: bytes, overwrite: bool = False) -> None:
        p = check_path(path, self.roots)
        try:
            self.files.upload(p, io.BytesIO(data), overwrite=overwrite)
        except Exception as e:
            raise _translate(e, p) from None

    def list(self, path: str) -> list[FileInfo]:
        p = check_path(path, self.roots)
        try:
            return [{"path": f.path, "name": f.name, "is_dir": bool(f.is_directory), "size": f.file_size}
                    for f in self.files.list_directory_contents(p)]
        except Exception as e:
            raise _translate(e, p) from None

    def delete(self, path: str) -> None:
        p = check_path(path, self.roots)
        try:
            self.files.delete(p)
        except Exception as e:
            raise _translate(e, p) from None

    def exists(self, path: str) -> bool:
        p = check_path(path, self.roots)
        try:
            self.files.get_metadata(p)
            return True
        except Exception as e:
            err = _translate(e, p)
            if isinstance(err, DataNotFound):
                return False
            raise err from None

    def health(self) -> bool:
        """Liste la première racine. Recette RR-05 (29/11/2026) : l'API Files refuse (BadRequest) de lister un
        chemin de schéma ; une racine doit désigner un Volume (/Volumes/catalogue/schéma/volume/)."""
        for r in self.roots[:1]:
            if len([x for x in r.split("/") if x]) < 4:
                raise ProviderConfigError(f"Racine de stockage trop large : {r} (Volume attendu : "
                                          "/Volumes/catalogue/schéma/volume/).")
        return all(isinstance(self.list(r), list) for r in self.roots[:1])
