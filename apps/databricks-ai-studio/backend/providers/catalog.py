"""Couche 3 — R8 : capacités de catalogue OPTIONNELLES d'un fournisseur de données (vérifications, connexions,
fonctions, plan d'exécution, appel HTTP gouverné).

Le Core ne construit plus aucune instruction propre à un moteur (DESCRIBE, EXPLAIN, SHOW CONNECTIONS,
http_request) : il demande la capacité au fournisseur via ``catalog_ops(provider)``. Un fournisseur qui ne la
possède pas renvoie ``None`` ; l'appelant le signale explicitement (aucun repli silencieux).
Aucun SDK importé ici.
"""
from __future__ import annotations

from typing import Any, Mapping, Protocol, TypedDict, runtime_checkable


class HttpRequest(TypedDict):
    """Appel sortant via une connexion gouvernée (identifiants dans la connexion, jamais dans la requête)."""
    connection: str
    method: str
    path: str
    json: str | None             # corps JSON déjà sérialisé
    headers: str                 # objet JSON {nom: valeur}
    params: str                  # objet JSON {nom: valeur}


@runtime_checkable
class CatalogOps(Protocol):
    def catalog_kinds(self) -> dict[str, str]:
        """Catalogues visibles -> nature lisible ("", "fédéré : conn", "Delta Sharing", "système")."""
        ...

    def check_table(self, full_name: str) -> None:
        """Lève une erreur si la table est inaccessible avec l'identité courante."""
        ...

    def table_details(self, full_name: str) -> dict:
        """{"columns": [{name, type, comment}], "details": {Owner, Type, Comment, ...}}."""
        ...

    def explain(self, statement: str, params: Mapping[str, Any] | None = None) -> str:
        """Texte du plan ; lève une erreur si l'instruction ne compile pas."""
        ...

    def list_connections(self) -> list[dict]:
        """[{name, type}] visibles avec l'identité courante."""
        ...

    def check_connection(self, name: str) -> None: ...

    def check_function(self, name: str) -> None: ...

    def http_request(self, request: HttpRequest) -> dict:
        """{"status_code": int, "text": str}."""
        ...

    def explain_http(self, request: HttpRequest) -> str: ...


def catalog_ops(provider: Any) -> CatalogOps | None:
    """Capacités de catalogue déclarées par le fournisseur, ou None (R9 : plus de repli sur un client SQL brut)."""
    ops = getattr(provider, "catalog", None) if provider is not None else None
    return ops if isinstance(ops, CatalogOps) else None
