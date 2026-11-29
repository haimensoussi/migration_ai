"""Contrat DataProvider : accès aux données et métadonnées, indépendant de toute technologie.

Aucun type, objet ou paramètre propre à un SDK n'apparaît ici. Les formes échangées sont des dictionnaires et
des listes Python simples, identiques à ce que renvoie déjà backend.sql_client.SqlClient.query (compatibilité).

Conventions communes à toutes les implémentations :
* paramètres nommés ``:nom`` dans les requêtes, valeurs passées dans ``params`` (jamais concaténées) ;
* noms d'objets en trois parties ``catalogue.schéma.table`` ; un fournisseur à deux niveaux (PostgreSQL, Azure SQL)
  fait correspondre « catalogue » à sa base ou l'ignore, et le déclare dans ``capabilities`` ;
* les permissions du fournisseur s'appliquent à l'identité courante : le contrat ne les contourne jamais ;
* toute erreur est levée sous forme de backend.providers.errors.DataError (ou sous-classe).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Mapping, Protocol, Sequence, TypedDict, runtime_checkable

from backend.providers.errors import DataError


class QueryResult(TypedDict):
    columns: list[str]               # noms de colonnes, dans l'ordre
    rows: list[dict[str, Any]]       # une ligne = {colonne: valeur}
    truncated: bool                  # vrai si le fournisseur a limité le nombre de lignes
    types: dict[str, str | None]     # type logique par colonne (libellé du fournisseur, informatif)


class TableInfo(TypedDict, total=False):
    catalog: str
    schema: str
    name: str
    full_name: str
    table_type: str                  # TABLE, VIEW, ...
    comment: str | None
    columns: list["ColumnInfo"]      # R6 : list_tables(details=True) uniquement
    updated_at: str | None           # R6 : ISO 8601 UTC, details=True uniquement


class ColumnInfo(TypedDict, total=False):
    name: str
    type: str
    nullable: bool
    comment: str | None


@dataclass(frozen=True)
class DataCapabilities:
    """Ce que sait faire un fournisseur. Le Core consulte ces drapeaux au lieu de tester la technologie."""
    dialect: str                                  # ex. "databricks", "tsql", "postgresql", "memory"
    three_level_names: bool = True                # catalogue.schéma.table
    native_upsert: bool = False                   # MERGE natif (sinon émulation par le fournisseur)
    native_replace_where: bool = False            # remplacement partiel natif
    column_tags: bool = False                     # étiquettes de colonnes disponibles
    max_rows: int | None = None                   # limite de lignes imposée par le fournisseur
    extras: Mapping[str, Any] = field(default_factory=dict)


@runtime_checkable
class DataProvider(Protocol):
    """Accès aux données. Les écritures sont exécutées avec l'identité courante, jamais en contournant ses droits."""

    @property
    def capabilities(self) -> DataCapabilities: ...

    @property
    def dialect(self) -> Any:
        """R6 : backend.providers.dialect.SqlDialect du moteur (fragments d'expressions propres au moteur)."""
        ...

    # --- Requêtes ----------------------------------------------------------------------------------------------
    def query(self, statement: str, params: Mapping[str, Any] | None = None,
              row_limit: int | None = None) -> QueryResult:
        """Exécute une lecture et renvoie un QueryResult."""
        ...

    def execute(self, statement: str, params: Mapping[str, Any] | None = None) -> None:
        """Exécute une instruction sans résultat attendu (DDL, DML)."""
        ...

    # --- Métadonnées -------------------------------------------------------------------------------------------
    def list_catalogs(self) -> list[str]: ...

    def list_schemas(self, catalog: str) -> list[str]: ...

    def list_tables(self, catalog: str, schema: str, details: bool = False) -> list[TableInfo]:
        """Tables du schéma ; details=True ajoute comment, columns et updated_at (découverte, R6)."""
        ...

    def describe_table(self, full_name: str) -> list[ColumnInfo]: ...

    def column_tags(self, full_name: str) -> dict[str, dict[str, str]]:
        """{colonne: {étiquette: valeur}} ; lève CapabilityNotSupported si capabilities.column_tags est faux."""
        ...

    # --- Écritures portables (remplacent MERGE INTO et REPLACE WHERE dans le Core) ------------------------------
    def upsert(self, table: str, rows: Sequence[Mapping[str, Any]], keys: Sequence[str],
               update_columns: Sequence[str] | None = None) -> int:
        """Insère ou met à jour ``rows`` selon ``keys`` ; renvoie le nombre de lignes traitées.

        ``update_columns`` = colonnes mises à jour si la clé existe (défaut : toutes sauf les clés).
        """
        ...

    def replace_where(self, table: str, match: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> int:
        """Remplace atomiquement les lignes vérifiant ``match`` (égalités colonne = valeur) par ``rows``.

        Le prédicat est structuré (pas de SQL libre) : il reste portable et ne permet pas d'injection.
        """
        ...

    # --- Divers -------------------------------------------------------------------------------------------------
    def qualify(self, *parts: str) -> str:
        """Nom d'objet échappé selon le dialecte (ex. `cat`.`sch`.`tab` ou [sch].[tab])."""
        ...

    def current_user(self) -> str | None:
        """Identité vue par le fournisseur de données (pour audit), None si inconnue."""
        ...


# --- Aides pures, partagées par les implémentations et les tests de contrat ---------------------------------------
_IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_\-]{0,254}$")


def check_identifier(name: str) -> str:
    """Valide une partie de nom d'objet (catalogue, schéma, table, colonne) ; lève DataError sinon."""
    if not isinstance(name, str) or not _IDENT.match(name):
        raise DataError(f"Nom d'objet invalide : {name!r}")
    return name


def split_full_name(full_name: str, levels: int = 3) -> list[str]:
    """Découpe et valide ``catalogue.schéma.table`` (ou ``schéma.table`` si levels=2)."""
    parts = (full_name or "").split(".")
    if len(parts) != levels:
        raise DataError(f"Nom attendu en {levels} parties : {full_name!r}")
    return [check_identifier(p) for p in parts]


def check_query_result(result: Any) -> QueryResult:
    """Vérifie qu'un résultat respecte la forme QueryResult (utilisé par les tests de contrat)."""
    if not isinstance(result, dict):
        raise DataError("QueryResult doit être un dictionnaire.")
    missing = {"columns", "rows", "truncated", "types"} - set(result)
    if missing:
        raise DataError(f"QueryResult incomplet : {sorted(missing)}")
    cols = result["columns"]
    if not isinstance(cols, list) or not all(isinstance(c, str) for c in cols):
        raise DataError("columns doit être une liste de noms.")
    if not isinstance(result["rows"], list) or not all(isinstance(r, dict) for r in result["rows"]):
        raise DataError("rows doit être une liste de dictionnaires.")
    for r in result["rows"]:
        if set(r) - set(cols):
            raise DataError("Une ligne contient une colonne absente de columns.")
    if not isinstance(result["truncated"], bool):
        raise DataError("truncated doit être un booléen.")
    if not isinstance(result["types"], dict):
        raise DataError("types doit être un dictionnaire.")
    return result  # type: ignore[return-value]
