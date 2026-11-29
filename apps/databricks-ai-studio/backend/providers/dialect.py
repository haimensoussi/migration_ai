"""Couche 3 — dialecte SQL (R6) : fragments d'expressions qui diffèrent selon le moteur.

Le Core compose ses requêtes avec ces fragments au lieu d'écrire des fonctions propres à un moteur
(count_if, to_date, make_interval, date_sub, approx_count_distinct, GROUP BY ALL, QUALIFY...).
Chaque DataProvider expose son dialecte (propriété ``dialect``). Aucun SDK, aucune connexion.

Règle de sécurité : les fragments ne reçoivent que des expressions construites par le Core (colonnes validées,
marqueurs :param) ou des entiers ; jamais de valeur saisie par un utilisateur.
"""
from __future__ import annotations

import re
from typing import Any, Protocol, runtime_checkable

_PARAM = re.compile(r"^:[A-Za-z_][A-Za-z0-9_]*$")


@runtime_checkable
class SqlDialect(Protocol):
    name: str

    def quote(self, *parts: str) -> str: ...

    def date_of(self, expr: str) -> str:
        """Date (sans heure) d'un horodatage."""
        ...

    def count_if(self, condition: str) -> str: ...

    def approx_distinct(self, expr: str) -> str: ...

    def as_text(self, expr: str) -> str: ...

    def since_days(self, days: Any) -> str:
        """Horodatage « maintenant moins N jours » ; ``days`` = entier ou marqueur :param."""
        ...

    def days_ago_date(self, days: int) -> str:
        """Date du jour moins N jours."""
        ...

    def month_start(self) -> str:
        """R8 : début du mois courant (horodatage)."""
        ...


def _days(days: Any) -> str:
    if isinstance(days, bool):
        raise ValueError("nombre de jours invalide")
    if isinstance(days, int):
        if not 0 <= days <= 36600:
            raise ValueError("nombre de jours hors bornes")
        return str(days)
    if isinstance(days, str) and _PARAM.match(days):
        return days
    raise ValueError("nombre de jours : entier ou marqueur :param attendu")


class DatabricksDialect:
    """Databricks SQL (Spark)."""
    name = "databricks"

    def quote(self, *parts: str) -> str:
        return ".".join("`" + str(p).replace("`", "``") + "`" for p in parts)

    def date_of(self, expr: str) -> str:
        return f"to_date({expr})"

    def count_if(self, condition: str) -> str:
        return f"count_if({condition})"

    def approx_distinct(self, expr: str) -> str:
        return f"approx_count_distinct({expr})"

    def as_text(self, expr: str) -> str:
        return f"CAST({expr} AS STRING)"

    def since_days(self, days: Any) -> str:
        return f"current_timestamp() - make_interval(0, 0, 0, {_days(days)})"

    def days_ago_date(self, days: int) -> str:
        return f"date_sub(current_date(), {_days(int(days))})"

    def month_start(self) -> str:
        return "date_trunc('MONTH', current_timestamp())"


class AnsiDialect:
    """SQL standard (référence des tests d'indépendance ; aucun fournisseur externe n'est livré en V0.1)."""
    name = "ansi"

    def quote(self, *parts: str) -> str:
        return ".".join('"' + str(p).replace('"', '""') + '"' for p in parts)

    def date_of(self, expr: str) -> str:
        return f"CAST({expr} AS DATE)"

    def count_if(self, condition: str) -> str:
        return f"SUM(CASE WHEN {condition} THEN 1 ELSE 0 END)"

    def approx_distinct(self, expr: str) -> str:
        return f"COUNT(DISTINCT {expr})"

    def as_text(self, expr: str) -> str:
        return f"CAST({expr} AS VARCHAR(4000))"

    def since_days(self, days: Any) -> str:
        return f"CURRENT_TIMESTAMP - ({_days(days)} * INTERVAL '1' DAY)"

    def days_ago_date(self, days: int) -> str:
        return f"CURRENT_DATE - ({_days(int(days))} * INTERVAL '1' DAY)"

    def month_start(self) -> str:
        return "DATE_TRUNC('month', CURRENT_TIMESTAMP)"


DATABRICKS = DatabricksDialect()


def dialect_of(provider: Any) -> SqlDialect:
    """Dialecte déclaré par le fournisseur (contrat DataProvider). R9 : plus de repli implicite sur Databricks."""
    d = getattr(provider, "dialect", None)
    if not isinstance(d, SqlDialect):
        raise TypeError(f"Fournisseur sans dialecte SQL déclaré : {type(provider).__name__}")
    return d
