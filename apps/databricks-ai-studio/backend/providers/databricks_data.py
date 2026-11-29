"""Couche 4 — DatabricksDataProvider : implémentation Databricks (SQL Warehouse, Unity Catalog, Delta) du contrat
DataProvider.

Réutilise tel quel backend.sql_client.SqlClient (Statement Execution API) : aucune nouvelle connexion, aucun
nouveau service.

Règles :
* Identité : le fournisseur reçoit le SqlClient déjà construit avec le jeton de l'utilisateur (backend.security) ;
  il n'en crée jamais et ne se replie jamais sur le service principal. Les droits Unity Catalog de l'utilisateur
  s'appliquent donc à chaque instruction.
* Erreurs : toute exception est traduite en DataError / DataPermissionError / DataNotFound / DataTimeout.
* Atomicité : upsert = une seule instruction MERGE ; replace_where = une seule instruction INSERT ... REPLACE WHERE
  (ou DELETE si aucune ligne) ; Delta garantit le tout-ou-rien. Au-delà de MAX_WRITE_ROWS, refus explicite plutôt
  qu'un découpage non atomique.
* Sécurité : noms d'objets validés (check_identifier), valeurs toujours passées en paramètres ; les lignes écrites
  sont transmises en un seul paramètre JSON typé d'après le schéma réel de la table (from_json).
"""
from __future__ import annotations

import datetime as dt
import decimal
import json
import re
from typing import Any, Mapping, Sequence

from backend.providers.data import (ColumnInfo, DataCapabilities, QueryResult, TableInfo, check_identifier,
                                    split_full_name)
from backend.providers.dialect import DATABRICKS
from backend.providers.errors import DataError, DataNotFound, DataPermissionError, DataTimeout

MAX_WRITE_ROWS = 5000
_PERM = re.compile(r"PERMISSION_DENIED|INSUFFICIENT_PERMISSIONS|INSUFFICIENT_PRIVILEGES|does not have [A-Z_ ]*"
                   r"(privilege|permission)|not authorized|Unauthorized", re.I)
_NOTFOUND = re.compile(r"TABLE_OR_VIEW_NOT_FOUND|SCHEMA_NOT_FOUND|CATALOG_NOT_FOUND|NO_SUCH_CATALOG|"
                       r"UNRESOLVED_COLUMN|RESOURCE_DOES_NOT_EXIST|cannot be found", re.I)
_SDK_PERM = {"PermissionDenied", "Unauthenticated", "Forbidden"}
_SDK_NOTFOUND = {"NotFound", "ResourceDoesNotExist"}
_OPS = {"=": "=", "!=": "<>", "<>": "<>", ">": ">", ">=": ">=", "<": "<", "<=": "<=", "in": "IN"}


# O1 (R5) : les messages Delta / Spark peuvent recopier des valeurs de lignes (contraintes CHECK, analyse JSON,
# conversions). Elles sont masquées avant de quitter le fournisseur, donc avant toute journalisation.
_VALUES = ((re.compile(r"(with values:).*", re.S), r"\1 [valeurs masquées]"),
           (re.compile(r"(record parsing:).*?(?=Parse Mode|$)", re.S), r"\1 [valeurs masquées]. "),
           (re.compile(r"(The value )'(?:[^'\\]|\\.|'')*'"), r"\1'[valeur masquée]'"))


def redact(msg: str) -> str:
    """Message d'erreur sans les valeurs de données recopiées par le moteur."""
    for pattern, repl in _VALUES:
        msg = pattern.sub(repl, msg)
    return msg


def classify_error(e: BaseException) -> DataError:
    """Traduit une exception Databricks (SqlError, erreur du SDK, réseau) en erreur normalisée, valeurs masquées."""
    name, raw = type(e).__name__, str(e) or type(e).__name__
    msg = redact(raw)
    if isinstance(e, (DataPermissionError, DataNotFound, DataTimeout)):
        return e if msg == raw else type(e)(msg)
    if name in _SDK_PERM or _PERM.search(msg):
        return DataPermissionError(msg)
    if name in _SDK_NOTFOUND or _NOTFOUND.search(msg):
        return DataNotFound(msg)
    if "timeout" in name.lower() or "timed out" in msg.lower():
        return DataTimeout(msg)
    return e if (type(e) is DataError and msg == raw) else DataError(msg)


def _cause(ne: BaseException, e: BaseException) -> BaseException | None:
    """Chaîne d'origine conservée sauf si elle contient des valeurs masquées (O1)."""
    return None if str(ne) != (str(e) or type(e).__name__) else e


def _json_default(v: Any) -> Any:
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return str(v)
    raise DataError(f"Type de valeur non transmissible : {type(v).__name__}")


def _q(name: str) -> str:
    return f"`{check_identifier(name)}`"


class DatabricksDataProvider:
    """DataProvider sur SQL Warehouse Databricks ; ``sql`` = SqlClient de l'utilisateur courant."""

    def __init__(self, sql: Any, user: str | None = None):
        if sql is None:
            raise DataError("DatabricksDataProvider : client SQL absent.")
        self._sql, self._user, self._types_cache = sql, user, {}
        self._caps = DataCapabilities(dialect="databricks", three_level_names=True, native_upsert=True,
                                      native_replace_where=True, column_tags=True, max_rows=None,
                                      extras={"engine": "delta", "atomic_writes": True,
                                              "max_write_rows": MAX_WRITE_ROWS})

    @property
    def capabilities(self) -> DataCapabilities:
        return self._caps

    @property
    def dialect(self):
        return DATABRICKS

    @property
    def catalog(self):
        """R8 : capacités Unity Catalog (CatalogOps) sur ce fournisseur : même identité, erreurs normalisées."""
        from backend.providers.databricks_catalog import DatabricksCatalogOps
        return DatabricksCatalogOps(self)

    # --- Requêtes ----------------------------------------------------------------------------------------------
    def query(self, statement: str, params: Mapping[str, Any] | None = None,
              row_limit: int | None = None) -> QueryResult:
        try:
            return self._sql.query(statement, dict(params) if params else None, row_limit)
        except Exception as e:  # noqa: BLE001 - frontière du fournisseur
            ne = classify_error(e)
            if ne is e:
                raise
            raise ne from _cause(ne, e)

    def execute(self, statement: str, params: Mapping[str, Any] | None = None) -> None:
        try:
            self._sql.execute(statement, dict(params) if params else None)
        except Exception as e:  # noqa: BLE001
            ne = classify_error(e)
            if ne is e:
                raise
            raise ne from _cause(ne, e)

    # --- Métadonnées (droits Unity Catalog de l'utilisateur appliqués) -------------------------------------------
    def list_catalogs(self) -> list[str]:
        rows = self.query("SHOW CATALOGS")["rows"]
        return [r.get("catalog") or next(iter(r.values())) for r in rows]

    def list_schemas(self, catalog: str) -> list[str]:
        rows = self.query(f"SHOW SCHEMAS IN {_q(catalog)}")["rows"]
        return [r.get("databaseName") or r.get("namespace") or next(iter(r.values())) for r in rows]

    def list_tables(self, catalog: str, schema: str, details: bool = False) -> list[TableInfo]:
        if details:
            return self._table_details(catalog, schema)
        rows = self.query(f"SHOW TABLES IN {self.qualify(catalog, schema)}", row_limit=10000)["rows"]
        out: list[TableInfo] = []
        for r in rows:
            if str(r.get("isTemporary")).lower() == "true":
                continue
            out.append({"catalog": catalog, "schema": schema, "name": r["tableName"],
                        "full_name": f"{catalog}.{schema}.{r['tableName']}"})
        return out

    def _table_details(self, catalog: str, schema: str) -> list[TableInfo]:
        """R6 : métadonnées détaillées via l'API Unity Catalog du client de l'identité courante (couche 4 seulement).

        Repli portable si le client n'expose pas l'API : SHOW TABLES + DESCRIBE (sans commentaire ni date)."""
        w = getattr(self._sql, "w", None)
        if w is None or not hasattr(w, "tables"):
            return [{**t, "comment": None, "updated_at": None, "columns": self.describe_table(t["full_name"])}
                    for t in self.list_tables(catalog, schema)]
        try:
            items = list(w.tables.list(catalog_name=check_identifier(catalog), schema_name=check_identifier(schema)))
        except Exception as e:  # noqa: BLE001 - frontière du fournisseur
            ne = classify_error(e)
            raise ne from _cause(ne, e)
        out: list[TableInfo] = []
        for t in items:
            upd = getattr(t, "updated_at", None)
            ttype = getattr(t, "table_type", None)
            out.append({"catalog": catalog, "schema": schema, "name": t.name,
                        "full_name": t.full_name or f"{catalog}.{schema}.{t.name}",
                        "table_type": getattr(ttype, "value", ttype) or "", "comment": getattr(t, "comment", None),
                        "updated_at": dt.datetime.fromtimestamp(upd / 1000, dt.timezone.utc).isoformat(
                            timespec="seconds") if upd else None,
                        "columns": [{"name": c.name, "type": getattr(c, "type_text", "") or "",
                                     "comment": getattr(c, "comment", None)} for c in (t.columns or [])]})
        return out

    def describe_table(self, full_name: str) -> list[ColumnInfo]:
        rows = self.query(f"DESCRIBE TABLE {self.qualify(*split_full_name(full_name))}", row_limit=2000)["rows"]
        cols: list[ColumnInfo] = []
        for r in rows:
            name = (r.get("col_name") or "").strip()
            if not name or name.startswith("#"):
                break   # fin de la liste des colonnes (partitions / détails)
            cols.append({"name": name, "type": r.get("data_type") or "", "comment": r.get("comment")})
        return cols

    def column_tags(self, full_name: str) -> dict[str, dict[str, str]]:
        cat, sch, tab = split_full_name(full_name)
        rows = self.query(f"SELECT column_name, tag_name, tag_value FROM {_q(cat)}.information_schema.column_tags "
                          "WHERE schema_name = :s AND table_name = :t", {"s": sch.lower(), "t": tab.lower()})["rows"]
        out: dict[str, dict[str, str]] = {}
        for r in rows:
            out.setdefault(r["column_name"], {})[r["tag_name"]] = r.get("tag_value") or ""
        return out

    # --- Écritures atomiques --------------------------------------------------------------------------------------
    def upsert(self, table: str, rows: Sequence[Mapping[str, Any]], keys: Sequence[str],
               update_columns: Sequence[str] | None = None) -> int:
        rows, keys = list(rows), list(keys)
        if not rows:
            return 0
        if not keys:
            raise DataError("upsert : au moins une colonne clé est requise.")
        cols = self._columns_of(rows)
        missing = [k for k in keys if k not in cols]
        if missing:
            raise DataError(f"upsert : clés absentes des lignes : {missing}")
        seen = set()
        for r in rows:
            k = tuple(r[c] for c in keys)
            if any(v is None for v in k):
                raise DataError("upsert : valeur de clé nulle.")
            if k in seen:
                raise DataError(f"upsert : clé en double dans le lot : {k}")
            seen.add(k)
        upd = [c for c in cols if c not in keys] if update_columns is None else list(update_columns)
        bad = [c for c in upd if c not in cols or c in keys]
        if bad:
            raise DataError(f"upsert : colonnes de mise à jour invalides : {bad}")
        tq = self.qualify(*split_full_name(table))
        src, params = self._source(table, rows, cols)
        stmt = (f"MERGE INTO {tq} AS t USING ({src}) AS s ON "
                + " AND ".join(f"t.{_q(k)} = s.{_q(k)}" for k in keys)
                + (" WHEN MATCHED THEN UPDATE SET " + ", ".join(f"t.{_q(c)} = s.{_q(c)}" for c in upd) if upd else "")
                + f" WHEN NOT MATCHED THEN INSERT ({', '.join(_q(c) for c in cols)}) "
                  f"VALUES ({', '.join('s.' + _q(c) for c in cols)})")
        self.execute(stmt, params)
        return len(rows)

    def replace_where(self, table: str, match: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> int:
        """``match`` : {colonne: valeur} (égalité) ou {colonne: (opérateur, valeur)} avec =, !=, >, >=, <, <=, in."""
        rows = list(rows)
        if not match:
            raise DataError("replace_where : prédicat vide interdit (remplacerait toute la table).")
        types = self._types(table)
        pred, params = self._predicate(match, types)
        for r in rows:
            self._check_row_matches(r, match)
        tq = self.qualify(*split_full_name(table))
        if not rows:
            self.execute(f"DELETE FROM {tq} WHERE {pred}", params)
            return 0
        all_cols = list(types)
        unknown = [c for c in self._columns_of(rows) if c not in types]
        if unknown:
            raise DataNotFound(f"replace_where : colonnes inconnues dans {table} : {unknown}")
        src, p2 = self._source(table, rows, all_cols)
        self.execute(f"INSERT INTO {tq} REPLACE WHERE {pred} {src}", {**params, **p2})
        return len(rows)

    # --- Divers -------------------------------------------------------------------------------------------------
    def qualify(self, *parts: str) -> str:
        if not parts:
            raise DataError("qualify : nom vide.")
        return ".".join(_q(p) for p in parts)

    def current_user(self) -> str | None:
        if self._user is None:
            rows = self.query("SELECT current_user() AS u")["rows"]
            self._user = rows[0]["u"] if rows else None
        return self._user

    # --- Interne ------------------------------------------------------------------------------------------------
    def _types(self, table: str) -> dict[str, str]:
        key = table.lower()
        if key not in self._types_cache:
            cols = self.describe_table(table)
            if not cols:
                raise DataNotFound(f"Table sans colonnes ou introuvable : {table}")
            for c in cols:   # les types sont réinjectés dans le SQL (CAST, from_json) : forme stricte exigée
                if not re.fullmatch(r"[A-Za-z0-9_<>,:() `]+", c["type"] or ""):
                    raise DataError(f"Type de colonne inattendu : {c['type']!r}")
            self._types_cache[key] = {c["name"]: c["type"] for c in cols}
        return self._types_cache[key]

    @staticmethod
    def _columns_of(rows: list[Mapping[str, Any]]) -> list[str]:
        if len(rows) > MAX_WRITE_ROWS:
            raise DataError(f"Écriture refusée : {len(rows)} lignes > {MAX_WRITE_ROWS} (atomicité non garantie).")
        cols = list(rows[0])
        for r in rows:
            if set(r) != set(cols):
                raise DataError("Toutes les lignes doivent avoir les mêmes colonnes.")
        for c in cols:
            check_identifier(c)
        return cols

    def _source(self, table: str, rows: list[Mapping[str, Any]], cols: list[str]) -> tuple[str, dict]:
        """SELECT des lignes à écrire : un seul paramètre JSON, typé d'après le schéma réel de la table."""
        types = self._types(table)
        unknown = [c for c in cols if c not in types]
        if unknown:
            raise DataNotFound(f"Colonnes inconnues dans {table} : {unknown}")
        given = [c for c in cols if c in rows[0]]
        schema = "ARRAY<STRUCT<" + ", ".join(f"{_q(c)}: {types[c]}" for c in given) + ">>"
        payload = json.dumps([{c: r[c] for c in given} for r in rows], default=_json_default, ensure_ascii=False)
        select = ", ".join(_q(c) if c in given else f"CAST(NULL AS {types[c]}) AS {_q(c)}" for c in cols)
        # FAILFAST : une valeur incompatible avec le type de colonne fait échouer toute l'instruction (jamais de NULL
        # silencieux) ; l'écriture reste tout-ou-rien.
        return (f"SELECT {select} FROM (SELECT inline(from_json(:dp_rows, '{schema}', map('mode', 'FAILFAST'))))",
                {"dp_rows": payload})

    @staticmethod
    def _predicate(match: Mapping[str, Any], types: Mapping[str, str]) -> tuple[str, dict]:
        parts, params = [], {}
        for i, (col, cond) in enumerate(match.items()):
            if col not in types:
                raise DataNotFound(f"Colonne de prédicat inconnue : {col}")
            op, val = cond if isinstance(cond, tuple) and len(cond) == 2 and isinstance(cond[0], str) else ("=", cond)
            op = op.lower()
            if op not in _OPS:
                raise DataError(f"Opérateur non autorisé : {op!r}")
            c, t = _q(col), types[col]
            if op == "in":
                vals = list(val or [])
                if not vals:
                    raise DataError("Opérateur in : liste vide.")
                names = [f"dp_m{i}_{j}" for j in range(len(vals))]
                params.update(zip(names, (_param_value(v) for v in vals)))
                parts.append(f"{c} IN ({', '.join(f'CAST(:{n} AS {t})' for n in names)})")
            elif val is None:
                if op not in ("=", "!=", "<>"):
                    raise DataError("Comparaison à NULL : seuls = et != sont permis.")
                parts.append(f"{c} IS {'NOT ' if op != '=' else ''}NULL")
            else:
                params[f"dp_m{i}"] = _param_value(val)
                parts.append(f"{c} {_OPS[op]} CAST(:dp_m{i} AS {t})")
        return " AND ".join(parts), params

    @staticmethod
    def _check_row_matches(row: Mapping[str, Any], match: Mapping[str, Any]) -> None:
        """Contrôle local des égalités (Delta revérifie tout le prédicat et refuse l'écriture entière sinon)."""
        for col, cond in match.items():
            if isinstance(cond, tuple) and len(cond) == 2 and isinstance(cond[0], str):
                continue
            if col not in row:
                raise DataError(f"replace_where : la colonne de prédicat {col} manque dans une ligne.")
            if type(row[col]) is type(cond) and row[col] != cond:
                raise DataError(f"replace_where : ligne hors prédicat ({col}={row[col]!r}).")


def _param_value(v: Any) -> Any:
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return str(v)
    return v
