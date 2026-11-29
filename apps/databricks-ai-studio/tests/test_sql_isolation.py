"""R6 — Isolation SQL et métadonnées : dialecte encapsulé, contrats query / upsert / replace_where / list_tables.

Tous les composants migrés sont exercés avec un DataProvider simulé de dialecte ANSI, sans SDK Databricks.
"""
from __future__ import annotations

import datetime as dt
import re
import subprocess
import sys
import types
from pathlib import Path

import pytest

from backend import agent_contracts as ac
from backend import publication as pub
from backend import transformation as T
from backend.agent_repository import AgentRepository
from backend.providers import data as P
from backend.providers.dialect import DATABRICKS, AnsiDialect, SqlDialect, dialect_of
from backend.team_repository import TeamRepository
from backend.tool_registry import ToolContext, ToolSpec

ROOT = Path(__file__).resolve().parents[1]
# Jetons SQL propres à Databricks qui ne doivent plus apparaître dans les requêtes produites avec un autre dialecte
DBX = re.compile(r"count_if\(|to_date\(|make_interval|date_sub\(|approx_count_distinct|GROUP BY ALL|QUALIFY|"
                 r"REPLACE WHERE|MERGE INTO|SHOW TABLES|information_schema|`", re.I)


class MemoryData:
    """DataProvider simulé (dialecte ANSI) : journal des requêtes, réponses programmées, écritures mémorisées."""
    capabilities = P.DataCapabilities(dialect="memory")
    dialect = AnsiDialect()

    def __init__(self, answers=None, tables=None):
        self.answers, self.tables = answers or [], tables or []
        self.queries, self.writes = [], []

    def query(self, statement, params=None, row_limit=None):
        self.queries.append((statement, dict(params or {}), row_limit))
        for pattern, rows in self.answers:
            if pattern in statement:
                return {"columns": list(rows[0]) if rows else [], "rows": [dict(r) for r in rows],
                        "truncated": False, "types": {}}
        return {"columns": [], "rows": [], "truncated": False, "types": {}}

    def execute(self, statement, params=None):
        self.writes.append(("execute", statement, params))

    def list_catalogs(self): return ["c"]
    def list_schemas(self, catalog): return ["s"]

    def list_tables(self, catalog, schema, details=False):
        self.writes.append(("list_tables", catalog, schema, details))
        return [dict(t) for t in self.tables]

    def describe_table(self, full_name): return []
    def column_tags(self, full_name): return {}

    def upsert(self, table, rows, keys, update_columns=None):
        self.writes.append(("upsert", table, rows, keys))
        return len(rows)

    def replace_where(self, table, match, rows):
        self.writes.append(("replace_where", table, match, rows))
        return len(rows)

    def qualify(self, *parts): return ".".join(P.check_identifier(p) for p in parts)
    def current_user(self): return "u@sncf.fr"


def settings():
    return types.SimpleNamespace(table=lambda n: f'"c"."s"."{n}"', full_name=lambda n: f"c.s.{n}",
                                 prefix='"c"."s"', catalog="c", schema="s", team_admins=("admin@sncf.fr",),
                                 tool_admins=())


def no_dbx(statement: str) -> bool:
    return not DBX.search(statement)


# --- Dialecte ---------------------------------------------------------------------------------------------------
def test_memory_provider_satisfies_extended_contract():
    assert isinstance(MemoryData(), P.DataProvider)
    assert isinstance(DATABRICKS, SqlDialect) and isinstance(AnsiDialect(), SqlDialect)


def test_dialect_fragments_databricks_preserve_previous_sql():
    d = DATABRICKS
    assert d.since_days(30) == "current_timestamp() - make_interval(0, 0, 0, 30)"
    assert d.since_days(":d") == "current_timestamp() - make_interval(0, 0, 0, :d)"
    assert d.days_ago_date(6) == "date_sub(current_date(), 6)"
    assert d.date_of("created_at") == "to_date(created_at)" and d.count_if("x = 1") == "count_if(x = 1)"
    assert d.approx_distinct("`a`") == "approx_count_distinct(`a`)" and d.quote("c", "s", "t`x") == "`c`.`s`.`t``x`"


def test_dialect_fragments_ansi_are_free_of_databricks_tokens():
    a = AnsiDialect()
    for frag in (a.since_days(30), a.since_days(":d"), a.days_ago_date(6), a.date_of("x"), a.count_if("x = 1"),
                 a.approx_distinct('"a"'), a.as_text("x"), a.quote("c", "s", 't"x')):
        assert no_dbx(frag), frag
    assert a.quote('t"x') == '"t""x"'


@pytest.mark.parametrize("bad", ["1; DROP TABLE x", "d", ":d; --", -1, 10 ** 6, True, 1.5])
def test_dialect_rejects_injection_in_day_counts(bad):
    for d in (DATABRICKS, AnsiDialect()):
        with pytest.raises(ValueError):
            d.since_days(bad)


def test_dialect_of_requires_a_declared_dialect():
    assert dialect_of(MemoryData()).name == "ansi"                     # R9 : plus de repli implicite sur Databricks
    with pytest.raises(TypeError, match="sans dialecte"):
        dialect_of(object())


# --- KPI des contrats : query + replace_where, sémantique et atomicité --------------------------------------
def test_kpi_refresh_reads_window_then_replaces_it_once():
    rows = [{"jour": "2026-11-27", "agent_id": "a1", "conversations": "3", "utilisateurs": "2", "questions": "5",
             "reponses": "4", "latence_moy_ms": "1250.5", "latence_max_ms": "3000", "appels_outils": "6",
             "appels_succes": "5", "appels_erreur": "1", "appels_refuse": "0", "taux_succes_outils": "0.8333",
             "duree_outil_moy_ms": None}]
    dp = MemoryData(answers=[("WITH conv AS", rows)])
    n = ac.ContractRepository(dp, settings()).refresh_kpi(35)
    assert n == 1
    (stmt, params, limit), = dp.queries
    assert no_dbx(stmt) and "SUM(CASE WHEN role = 'user' THEN 1 ELSE 0 END)" in stmt and "CAST(created_at AS DATE)" in stmt
    start = ac.kpi_window_start(35)
    assert params == {"debut": start.isoformat()} and limit == ac.KPI_MAX_ROWS + 1
    (kind, table, match, written), = dp.writes                       # une seule écriture : la fenêtre entière
    assert (kind, table, match) == ("replace_where", "c.s.agent_kpi_daily", {"jour": (">=", start)})
    r = written[0]
    assert set(r) == {"jour", "agent_id", "computed_at", *ac.KPI_INT, *ac.KPI_FLOAT}     # 15 colonnes (O4)
    assert r["conversations"] == 3 and r["latence_moy_ms"] == 1250.5 and r["duree_outil_moy_ms"] is None
    assert r["computed_at"].tzinfo is not None


def test_kpi_refresh_with_no_activity_clears_window_like_before():
    dp = MemoryData()
    assert ac.ContractRepository(dp, settings()).refresh_kpi(7) == 0
    assert dp.writes[0][0] == "replace_where" and dp.writes[0][3] == []


def test_kpi_refresh_refuses_rather_than_splitting():
    big = [{"jour": "2026-11-27", "agent_id": f"a{i}"} for i in range(ac.KPI_MAX_ROWS + 1)]
    dp = MemoryData(answers=[("WITH conv AS", big)])
    with pytest.raises(ValueError, match="réduire la fenêtre"):
        ac.ContractRepository(dp, settings()).refresh_kpi(35)
    assert dp.writes == []                                             # rien d'écrit : tout ou rien


def test_contract_reads_are_portable():
    dp = MemoryData()
    repo = ac.ContractRepository(dp, settings())
    repo.latest_all()
    repo.kpi_rows(30, "a1")
    assert all(no_dbx(q[0]) for q in dp.queries)
    assert dp.queries[1][1] == {"debut": ac.kpi_window_start(30).isoformat(), "a": "a1"}


# --- Publication : responsables de domaine ----------------------------------------------------------------
def test_set_domain_owners_uses_single_replace_where():
    dp = MemoryData()
    svc = pub.PublicationService(dp, settings())
    svc.set_domain_owners("Supply Chain", [" B@sncf.fr", "a@sncf.fr", "a@sncf.fr"], "admin@sncf.fr")
    (kind, table, match, rows), = dp.writes
    assert (kind, table, match) == ("replace_where", "c.s.domain_owners", {"domaine": "Supply Chain"})
    assert [r["email"] for r in rows] == ["a@sncf.fr", "b@sncf.fr"]
    assert all(r["added_by"] == "admin@sncf.fr" and r["added_at"].tzinfo for r in rows)
    assert len({r["added_at"] for r in rows}) == 1


def test_set_domain_owners_empty_list_clears_domain_atomically():
    dp = MemoryData()
    pub.PublicationService(dp, settings()).set_domain_owners("PTE", [], "admin@sncf.fr")
    assert dp.writes == [("replace_where", "c.s.domain_owners", {"domaine": "PTE"}, [])]


def test_set_domain_owners_permissions_unchanged():
    dp = MemoryData()
    with pytest.raises(pub.PublicationError):
        pub.PublicationService(dp, settings()).set_domain_owners("PTE", ["x@y.fr"], "intrus@sncf.fr")
    assert dp.writes == []


# --- Dépôts : outils, latences, activité -----------------------------------------------------------------
def _spec():
    return ToolSpec(tool_id="t1", name="T", category="sql", description="d", input_schema={}, output_schema={},
                    executor="tools.sql_tools:run_sql", read_only=True)


def test_upsert_tool_uses_contract_upsert():
    dp = MemoryData()
    AgentRepository(dp, settings()).upsert_tool(_spec())
    (kind, table, rows, keys), = dp.writes
    assert (kind, table, keys) == ("upsert", "c.s.tools", ["tool_id"])
    assert rows[0]["tool_id"] == "t1" and rows[0]["updated_at"].tzinfo is not None


def test_latency_and_activity_queries_use_provider_dialect():
    dp = MemoryData()
    AgentRepository(dp, settings()).turn_latency_stats()
    TeamRepository(AgentRepository(dp, settings())).activity(["a1", "a2"], 30)
    assert all(no_dbx(q[0]) for q in dp.queries)
    assert "CURRENT_TIMESTAMP - (30 * INTERVAL '1' DAY)" in dp.queries[1][0]


# --- Découverte et métadonnées ---------------------------------------------------------------------------
TABLES = [{"name": "data_a", "full_name": "c.s.data_a", "comment": "A", "updated_at": "2026-11-01T00:00:00+00:00",
           "columns": [{"name": "id", "type": "int"}, {"name": "libelle", "type": "string"}]}]


def test_discover_via_provider_contract_and_dialect():
    dp = MemoryData(answers=[('"n__"', [{"n__": "10", "nn_0": "10", "d_0": "10", "mn_0": "1", "mx_0": "10",
                                          "nn_1": "8", "d_1": "3"}]),
                             ("count(DISTINCT", [{"x_0": "10"}])], tables=TABLES)
    d = T.discover(T.provider_lister(dp), dp, "c", "s", prefix=None, tables=["data_a"], tags=T.provider_tags(dp))
    assert ("list_tables", "c", "s", True) in dp.writes               # contrat de métadonnées détaillé
    assert d["tables"][0]["lignes"] == 10 and "avertissement_etiquettes" not in {k for k, v in d.items() if v}
    assert all(no_dbx(q[0]) for q in dp.queries)
    assert any('COUNT(DISTINCT "id")' in q[0] for q in dp.queries)


def test_tool_table_lister_uses_contract_not_workspace():
    from tools.common import table_lister
    dp = MemoryData(tables=TABLES)
    ws = types.SimpleNamespace(tables=types.SimpleNamespace(list=lambda **k: pytest.fail("API Unity Catalog appelée")))
    ctx = ToolContext(data=dp)
    assert table_lister(ctx)("c", "s") == TABLES and ("list_tables", "c", "s", True) in dp.writes


def test_uc_list_tables_tool_uses_contract():
    from tools import uc_tools
    dp = MemoryData(tables=[{"name": "t1"}, {"name": "t2"}])
    out = uc_tools.list_tables(ToolContext(data=dp), "c", "s")
    assert [t["table"] for t in out["tables"]] == ["c.s.t1", "c.s.t2"] and out["tronque"] is False
    assert dp.queries == []                                             # plus de SHOW TABLES côté outil


def test_databricks_provider_table_details_maps_uc_metadata():
    from backend.providers.databricks_data import DatabricksDataProvider
    col = types.SimpleNamespace(name="id", type_text="int", comment="clé")
    tbl = types.SimpleNamespace(name="t", full_name="c.s.t", comment="x", columns=[col], updated_at=1764288000000,
                                table_type=types.SimpleNamespace(value="MANAGED"))
    calls = []
    w = types.SimpleNamespace(tables=types.SimpleNamespace(
        list=lambda catalog_name, schema_name: calls.append((catalog_name, schema_name)) or [tbl]))
    dp = DatabricksDataProvider(types.SimpleNamespace(w=w))
    out = dp.list_tables("c", "s", details=True)
    assert calls == [("c", "s")]
    assert out == [{"catalog": "c", "schema": "s", "name": "t", "full_name": "c.s.t", "table_type": "MANAGED",
                    "comment": "x", "updated_at": "2025-11-28T00:00:00+00:00",
                    "columns": [{"name": "id", "type": "int", "comment": "clé"}]}]
    with pytest.raises(P.DataError):
        dp.list_tables("c; DROP", "s", details=True)


# --- Garde-fou statique ---------------------------------------------------------------------------------------
MIGRATED = {
    "backend/agent_contracts.py": r"(?<![.\w])count_if\(|to_date\(|date_sub\(|GROUP BY ALL|QUALIFY|REPLACE WHERE",
    "backend/publication.py": r"REPLACE WHERE|DELETE FROM \{self\.t\('domain_owners'\)\}",
    "backend/agent_repository.py": r"MERGE INTO|to_date\(|GROUP BY ALL",
    "backend/team_repository.py": r"make_interval",
    "backend/transformation.py": r"information_schema|approx_count_distinct",
    "tools/hakim_tools.py": r"make_interval",
    "tools/common.py": r"ctx\.workspace|tables\.list",
    "tools/hakim_transformation_tools.py": r"column_tags_query|information_schema",
    "ui/dashboard_data.py": r"date_sub\(|to_date\(",
    # Découverte migrée ; les sélecteurs catalogue/schéma/table des vues restent sur l'API (N3, R8)
    "views/transformation.py": r"lambda c, sc?: list\(w\.tables\.list|column_tags_query",
    "views/team_builder.py": r"lambda c, sc?: list\(w\.tables\.list",
}


@pytest.mark.parametrize("path,pattern", sorted(MIGRATED.items()))
def test_migrated_files_no_longer_hold_databricks_sql(path, pattern):
    text = (ROOT / path).read_text(encoding="utf-8")
    assert not re.search(pattern, text), f"{path} : {re.search(pattern, text).group(0)}"


def test_migrated_components_run_without_databricks_sdk():
    """Sous-processus où tout import du SDK Databricks échoue : les composants migrés s'importent et s'exécutent."""
    code = r'''
import sys, importlib.abc
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "databricks" or name.startswith("databricks."):
            raise ImportError("SDK Databricks interdit : " + name)
sys.meta_path.insert(0, Block())
sys.path.insert(0, "tests")
import test_sql_isolation as t
for n in ["test_kpi_refresh_reads_window_then_replaces_it_once", "test_kpi_refresh_with_no_activity_clears_window_like_before",
          "test_set_domain_owners_uses_single_replace_where", "test_upsert_tool_uses_contract_upsert",
          "test_latency_and_activity_queries_use_provider_dialect", "test_discover_via_provider_contract_and_dialect",
          "test_tool_table_lister_uses_contract_not_workspace", "test_uc_list_tables_tool_uses_contract",
          "test_contract_reads_are_portable"]:
    getattr(t, n)()
assert not [m for m in sys.modules if m == "databricks" or m.startswith("databricks.")]
print("OK-SANS-SDK")
'''
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                       env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and "OK-SANS-SDK" in r.stdout, r.stderr[-2000:]
