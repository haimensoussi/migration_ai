from __future__ import annotations

import re

from backend.tool_registry import ToolContext, ToolError, ToolPermissionError

_IDENT = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_\-]*$")


def split_name(full: str, parts: int) -> list[str]:
    items = [p.strip().strip("`") for p in (full or "").split(".")]
    if len(items) != parts or not all(_IDENT.match(p) for p in items):
        attendu = "catalog.schema.table" if parts == 3 else "catalog.schema"
        raise ToolError(f"Nom invalide « {full} » : format attendu {attendu}.")
    return items


def quote(items: list[str]) -> str:
    return ".".join(f"`{p}`" for p in items)


def reader(ctx: ToolContext):
    """R4 — canal de LECTURE des outils : DataProvider de l'utilisateur (ctx.data).

    Jamais le compte de service (app_data). R9 : plus aucun repli sur l'ancien alias SQL (décision D4 close).
    """
    return ctx.data


def writer(ctx: ToolContext):
    """R5 — canal d'ÉCRITURE sous l'identité de l'UTILISATEUR (mémoire EIA : constats, missions, décisions).

    Même canal que reader() : les droits MODIFY de l'utilisateur s'appliquent, comme avant R5. Les écritures de
    configuration de la plateforme (agents, équipes, contrats, publication, journal) passent par le compte de
    service via state.repository() et ne transitent jamais ici.
    """
    return reader(ctx)


def table_lister(ctx: ToolContext):
    """Liste détaillée des tables (nom, commentaire, colonnes, date de mise à jour) pour la découverte.

    R6 : contrat DataProvider.list_tables(details=True), identité de l'utilisateur ; l'API Unity Catalog n'est plus
    appelée que dans la couche 4 (DatabricksDataProvider).
    """
    from backend.transformation import provider_lister
    return provider_lister(reader(ctx))


def tag_reader(ctx: ToolContext):
    """R6 : étiquettes de colonnes via DataProvider.column_tags (identité de l'utilisateur)."""
    from backend.transformation import provider_tags
    return provider_tags(reader(ctx))


def check_allowed(ctx: ToolContext, full: str) -> None:
    """Restreint aux tables de connaissance de l'agent lorsqu'une liste est définie."""
    if ctx.allowed_tables and full.lower() not in {t.lower() for t in ctx.allowed_tables}:
        raise ToolPermissionError(f"La table {full} ne fait pas partie des connaissances autorisées pour cet agent.")
