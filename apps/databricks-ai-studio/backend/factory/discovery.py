"""V1.1 I5b — Découverte des sources d'un Workspace avec les droits de l'utilisateur (réutilise transformation.discover).

Sources = noms complets catalogue.schéma.table, regroupés par schéma. Seules des statistiques agrégées sont lues
(profil du Transformation Center) : aucune ligne n'est copiée (Zero Data Ingestion). Une table illisible
(droits, absence) apparaît avec une erreur technique, distincte d'un constat métier.
"""
from __future__ import annotations

from typing import Callable

from backend import transformation as T


def user_discovery(list_tables: Callable, sql) -> Callable[[list[str]], dict]:
    """discover(sources) pour demos.build / generate_org, avec le lister et le SQL de l'utilisateur."""
    def discover(sources: list[str]) -> dict:
        groups: dict[tuple[str, str], list[str]] = {}
        for s in sources:
            parts = str(s).split(".")
            if len(parts) != 3:
                raise ValueError(f"Source invalide (catalogue.schéma.table attendu) : {s}")
            groups.setdefault((parts[0], parts[1]), []).append(parts[2])
        out = {"tables": [], "liens_probables": [], "constats": [], "selection": []}
        for (cat, sch), names in groups.items():
            d = T.discover(list_tables, sql, cat, sch, prefix=None, tables=names)
            found = {t["table"] for t in d.get("tables") or []}
            missing = [f"{cat}.{sch}.{n}" for n in names if f"{cat}.{sch}.{n}" not in found]
            out["tables"] += list(d.get("tables") or []) + [{"table": m, "erreur": "table introuvable ou non autorisée"}
                                                           for m in missing]
            for k in ("liens_probables", "constats"):
                out[k] += list(d.get(k) or [])
            out["selection"].append(d.get("selection"))
        return out
    return discover
