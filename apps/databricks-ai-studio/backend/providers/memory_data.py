"""Couche 4 — InMemoryDataProvider (R10) : implémentation de test du contrat DataProvider sur SQLite en mémoire.

SQLite (bibliothèque standard Python) est utilisé UNIQUEMENT ici : le Core n'importe jamais ce module, il est chargé
par la Provider Factory (``AI_STUDIO_DATA_PROVIDER=memory``). Aucun SDK, aucun réseau, aucun credential.

Règles :
* Base partagée (MemoryDatabase) entre identités ; chaque fournisseur porte UNE identité (utilisateur ou « app »)
  et des droits simulés (grant) : une table non accordée lève DataPermissionError, comme Unity Catalog.
* Adaptations syntaxiques explicites et JOURNALISÉES (jamais silencieuses) : identifiants `x` -> "x", noms en trois
  parties catalogue.schéma.table -> une table SQLite "catalogue.schéma.table" ; en DDL seulement : COMMENT '...',
  USING DELTA, TBLPROPERTIES retirés (commentaires conservés dans le catalogue simulé), type STRING -> TEXT,
  ADD COLUMNS (a, b) -> une instruction ADD COLUMN par colonne, CREATE SCHEMA enregistré.
* Aucune réponse programmée : une instruction que SQLite ne sait pas exécuter (current_timestamp(), MERGE...) échoue
  (DataError) et est inscrite au journal ``database.journal`` (statut « echec », cause, appelant), base de
  l'inventaire des incompatibilités.
* Écritures portables upsert / replace_where : une transaction SQLite, tout-ou-rien.
"""
from __future__ import annotations

import datetime as dt
import decimal
import fnmatch
import json
import re
import sqlite3
import threading
import traceback
from typing import Any, Mapping, Sequence

from backend.providers.data import ColumnInfo, DataCapabilities, QueryResult, TableInfo, check_identifier, split_full_name
from backend.providers.dialect import _days
from backend.providers.errors import CapabilityNotSupported, DataError, DataNotFound, DataPermissionError

MAX_WRITE_ROWS = 10000
_OPS = {"=": "=", "!=": "<>", "<>": "<>", ">": ">", ">=": ">=", "<": "<", "<=": "<=", "in": "IN"}
_ID = r'(?:`(?:[^`]|``)+`|"(?:[^"]|"")+"|[A-Za-z_][A-Za-z0-9_\-]*)'
_THREE = re.compile(rf"(?<![\w.`\"]){_ID}\s*\.\s*{_ID}\s*\.\s*{_ID}(?![\w`\"(])")
_LIT = re.compile(r"('(?:[^']|'')*')")


class SqliteDialect:
    """Fragments SQL pour SQLite (dialecte du fournisseur en mémoire)."""
    name = "sqlite"

    def quote(self, *parts: str) -> str:
        return ".".join('"' + str(p).replace('"', '""') + '"' for p in parts)

    def date_of(self, expr: str) -> str:
        return f"date({expr})"

    def count_if(self, condition: str) -> str:
        return f"SUM(CASE WHEN {condition} THEN 1 ELSE 0 END)"

    def approx_distinct(self, expr: str) -> str:
        return f"COUNT(DISTINCT {expr})"

    def as_text(self, expr: str) -> str:
        return f"CAST({expr} AS TEXT)"

    def since_days(self, days: Any) -> str:
        return f"datetime('now', '-' || {_days(days)} || ' days')"

    def days_ago_date(self, days: int) -> str:
        return f"date('now', '-{_days(int(days))} days')"

    def month_start(self) -> str:
        return "datetime('now', 'start of month')"


SQLITE = SqliteDialect()


def _unq(tok: str) -> str:
    tok = tok.strip()
    if tok[:1] == "`":
        return tok[1:-1].replace("``", "`")
    if tok[:1] == '"':
        return tok[1:-1].replace('""', '"')
    return tok


def _param(v: Any) -> Any:
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, (dt.datetime, dt.date, dt.time)):
        return v.isoformat()
    if isinstance(v, decimal.Decimal):
        return float(v)
    if isinstance(v, (dict, list, tuple)):
        return json.dumps(v, ensure_ascii=False, default=str)
    return v


def _caller() -> str:
    """Premier cadre hors couche fournisseurs : fichier:fonction du Core qui a émis l'instruction."""
    for f in reversed(traceback.extract_stack()[:-2]):
        p = f.filename.replace("\\", "/")
        if "/backend/providers/" in p or "/site-packages/" in p or "/lib/python" in p:
            continue
        for root in ("/backend/", "/tools/", "/ui/", "/views/", "/tests/"):
            if root in p:
                return f"{root[1:]}{p.split(root, 1)[1]}:{f.name}"
        return f"{p.rsplit('/', 1)[-1]}:{f.name}"
    return "?"


def split_statements(script: str) -> list[str]:
    """Découpe un script en instructions : « ; » et commentaires « -- » ignorés dans les littéraux '...'."""
    out, buf, i, n, lit = [], [], 0, len(script), False
    while i < n:
        ch = script[i]
        if lit:
            buf.append(ch)
            if ch == "'":
                if i + 1 < n and script[i + 1] == "'":
                    buf.append("'")
                    i += 1
                else:
                    lit = False
        elif ch == "'":
            lit = True
            buf.append(ch)
        elif script.startswith("--", i):
            j = script.find("\n", i)
            i = n if j < 0 else j
            continue
        elif ch == ";":
            out.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
        i += 1
    out.append("".join(buf).strip())
    return [s for s in out if s]


_MERGE = re.compile(r"\s*MERGE\s+INTO\s+(\S+)\s+(\w+)\s+USING\s+\((SELECT\s.*?)\)\s+(\w+)\s+ON\s+(.*?)\s+(WHEN\s.*?)\s*$",
                    re.I | re.S)
_WHEN_UPD = re.compile(r"^WHEN\s+MATCHED\s+THEN\s+UPDATE\s+SET\s+(.*?)(?=\s+WHEN\s+NOT\s+MATCHED\b|$)", re.I | re.S)
_WHEN_INS = re.compile(r"WHEN\s+NOT\s+MATCHED\s+THEN\s+INSERT\s*\((.*?)\)\s*VALUES\s*\((.*)\)$", re.I | re.S)


def _merge_parts(statement: str):
    """MERGE Databricks à source mono-ligne (USING (SELECT ...)) : WHEN MATCHED UPDATE / WHEN NOT MATCHED INSERT.
    Toute autre forme (DELETE, NOT MATCHED BY SOURCE, source table) n'est pas traduite et échoue bruyamment."""
    m = _MERGE.match(statement)
    if not m or re.search(r"\bFROM\b", m.group(3), re.I) or re.search(r"\b(DELETE|BY\s+SOURCE)\b", m.group(6), re.I):
        return None
    when = m.group(6).strip()
    upd = _WHEN_UPD.search(when)
    ins = _WHEN_INS.search(when)
    rest = when
    for x in (upd, ins):
        if x:
            rest = rest.replace(x.group(0), "")
    if rest.strip() or not (upd or ins):
        return None
    return (m.group(1), m.group(2), m.group(3), m.group(4), m.group(5),
            upd.group(1).strip() if upd else "", ins.group(1) if ins else "", ins.group(2) if ins else "")


def _split_columns(body: str) -> list[str]:
    """Colonnes d'une liste « a T COMMENT '...', b T » (virgules hors littéraux et parenthèses)."""
    out, buf, depth, lit = [], [], 0, False
    for ch in body:
        if ch == "'":
            lit = not lit
        elif not lit and ch == "(":
            depth += 1
        elif not lit and ch == ")":
            depth -= 1
        if ch == "," and not lit and depth == 0:
            out.append("".join(buf).strip())
            buf = []
            continue
        buf.append(ch)
    out.append("".join(buf).strip())
    return [c for c in out if c]


class MemoryDatabase:
    """Base SQLite en mémoire partagée par les identités ; droits et catalogue simulés ; journal des instructions."""

    def __init__(self):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.lock = threading.RLock()
        self.schemas: set[tuple[str, str]] = set()
        self.comments: dict[str, str | None] = {}            # full_name (minuscules) -> commentaire de table
        self.col_comments: dict[str, dict[str, str]] = {}
        self.updated: dict[str, str] = {}
        self.grants: dict[str, list[str]] = {}               # identité -> motifs fnmatch sur catalogue.schéma.table
        self.journal: list[dict[str, Any]] = []

    # --- Droits simulés -----------------------------------------------------------------------------------------
    def grant(self, identity: str, *patterns: str) -> None:
        self.grants.setdefault(identity, []).extend(p.lower() for p in patterns)

    def allowed(self, identity: str, full_name: str) -> bool:
        return any(fnmatch.fnmatchcase(full_name.lower(), p) for p in self.grants.get(identity, []))

    # --- Chargement -----------------------------------------------------------------------------------------------
    def load_script(self, script: str, identity: str = "admin") -> list[dict]:
        """Exécute un script DDL/DML ; renvoie les instructions en échec (jamais masquées)."""
        dp = InMemoryDataProvider(self, identity, superuser=True)
        failed = []
        for stmt in split_statements(script):
            try:
                dp.execute(stmt)
            except DataError as e:
                failed.append({"instruction": stmt[:300], "erreur": str(e)})
        return failed

    def load_rows(self, full_name: str, rows: Sequence[Mapping[str, Any]], comment: str | None = None) -> None:
        """Crée et remplit une table de données de test (types déduits des valeurs Python)."""
        rows = list(rows)
        cat, sch, tab = split_full_name(full_name)
        cols = list(rows[0]) if rows else []

        def typ(c):
            v = next((r[c] for r in rows if r.get(c) is not None), None)
            return "BIGINT" if isinstance(v, int) and not isinstance(v, bool) else "DOUBLE" if isinstance(v, float) else \
                   "BOOLEAN" if isinstance(v, bool) else "TEXT"
        name = f"{cat}.{sch}.{tab}"
        with self.lock:
            self.schemas.add((cat.lower(), sch.lower()))
            self.conn.execute(f'DROP TABLE IF EXISTS "{name}"')
            self.conn.execute(f'CREATE TABLE "{name}" (' + ", ".join(f'"{c}" {typ(c)}' for c in cols) + ")")
            self.conn.executemany(f'INSERT INTO "{name}" VALUES (' + ", ".join("?" * len(cols)) + ")",
                                  [tuple(_param(r.get(c)) for c in cols) for r in rows])
            self.comments[name.lower()] = comment
            self.updated[name.lower()] = dt.datetime.now(dt.timezone.utc).isoformat()

    # --- Catalogue ------------------------------------------------------------------------------------------------
    def tables(self) -> list[str]:
        with self.lock:
            return [r[0] for r in self.conn.execute("SELECT name FROM sqlite_master WHERE type IN ('table','view')")
                    if r[0].count(".") == 2]


class InMemoryDataProvider:
    """DataProvider SQLite pour UNE identité ; ``superuser`` réservé au chargement des jeux de test."""

    def __init__(self, database: MemoryDatabase, identity: str, superuser: bool = False):
        if not identity:
            raise DataError("InMemoryDataProvider : identité absente.")
        self.db, self.identity, self._super = database, identity, superuser
        self._caps = DataCapabilities(dialect="sqlite", three_level_names=True, native_upsert=False,
                                      native_replace_where=False, column_tags=False, max_rows=None,
                                      extras={"engine": "sqlite-memory", "atomic_writes": True,
                                              "max_write_rows": MAX_WRITE_ROWS})

    @property
    def capabilities(self) -> DataCapabilities:
        return self._caps

    @property
    def dialect(self):
        return SQLITE

    # --- Traduction journalisée -------------------------------------------------------------------------------------
    def _translate(self, statement: str) -> tuple[str, list[str], list[str]]:
        rewrites, names = [], []
        ddl = bool(re.match(r"\s*(CREATE|ALTER)\b", statement, re.I))
        segs = _LIT.split(statement)
        out: list[str] = []
        for i, seg in enumerate(segs):
            if seg.startswith("'"):
                prev = segs[i - 1] if i else ""
                if ddl and re.search(r"\bCOMMENT\s*$", prev, re.I):
                    out[-1] = re.sub(r"\bCOMMENT\s*$", "", out[-1], flags=re.I)
                    rewrites.append("ddl_comment")
                    continue
                out.append(seg)
                continue

            def three(m):
                parts = [_unq(p) for p in re.split(r"\s*\.\s*(?=(?:[^`\"]|`[^`]*`|\"[^\"]*\")*$)", m.group(0))]
                if len(parts) != 3:
                    return m.group(0)
                full = ".".join(parts)
                names.append(full)
                rewrites.append("nom_trois_parties")
                return '"' + full.replace('"', '""') + '"'
            seg = _THREE.sub(three, seg)
            if "`" in seg:
                seg = re.sub(r"`((?:[^`]|``)+)`",
                             lambda m: '"' + m.group(1).replace("``", "`").replace('"', '""') + '"', seg)
                rewrites.append("identifiant_backtick")
            for pat, rep, tag in ((r"\bcurrent_timestamp\s*\(\s*\)", "CURRENT_TIMESTAMP", "fonction_current_timestamp"),
                                  (r"\bcurrent_date\s*\(\s*\)", "CURRENT_DATE", "fonction_current_date"),
                                  (r"\bAS\s+STRING\s*\)", "AS TEXT)", "cast_string_text")):
                if re.search(pat, seg, re.I):     # V0.3 : équivalents ANSI (dialecte, pas de sémantique simulée)
                    seg = re.sub(pat, rep, seg, flags=re.I)
                    rewrites.append(tag)
            if ddl:
                if re.search(r"\bSTRING\b", seg, re.I):   # affinité SQLite : STRING serait NUMERIC ('9' -> 9)
                    seg = re.sub(r"\bSTRING\b", "TEXT", seg, flags=re.I)
                    rewrites.append("ddl_type_string_text")
                for pat, tag in ((r"\bUSING\s+DELTA\b", "ddl_using_delta"),
                                 (r"\bTBLPROPERTIES\s*\([^)]*\)", "ddl_tblproperties")):
                    if re.search(pat, seg, re.I):
                        seg = re.sub(pat, "", seg, flags=re.I)
                        rewrites.append(tag)
            out.append(seg)
        return "".join(out), sorted(set(rewrites)), names

    def _log(self, statement, translated, rewrites, status, error=None, rows=None):
        self.db.journal.append({"identite": self.identity, "appelant": _caller(), "instruction": statement,
                                "traduite": translated, "adaptations": rewrites, "statut": status,
                                "erreur": error, "lignes": rows})

    def _check_access(self, names: list[str]) -> None:
        if self._super:
            return
        for n in names:
            if not self.db.allowed(self.identity, n):
                raise DataPermissionError(f"[PERMISSION_DENIED] {self.identity} n'a pas accès à {n}")

    def _run(self, statement: str, params: Mapping[str, Any] | None, row_limit: int | None, want_rows: bool):
        if not isinstance(statement, str) or not statement.strip():
            raise DataError("Instruction vide.")
        m = re.match(r"\s*ALTER\s+TABLE\s+(\S+)\s+ADD\s+COLUMNS\s*\((.*)\)\s*$", statement, re.I | re.S)
        if m:   # Databricks : ADD COLUMNS (a T, b T) -> SQLite : une instruction ADD COLUMN par colonne (journalisée)
            for col in _split_columns(m.group(2)):
                self._run(f"ALTER TABLE {m.group(1)} ADD COLUMN {col}", None, None, False)
            self._log(statement, None, ["ddl_add_columns"], "adapte")
            return None
        m = re.match(r"\s*CREATE\s+SCHEMA\s+(?:IF\s+NOT\s+EXISTS\s+)?(\S+)", statement, re.I)
        if m:
            parts = [_unq(p) for p in m.group(1).split(".")]
            if len(parts) == 2 and self._super:
                self.db.schemas.add((parts[0].lower(), parts[1].lower()))
                self._log(statement, None, ["schema_enregistre"], "adapte")
                return None
        merge = _merge_parts(statement)
        if merge:     # V0.3 : MERGE à une ligne source -> UPDATE ... FROM puis INSERT ... WHERE NOT EXISTS
            table, d, src, s, cond, sets, cols, vals = merge
            if sets:
                self._run(f"UPDATE {table} AS {d} SET {sets} FROM ({src}) AS {s} WHERE {cond}", params, None, False)
            if cols:
                self._run(f"INSERT INTO {table} ({cols}) SELECT {vals} FROM ({src}) AS {s} "
                          f"WHERE NOT EXISTS (SELECT 1 FROM {table} AS {d} WHERE {cond})", params, None, False)
            self._log(statement, None, ["merge_une_ligne"], "adapte")
            return None
        translated, rewrites, names = self._translate(statement)
        try:
            self._check_access(names)
            p = {k: _param(v) for k, v in (params or {}).items()}
            with self.db.lock:
                cur = self.db.conn.execute(translated, p)
                if want_rows and cur.description is not None:
                    cols = [d[0] for d in cur.description]
                    raw = cur.fetchmany(row_limit + 1) if row_limit else cur.fetchall()
                    truncated = bool(row_limit) and len(raw) > row_limit
                    raw = raw[:row_limit] if row_limit else raw
                    rows = [dict(zip(cols, r)) for r in raw]
                else:
                    cols, rows, truncated = [], [], False
                self._after_write(statement, names)
        except DataError as e:
            self._log(statement, translated, rewrites, "refus" if isinstance(e, DataPermissionError) else "echec", str(e))
            raise
        except sqlite3.Error as e:
            msg = str(e)
            ne = DataNotFound(f"[TABLE_OR_VIEW_NOT_FOUND] {msg}") if "no such table" in msg or "no such column" in msg \
                else DataError(f"[SQLITE] {msg}")
            self._log(statement, translated, rewrites, "echec", msg)
            raise ne from e
        self._log(statement, translated, rewrites, "adapte" if rewrites else "ok", None, len(rows))
        types = {}
        for c in cols:
            v = next((r[c] for r in rows if r[c] is not None), None)
            types[c] = None if v is None else "BIGINT" if isinstance(v, int) else "DOUBLE" if isinstance(v, float) else "STRING"
        return {"columns": cols, "rows": rows, "truncated": truncated, "types": types}

    def _after_write(self, statement: str, names: list[str]) -> None:
        if re.match(r"\s*CREATE\s+TABLE\s+", statement, re.I) and names:
            full = names[0].lower()
            cat, sch, _ = full.split(".")
            self.db.schemas.add((cat, sch))
            tail = re.search(r"\)\s*COMMENT\s+'((?:[^']|'')*)'\s*$", statement, re.S | re.I)
            self.db.comments[full] = tail.group(1).replace("''", "'") if tail else None
            body = statement[statement.index("(") + 1:statement.rindex(")")] if "(" in statement else ""
            com = {}
            for col in _split_columns(body):
                cm = re.match(r"`?(\w+)`?\s+.*?\bCOMMENT\s+'((?:[^']|'')*)'", col, re.S | re.I)
                if cm and cm.group(1).upper() not in ("CONSTRAINT", "PRIMARY", "FOREIGN"):
                    com[cm.group(1)] = cm.group(2).replace("''", "'")
            self.db.col_comments[full] = com
        if re.match(r"\s*(INSERT|UPDATE|DELETE|MERGE|CREATE|REPLACE)\b", statement, re.I):
            now = dt.datetime.now(dt.timezone.utc).isoformat()
            for n in names[:1]:
                self.db.updated[n.lower()] = now

    # --- Requêtes ----------------------------------------------------------------------------------------------
    def query(self, statement: str, params: Mapping[str, Any] | None = None, row_limit: int | None = None) -> QueryResult:
        return self._run(statement, params, row_limit, True)

    def execute(self, statement: str, params: Mapping[str, Any] | None = None) -> None:
        self._run(statement, params, None, False)

    # --- Métadonnées (droits simulés appliqués) -----------------------------------------------------------------------
    def _visible(self) -> list[str]:
        return [n for n in self.db.tables() if self._super or self.db.allowed(self.identity, n)]

    def list_catalogs(self) -> list[str]:
        return sorted({n.split(".")[0] for n in self._visible()})

    def list_schemas(self, catalog: str) -> list[str]:
        check_identifier(catalog)
        return sorted({n.split(".")[1] for n in self._visible() if n.split(".")[0].lower() == catalog.lower()})

    def list_tables(self, catalog: str, schema: str, details: bool = False) -> list[TableInfo]:
        check_identifier(catalog), check_identifier(schema)
        out: list[TableInfo] = []
        for n in sorted(self._visible()):
            c, s, t = n.split(".")
            if (c.lower(), s.lower()) != (catalog.lower(), schema.lower()):
                continue
            info: TableInfo = {"catalog": c, "schema": s, "name": t, "full_name": n, "table_type": "TABLE",
                               "comment": self.db.comments.get(n.lower())}
            if details:
                info["columns"] = self.describe_table(n)
                info["updated_at"] = self.db.updated.get(n.lower())
            out.append(info)
        return out

    def describe_table(self, full_name: str) -> list[ColumnInfo]:
        full = ".".join(split_full_name(full_name))
        name = next((n for n in self.db.tables() if n.lower() == full.lower()), None)
        if name is None:
            raise DataNotFound(f"[TABLE_OR_VIEW_NOT_FOUND] {full_name}")
        self._check_access([name])
        with self.db.lock:
            info = self.db.conn.execute(f'PRAGMA table_info("{name}")').fetchall()
        com = self.db.col_comments.get(name.lower(), {})
        return [{"name": r[1], "type": (r[2] or "").lower(), "nullable": not r[3], "comment": com.get(r[1])} for r in info]

    def column_tags(self, full_name: str) -> dict[str, dict[str, str]]:
        raise CapabilityNotSupported("Étiquettes de colonnes non disponibles dans le fournisseur en mémoire.")

    # --- Écritures portables (transaction SQLite, tout-ou-rien) ------------------------------------------------------
    def _target(self, table: str) -> tuple[str, list[str]]:
        full = ".".join(split_full_name(table))
        name = next((n for n in self.db.tables() if n.lower() == full.lower()), None)
        if name is None:
            raise DataNotFound(f"[TABLE_OR_VIEW_NOT_FOUND] {table}")
        self._check_access([name])
        return name, [c["name"] for c in self.describe_table(name)]

    @staticmethod
    def _columns_of(rows: list[Mapping[str, Any]]) -> list[str]:
        if len(rows) > MAX_WRITE_ROWS:
            raise DataError(f"Écriture refusée : {len(rows)} lignes > {MAX_WRITE_ROWS}.")
        cols = list(rows[0])
        for r in rows:
            if set(r) != set(cols):
                raise DataError("Toutes les lignes doivent avoir les mêmes colonnes.")
        for c in cols:
            check_identifier(c)
        return cols

    def _tx(self, label: str, table: str, work) -> int:
        with self.db.lock:
            self.db.conn.execute("BEGIN")
            try:
                n = work()
                self.db.conn.execute("COMMIT")
            except Exception as e:
                self.db.conn.execute("ROLLBACK")
                self._log(f"{label} {table}", None, [], "echec", str(e))
                if isinstance(e, DataError):
                    raise
                raise DataError(f"[SQLITE] {e}") from e
        self.db.updated[table.lower()] = dt.datetime.now(dt.timezone.utc).isoformat()
        self._log(f"{label} {table}", None, [], "ok", None, n)
        return n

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
        name, tcols = self._target(table)
        unknown = [c for c in cols if c not in tcols]
        if unknown:
            raise DataNotFound(f"Colonnes inconnues dans {table} : {unknown}")
        where = " AND ".join(f'"{k}" = :k_{k}' for k in keys)

        def work():
            for r in rows:
                p = {f"k_{k}": _param(r[k]) for k in keys}
                found = self.db.conn.execute(f'SELECT 1 FROM "{name}" WHERE {where} LIMIT 1', p).fetchone()
                if found:
                    if upd:
                        self.db.conn.execute(f'UPDATE "{name}" SET ' + ", ".join(f'"{c}" = :v_{c}' for c in upd)
                                             + f" WHERE {where}", {**p, **{f"v_{c}": _param(r[c]) for c in upd}})
                else:
                    self.db.conn.execute(f'INSERT INTO "{name}" (' + ", ".join(f'"{c}"' for c in cols) + ") VALUES ("
                                         + ", ".join(f":v_{c}" for c in cols) + ")",
                                         {f"v_{c}": _param(r[c]) for c in cols})
            return len(rows)
        return self._tx("UPSERT", name, work)

    def replace_where(self, table: str, match: Mapping[str, Any], rows: Sequence[Mapping[str, Any]]) -> int:
        """``match`` : {colonne: valeur} ou {colonne: (opérateur, valeur)} avec =, !=, >, >=, <, <=, in."""
        rows = list(rows)
        if not match:
            raise DataError("replace_where : prédicat vide interdit (remplacerait toute la table).")
        name, tcols = self._target(table)
        parts, params = [], {}
        for i, (col, cond) in enumerate(match.items()):
            if col not in tcols:
                raise DataNotFound(f"Colonne de prédicat inconnue : {col}")
            op, val = cond if isinstance(cond, tuple) and len(cond) == 2 and isinstance(cond[0], str) else ("=", cond)
            op = op.lower()
            if op not in _OPS:
                raise DataError(f"Opérateur non autorisé : {op!r}")
            if op == "in":
                vals = list(val or [])
                if not vals:
                    raise DataError("Opérateur in : liste vide.")
                names = [f"m{i}_{j}" for j in range(len(vals))]
                params.update(zip(names, (_param(v) for v in vals)))
                parts.append(f'"{col}" IN (' + ", ".join(f":{n}" for n in names) + ")")
            elif val is None:
                if op not in ("=", "!=", "<>"):
                    raise DataError("Comparaison à NULL : seuls = et != sont permis.")
                parts.append(f'"{col}" IS {"NOT " if op != "=" else ""}NULL')
            else:
                params[f"m{i}"] = _param(val)
                parts.append(f'"{col}" {_OPS[op]} :m{i}')
        for r in rows:
            for col, cond in match.items():
                if isinstance(cond, tuple) and len(cond) == 2 and isinstance(cond[0], str):
                    continue
                if col not in r:
                    raise DataError(f"replace_where : la colonne de prédicat {col} manque dans une ligne.")
                if type(r[col]) is type(cond) and r[col] != cond:
                    raise DataError(f"replace_where : ligne hors prédicat ({col}={r[col]!r}).")
        cols = self._columns_of(rows) if rows else []
        unknown = [c for c in cols if c not in tcols]
        if unknown:
            raise DataNotFound(f"replace_where : colonnes inconnues dans {table} : {unknown}")
        pred = " AND ".join(parts)

        def work():
            self.db.conn.execute(f'DELETE FROM "{name}" WHERE {pred}', params)
            for r in rows:
                self.db.conn.execute(f'INSERT INTO "{name}" (' + ", ".join(f'"{c}"' for c in cols) + ") VALUES ("
                                     + ", ".join(f":v_{c}" for c in cols) + ")", {f"v_{c}": _param(r[c]) for c in cols})
            return len(rows)
        return self._tx("REPLACE_WHERE", name, work)

    # --- Divers -------------------------------------------------------------------------------------------------
    def qualify(self, *parts: str) -> str:
        if not parts:
            raise DataError("qualify : nom vide.")
        return SQLITE.quote(*(check_identifier(p) for p in parts))

    def current_user(self) -> str | None:
        return self.identity


# --- Constructeur appelé par la Provider Factory -------------------------------------------------------------------
_DEFAULT: MemoryDatabase | None = None


def default_database() -> MemoryDatabase:
    """Base partagée du processus (mode hors ligne piloté par la seule configuration)."""
    global _DEFAULT
    if _DEFAULT is None:
        _DEFAULT = MemoryDatabase()
    return _DEFAULT


def build_data(settings: Any, host: Any, identity: str) -> InMemoryDataProvider:
    db = getattr(host, "memory", None) or default_database()
    if not isinstance(db, MemoryDatabase):
        raise DataError("host.memory doit être une MemoryDatabase.")
    return InMemoryDataProvider(db, identity)
