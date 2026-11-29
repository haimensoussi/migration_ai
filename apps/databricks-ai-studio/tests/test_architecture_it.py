"""R8 — intégration RÉELLE : équivalence avant / après des chemins migrés (lecture seule, identité courante).

Ignorés par défaut. Lancement : DISCOVERY_IT=1 pytest tests/test_architecture_it.py
Aucune écriture, aucun appel HTTP sortant réel (seul le plan EXPLAIN de http_request est vérifié).
"""
import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("DISCOVERY_IT") != "1", reason="intégration Databricks désactivée")

CAT, SCH = "dataops_dev", "ai_studio"
TABLE = f"{CAT}.{SCH}.data_gares_de_voyageurs"


@pytest.fixture(scope="module")
def env():
    from types import SimpleNamespace
    from databricks.sdk import WorkspaceClient
    from backend.config import load_settings
    from backend.providers import factory
    from backend.sql_client import SqlClient
    w = WorkspaceClient()
    sql = SqlClient(w, os.environ.get("DATABRICKS_WAREHOUSE_ID", "d0642494ed2912f0"))
    b = factory.build(load_settings(), SimpleNamespace(workspace=w, sql=sql), "it")
    return SimpleNamespace(w=w, sql=sql, b=b)


def _old_kinds(w):
    out = {}
    for c in w.catalogs.list():
        kind = getattr(getattr(c, "catalog_type", None), "value", "") or ""
        conn = getattr(c, "connection_name", None)
        out[c.name] = {"FOREIGN_CATALOG": "fédéré" + (f" : {conn}" if conn else ""),
                       "DELTASHARING_CATALOG": "Delta Sharing", "SYSTEM_CATALOG": "système"}.get(kind, "")
    return out


def test_n3_catalogs_schemas_tables_equivalent(env):
    from backend.providers.catalog import catalog_ops
    dp = env.b.data
    assert catalog_ops(dp).catalog_kinds() == _old_kinds(env.w)
    old_s = sorted(s.name for s in env.w.schemas.list(catalog_name=CAT) if s.name != "information_schema")
    assert sorted(s for s in dp.list_schemas(CAT) if s != "information_schema") == old_s
    old_t = sorted((t.name, t.comment or "") for t in env.w.tables.list(catalog_name=CAT, schema_name=SCH))
    assert sorted((t["name"], t.get("comment") or "") for t in dp.list_tables(CAT, SCH, details=True)) == old_t
    assert sorted(t["name"] for t in dp.list_tables(CAT, SCH)) == sorted(n for n, _ in old_t)


def test_e1_describe_table_equivalent(env):
    from tools import uc_tools
    from backend.tool_registry import ToolContext
    r = env.sql.query(f"DESCRIBE TABLE EXTENDED {TABLE}", row_limit=1000)
    old_cols = []
    for row in r["rows"]:
        n = row.get("col_name") or ""
        if not n.strip() or n.startswith("#"):
            break
        old_cols.append({"name": n, "type": row.get("data_type"), "comment": row.get("comment")})
    new = uc_tools.describe_table(ToolContext(data=env.b.data), TABLE)
    assert new["colonnes"] == old_cols and new["details"].get("Owner")
    prof = uc_tools.get_table_profile(ToolContext(data=env.b.data), TABLE, max_columns=5)
    assert prof["n_lignes"] == 2792


def test_e2_tool_builder_checks_real(env):
    from backend import tool_builder as tb
    from tools.catalog import BUILTIN_TOOLS
    existing = {t.tool_id: t for t in BUILTIN_TOOLS}
    base = {"type": "sql_template", "tool_id": "zz_r8_compte", "name": "Compte", "category": "Données",
            "description": "Compte les gares de voyageurs pour une région donnée (test R8, non enregistré).",
            "parameters": [{"name": "r", "type": "string", "description": "région", "example": "x"}]}
    ok = tb.check(tb.normalize({**base, "sql": f"SELECT count(*) AS n FROM {TABLE} WHERE CAST(1 AS STRING) = :r"}),
                  existing, "u", env.b.data)
    assert ok.ok, ok.errors
    ko = tb.check(tb.normalize({**base, "sql": f"SELECT count(*) AS n FROM {CAT}.{SCH}.zz_absente_r8 WHERE 1 = :r"}),
                  existing, "u", env.b.data)
    assert any("inaccessible" in e for e in ko.errors)


def test_e2_connections_equivalent_and_http_plan(env):
    from backend.providers.catalog import catalog_ops
    ops = catalog_ops(env.b.data)
    rows = env.sql.query("SHOW CONNECTIONS", row_limit=200)["rows"]
    old = sorted(str(r.get("name") or r.get("connection_name") or "") for r in rows)
    assert sorted(c["name"] for c in ops.list_connections()) == old
    http = [c["name"] for c in ops.list_connections()
            if c["type"].upper() == "HTTP" and not c["name"].lower().startswith("system_")]
    if not http:
        pytest.skip("aucune connexion HTTP visible")
    ops.check_connection(http[0])
    plan = ops.explain_http({"connection": http[0], "method": "GET", "path": "/", "json": None, "headers": "{}",
                             "params": "{}"})
    assert plan                                           # compile, aucun appel sortant (EXPLAIN uniquement)


def test_jobs_provider_equivalent(env):
    assert env.b.jobs is not None
    runs = env.w.api_client.do("GET", "/api/2.1/jobs/runs/list", query={"limit": 1}).get("runs") or []
    if not runs:
        pytest.skip("aucune exécution visible")
    rid, jid = runs[0]["run_id"], runs[0]["job_id"]
    assert env.b.jobs.get_run(rid)["run_id"] == rid
    old = env.w.api_client.do("GET", "/api/2.1/jobs/runs/list", query={"job_id": jid, "limit": 5}).get("runs", [])
    assert [r["run_id"] for r in env.b.jobs.list_runs(jid, 5)] == [r["run_id"] for r in old]


def test_e5_trends_equivalent(env):
    from backend.providers.dialect import dialect_of
    d, p = dialect_of(env.b.data), f"`{CAT}`.`{SCH}`.`"
    old_a = f"""SELECT count(*) AS n FROM {p}agents` WHERE status <> 'archive'
                AND created_at >= date_trunc('MONTH', current_timestamp())"""
    new_a = f"SELECT count(*) AS n FROM {p}agents` WHERE status <> 'archive' AND created_at >= {d.month_start()}"
    old_c = f"""SELECT count(DISTINCT CASE WHEN created_at >= current_timestamp() - INTERVAL 30 DAYS
                THEN conversation_id END) AS n30, count(DISTINCT CASE WHEN created_at < current_timestamp() -
                INTERVAL 30 DAYS AND created_at >= current_timestamp() - INTERVAL 60 DAYS THEN conversation_id END)
                AS p30 FROM {p}conversations`"""
    s30, s60 = d.since_days(30), d.since_days(60)
    new_c = f"""SELECT count(DISTINCT CASE WHEN created_at >= {s30} THEN conversation_id END) AS n30,
                count(DISTINCT CASE WHEN created_at < {s30} AND created_at >= {s60} THEN conversation_id END)
                AS p30 FROM {p}conversations`"""
    q = env.b.data.query
    assert q(old_a)["rows"] == q(new_a)["rows"] and q(old_c)["rows"] == q(new_c)["rows"]


def test_n3_display_name_equivalent(env):
    from backend.security import user_display_name
    assert user_display_name(env.w) == (env.w.current_user.me().display_name or "").strip()
