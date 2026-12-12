"""F04 — Initialisation des tables (administrateur), à partir des scripts versionnés database/*.sql.

Non destructif par construction : seules les instructions CREATE TABLE IF NOT EXISTS des tables ABSENTES sont
exécutées. Les ALTER, INSERT, MERGE, DROP des scripts ne sont jamais rejoués ici.
"""
from __future__ import annotations

import re
from pathlib import Path

DB_DIR = Path(__file__).resolve().parents[1] / "database"
SOURCE_PREFIX = "dataops_dev.ai_studio."
_CREATE = re.compile(r"^\s*CREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+dataops_dev\.ai_studio\.(\w+)\s*\(", re.I)
_FORBIDDEN = re.compile(r"\b(DROP|DELETE|TRUNCATE|MERGE|INSERT|UPDATE|ALTER)\b", re.I)


def split_sql(text: str) -> list[str]:
    """Découpe sur ';' hors chaînes ; retire les commentaires -- (hors chaînes)."""
    out, cur, i, quoted = [], [], 0, False
    while i < len(text):
        ch = text[i]
        if not quoted and text.startswith("--", i):
            j = text.find("\n", i)
            i = len(text) if j < 0 else j
            continue
        if ch == "'":
            quoted = not quoted
        if ch == ";" and not quoted:
            s = "".join(cur).strip()
            if s:
                out.append(s)
            cur = []
        else:
            cur.append(ch)
        i += 1
    s = "".join(cur).strip()
    if s:
        out.append(s)
    return out


def _strip_strings(sql: str) -> str:
    return re.sub(r"'(?:[^']|'')*'", "''", sql)


def statements(base: Path = DB_DIR) -> list[dict]:
    """Une entrée par table déclarée (première déclaration retenue) : table, script, sql."""
    out, seen = [], set()
    for f in sorted(base.glob("*.sql")):
        for stmt in split_sql(f.read_text(encoding="utf-8")):
            m = _CREATE.match(stmt)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                out.append({"table": m.group(1), "script": f.name, "sql": stmt})
    return out


def plan(existing: set[str], base: Path = DB_DIR) -> list[dict]:
    ex = {e.lower() for e in existing}
    return [{"Table": s["table"], "Script": s["script"], "État": "présente" if s["table"].lower() in ex else "absente"}
            for s in statements(base)]


def ddl_for(table: str, catalog: str, schema: str, base: Path = DB_DIR) -> str:
    """CREATE TABLE IF NOT EXISTS de la table, réécrit vers catalog.schema ; refuse tout autre verbe."""
    s = next((x for x in statements(base) if x["table"] == table), None)
    if s is None:
        raise ValueError(f"Table non déclarée dans database/*.sql : {table}")
    if not re.fullmatch(r"[A-Za-z0-9_]+", catalog) or not re.fullmatch(r"[A-Za-z0-9_]+", schema):
        raise ValueError("Catalogue ou schéma invalide.")
    body = s["sql"]
    if _FORBIDDEN.search(_strip_strings(body)):
        raise ValueError(f"Instruction refusée pour {table} : seul CREATE TABLE IF NOT EXISTS est autorisé.")
    return body.replace(SOURCE_PREFIX, f"{catalog}.{schema}.", 1)
