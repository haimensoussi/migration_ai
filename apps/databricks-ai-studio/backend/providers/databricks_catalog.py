"""Couche 4 — R8 : capacités de catalogue Databricks (Unity Catalog) du contrat CatalogOps.

Toutes les instructions propres à Databricks déplacées depuis le Core (E1, E2) vivent ici, à l'identique :
DESCRIBE TABLE [EXTENDED], EXPLAIN, SHOW CONNECTIONS, DESCRIBE CONNECTION, DESCRIBE FUNCTION, http_request.
``source`` = DataProvider (ou client SQL historique) de l'identité courante : droits Unity Catalog inchangés.
"""
from __future__ import annotations

from typing import Any, Mapping

from backend.providers.catalog import HttpRequest

DETAIL_KEYS = ("Catalog", "Database", "Table", "Type", "Owner", "Comment", "Created Time", "Last Access", "Provider",
               "Location")
_KINDS = {"FOREIGN_CATALOG": "fédéré", "DELTASHARING_CATALOG": "Delta Sharing", "SYSTEM_CATALOG": "système"}


def quote(name: str) -> str:
    """Nom à points entre backticks (échappement des backticks), identique à l'ancien tool_builder.quote."""
    return ".".join("`" + p.replace("`", "``") + "`" for p in str(name).split("."))


def http_statement(req: HttpRequest) -> tuple[str, dict]:
    """Instruction http_request (connexion Unity Catalog) et ses paramètres ; valeurs toujours en paramètres."""
    conn, method = str(req["connection"]), str(req["method"]).upper()
    if not conn or any(c in conn for c in "'\\`\r\n;"):     # nom déjà validé par check_http_config
        raise ValueError("Nom de connexion invalide.")
    if method not in ("GET", "POST", "PUT", "PATCH", "DELETE"):
        raise ValueError(f"Méthode HTTP non autorisée : {method}")
    stmt = ("SELECT r.status_code AS status_code, r.text AS text FROM (SELECT http_request("
            f"conn => '{conn}', method => '{method}', path => :path, json => :json, "
            "headers => from_json(:headers, 'map<string,string>'), "
            "params => from_json(:params, 'map<string,string>')) AS r)")
    return stmt, {"path": req["path"], "json": req["json"], "headers": req["headers"], "params": req["params"]}


def _plan_text(result: Mapping[str, Any]) -> str:
    return " ".join(str(v) for r in result.get("rows") or [] for v in r.values())


class DatabricksCatalogOps:
    def __init__(self, source: Any):
        self._src = source

    def _query(self, statement: str, params: Mapping[str, Any] | None = None, row_limit: int | None = None):
        if params is None:
            return self._src.query(statement, row_limit=row_limit)
        return self._src.query(statement, params=dict(params), row_limit=row_limit)

    def catalog_kinds(self) -> dict[str, str]:
        sql = getattr(self._src, "_sql", self._src)
        w = getattr(sql, "w", None)
        if w is None or not hasattr(w, "catalogs"):
            rows = self._query("SHOW CATALOGS")["rows"]
            return {(r.get("catalog") or next(iter(r.values()))): "" for r in rows}
        out = {}
        for c in w.catalogs.list():
            kind = getattr(getattr(c, "catalog_type", None), "value", "") or ""
            conn = getattr(c, "connection_name", None)
            label = _KINDS.get(kind, "")
            out[c.name] = label + (f" : {conn}" if label == "fédéré" and conn else "")
        return out

    def check_table(self, full_name: str) -> None:
        self._query(f"DESCRIBE TABLE {quote(full_name)}", row_limit=1)

    def table_details(self, full_name: str) -> dict:
        r = self._query(f"DESCRIBE TABLE EXTENDED {quote(full_name)}", row_limit=1000)
        columns, details, section = [], {}, "columns"
        for row in r["rows"]:
            name, dtype, comment = row.get("col_name") or "", row.get("data_type"), row.get("comment")
            if section == "columns":
                if not name.strip() or name.startswith("#"):
                    section = "details" if "Detailed" in name else "skip"
                    continue
                columns.append({"name": name, "type": dtype, "comment": comment})
            elif name.startswith("# Detailed"):
                section = "details"
            elif section == "details" and name in DETAIL_KEYS:
                details[name] = dtype
        return {"columns": columns, "details": details}

    def explain(self, statement: str, params: Mapping[str, Any] | None = None) -> str:
        return _plan_text(self._query("EXPLAIN " + statement, params=params, row_limit=5))

    def list_connections(self) -> list[dict]:
        rows = self._query("SHOW CONNECTIONS", row_limit=200).get("rows") or []
        pick = lambda r, *ks: next((r[k] for k in ks if r.get(k) not in (None, "")), None)  # noqa: E731
        return [{"name": str(pick(r, "name", "connection_name") or ""),
                 "type": str(pick(r, "connection_type", "type") or ""),
                 "owner": pick(r, "owner"), "comment": pick(r, "comment")} for r in rows]

    def check_connection(self, name: str) -> None:
        self._query(f"DESCRIBE CONNECTION {quote(name)}", row_limit=20)

    def check_function(self, name: str) -> None:
        self._query(f"DESCRIBE FUNCTION {quote(name)}", row_limit=50)

    def http_request(self, request: HttpRequest) -> dict | None:
        stmt, params = http_statement(request)
        rows = self._query(stmt, params=params, row_limit=1)["rows"]
        if not rows:
            return None                   # aucune réponse : l'appelant le signale
        return {"status_code": int(rows[0].get("status_code") or 0), "text": str(rows[0].get("text") or "")}

    def explain_http(self, request: HttpRequest) -> str:
        stmt, params = http_statement(request)
        return self.explain(stmt, params)
