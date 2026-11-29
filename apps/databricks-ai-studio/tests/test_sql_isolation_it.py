"""R6 — intégration RÉELLE de l'isolation SQL (Delta, SQL Warehouse).

Ignorés par défaut. Lancement : DISCOVERY_IT=1 DATABRICKS_WAREHOUSE_ID=<id> pytest tests/test_sql_isolation_it.py
Écritures limitées à des tables jetables zz_r6_it_<aléa>_* (CREATE TABLE ... LIKE les tables réelles) supprimées
ensuite ; conversations, tool_calls et le schéma ne sont que lus.
"""
import datetime as dt
import os
import types
import uuid

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("DISCOVERY_IT") != "1", reason="intégration Databricks désactivée")

CAT = os.environ.get("AI_STUDIO_CATALOG", "dataops_dev")
SCH = os.environ.get("AI_STUDIO_SCHEMA", "ai_studio")

# Requête d'agrégats AVANT R6 (partie SELECT de l'ancien INSERT ... REPLACE WHERE), recopiée pour comparaison
OLD_KPI = """
WITH conv AS (
  SELECT to_date(created_at) AS jour, agent_id, count(DISTINCT conversation_id) AS conversations,
         count(DISTINCT user_name) AS utilisateurs, count_if(role = 'user') AS questions,
         count_if(role = 'assistant' AND latency_ms IS NOT NULL) AS reponses,
         avg(CASE WHEN role = 'assistant' THEN latency_ms END) AS latence_moy_ms,
         max(CASE WHEN role = 'assistant' THEN latency_ms END) AS latence_max_ms
  FROM {conv} WHERE to_date(created_at) >= date_sub(current_date(), {n}) GROUP BY ALL),
calls AS (
  SELECT to_date(created_at) AS jour, agent_id, count(*) AS appels_outils,
         count_if(status = 'succes') AS appels_succes, count_if(status = 'erreur') AS appels_erreur,
         count_if(status = 'refuse') AS appels_refuse, avg(duration_ms) AS duree_outil_moy_ms
  FROM {calls} WHERE to_date(created_at) >= date_sub(current_date(), {n}) GROUP BY ALL)
SELECT coalesce(c.jour, t.jour) AS jour, coalesce(c.agent_id, t.agent_id) AS agent_id,
       coalesce(c.conversations, 0) AS conversations, coalesce(c.utilisateurs, 0) AS utilisateurs,
       coalesce(c.questions, 0) AS questions, coalesce(c.reponses, 0) AS reponses,
       CAST(c.latence_moy_ms AS DOUBLE) AS latence_moy_ms, CAST(c.latence_max_ms AS BIGINT) AS latence_max_ms,
       coalesce(t.appels_outils, 0) AS appels_outils, coalesce(t.appels_succes, 0) AS appels_succes,
       coalesce(t.appels_erreur, 0) AS appels_erreur, coalesce(t.appels_refuse, 0) AS appels_refuse,
       CASE WHEN t.appels_outils > 0 THEN t.appels_succes / t.appels_outils END AS taux_succes_outils,
       CAST(t.duree_outil_moy_ms AS DOUBLE) AS duree_outil_moy_ms
FROM conv c FULL OUTER JOIN calls t ON c.jour = t.jour AND c.agent_id = t.agent_id"""


@pytest.fixture(scope="module")
def dp():
    from databricks.sdk import WorkspaceClient
    from backend.providers.databricks_data import DatabricksDataProvider
    from backend.sql_client import SqlClient
    return DatabricksDataProvider(SqlClient(WorkspaceClient(), os.environ["DATABRICKS_WAREHOUSE_ID"]))


@pytest.fixture()
def scratch(dp):
    """Tables jetables LIKE les réelles ; settings : jetables pour les écritures, réelles pour les lectures."""
    tag = f"zz_r6_it_{uuid.uuid4().hex[:8]}_"
    names = ("agent_kpi_daily", "domain_owners", "tools")
    for n in names:
        dp.execute(f"CREATE TABLE {dp.qualify(CAT, SCH, tag + n)} LIKE {dp.qualify(CAT, SCH, n)}")
    t = lambda n: dp.qualify(CAT, SCH, (tag + n) if n in names else n)          # noqa: E731
    s = types.SimpleNamespace(table=t, full_name=lambda n: f"{CAT}.{SCH}.{(tag + n) if n in names else n}",
                              team_admins=("admin@sncf.fr",), tool_admins=(), catalog=CAT, schema=SCH)
    try:
        yield s
    finally:
        for n in names:
            dp.execute(f"DROP TABLE IF EXISTS {dp.qualify(CAT, SCH, tag + n)}")


def _norm(rows):
    def f(v):
        return None if v is None else round(float(v), 6)
    keys = ("conversations", "utilisateurs", "questions", "reponses", "latence_moy_ms", "latence_max_ms",
            "appels_outils", "appels_succes", "appels_erreur", "appels_refuse", "taux_succes_outils",
            "duree_outil_moy_ms")
    return sorted((str(r["jour"])[:10], r["agent_id"], *(f(r.get(k)) for k in keys)) for r in rows)


def test_kpi_query_equivalent_to_pre_r6_sql_on_real_data(dp):
    from backend import agent_contracts as ac
    conv, calls = dp.qualify(CAT, SCH, "conversations"), dp.qualify(CAT, SCH, "tool_calls")
    old = dp.query(OLD_KPI.format(conv=conv, calls=calls, n=34), row_limit=6000)["rows"]
    new = dp.query(ac.kpi_window_query(conv, calls, dp.dialect), {"debut": ac.kpi_window_start(35).isoformat()},
                   row_limit=6000)["rows"]
    assert _norm(old) == _norm(new)
    pytest.it_kpi_rows = len(new)


def test_kpi_refresh_replaces_window_atomically_and_idempotently(dp, scratch):
    from backend import agent_contracts as ac
    repo = ac.ContractRepository(dp, scratch)
    kpi = scratch.table("agent_kpi_daily")
    old_day = (dt.date.today() - dt.timedelta(days=200)).isoformat()
    dp.execute(f"INSERT INTO {kpi} (jour, agent_id, computed_at) VALUES (CAST(:j AS DATE), 'hors_fenetre', "
               "current_timestamp())", {"j": old_day})
    n1 = repo.refresh_kpi(35)
    n2 = repo.refresh_kpi(35)                                            # idempotent
    got = dp.query(f"SELECT * FROM {kpi} WHERE agent_id <> 'hors_fenetre'", row_limit=6000)["rows"]
    assert n1 == n2 == len(got)
    conv, calls = dp.qualify(CAT, SCH, "conversations"), dp.qualify(CAT, SCH, "tool_calls")
    ref = dp.query(ac.kpi_window_query(conv, calls, dp.dialect), {"debut": ac.kpi_window_start(35).isoformat()},
                   row_limit=6000)["rows"]
    assert _norm(got) == _norm(ref)
    kept = dp.query(f"SELECT count(*) AS n FROM {kpi} WHERE agent_id = 'hors_fenetre'")["rows"][0]
    assert int(kept["n"]) == 1                                           # hors fenêtre : conservé (sémantique)
    drift = dp.query(f"SELECT max(abs(unix_timestamp(current_timestamp()) - unix_timestamp(computed_at))) AS d "
                     f"FROM {kpi} WHERE agent_id <> 'hors_fenetre'")["rows"][0]["d"]
    assert drift is None or int(drift) < 300


def test_domain_owners_replace_where_real(dp, scratch):
    from backend import publication as pub
    svc = pub.PublicationService(dp, scratch)
    tbl = scratch.table("domain_owners")
    svc.set_domain_owners("PTE", ["z@sncf.fr"], "admin@sncf.fr")
    svc.set_domain_owners("Supply Chain", ["a@sncf.fr", "b@sncf.fr"], "admin@sncf.fr")
    svc.set_domain_owners("Supply Chain", ["c@sncf.fr"], "admin@sncf.fr")
    rows = dp.query(f"SELECT domaine, email, added_by FROM {tbl} ORDER BY domaine, email")["rows"]
    assert [(r["domaine"], r["email"]) for r in rows] == [("PTE", "z@sncf.fr"), ("Supply Chain", "c@sncf.fr")]
    svc.set_domain_owners("Supply Chain", [], "admin@sncf.fr")
    rows = dp.query(f"SELECT domaine FROM {tbl}")["rows"]
    assert [r["domaine"] for r in rows] == ["PTE"]                       # les autres domaines sont intacts


def test_upsert_tool_real(dp, scratch):
    from backend.agent_repository import AgentRepository
    from backend.tool_registry import ToolSpec
    repo = AgentRepository(dp, scratch)
    spec = ToolSpec(tool_id="zz_r6", name="R6", category="sql", description="v1", input_schema={"type": "object"},
                    output_schema={}, executor="tools.sql_tools:run_sql", read_only=True)
    repo.upsert_tool(spec)
    spec.description = "v2"
    repo.upsert_tool(spec)
    rows = dp.query(f"SELECT tool_id, description, read_only, input_schema, updated_at FROM {scratch.table('tools')}")
    assert len(rows["rows"]) == 1 and rows["rows"][0]["description"] == "v2"
    assert str(rows["rows"][0]["read_only"]).lower() == "true" and rows["rows"][0]["updated_at"]
    assert [t.tool_id for t in repo.list_tools()] == ["zz_r6"]


def test_list_tables_details_matches_show_tables(dp):
    det = dp.list_tables(CAT, SCH, details=True)
    plain = dp.list_tables(CAT, SCH)
    assert {t["name"] for t in plain} <= {t["name"] for t in det}
    gares = next(t for t in det if t["name"] == "data_gares_de_voyageurs")
    cols = {c["name"] for c in gares["columns"]}
    assert {"latitude", "longitude"} <= cols and gares["full_name"] == f"{CAT}.{SCH}.data_gares_de_voyageurs"


def test_discover_real_via_provider(dp):
    from backend import transformation as T
    d = T.discover(T.provider_lister(dp), dp, CAT, SCH, prefix=None, tables=["data_gares_de_voyageurs"],
                   tags=T.provider_tags(dp))
    t = d["tables"][0]
    assert t["table"] == f"{CAT}.{SCH}.data_gares_de_voyageurs" and t["lignes"] == 2792 and "erreur" not in t
