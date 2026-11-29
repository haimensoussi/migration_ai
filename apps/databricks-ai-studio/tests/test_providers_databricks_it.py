"""R2 — tests d'intégration RÉELS des adaptateurs Databricks (SQL Warehouse + endpoint de modèle).

Ignorés par défaut. Lancement : DISCOVERY_IT=1 DATABRICKS_WAREHOUSE_ID=<id> pytest tests/test_providers_databricks_it.py
Identité = celle du client Databricks courant (droits Unity Catalog appliqués). Écritures limitées à une table de
test jetable zz_r2_it_<aléa> créée puis supprimée par le test ; aucune table métier n'est écrite.
"""
import datetime as dt
import decimal
import json
import os
import uuid

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("DISCOVERY_IT") != "1", reason="intégration Databricks désactivée")

CAT = os.environ.get("AI_STUDIO_CATALOG", "dataops_dev")
SCH = os.environ.get("AI_STUDIO_SCHEMA", "ai_studio")
MODEL = os.environ.get("AI_STUDIO_DEFAULT_MODEL", "databricks-claude-sonnet-4-6")


@pytest.fixture(scope="module")
def ws():
    from databricks.sdk import WorkspaceClient
    return WorkspaceClient()


@pytest.fixture(scope="module")
def dp(ws):
    from backend.providers.databricks_data import DatabricksDataProvider
    from backend.sql_client import SqlClient
    return DatabricksDataProvider(SqlClient(ws, os.environ["DATABRICKS_WAREHOUSE_ID"]))


@pytest.fixture(scope="module")
def lp(ws):
    from backend.model_client import ModelClient
    from backend.providers.databricks_llm import DatabricksLLMProvider
    return DatabricksLLMProvider(ModelClient(ws))


@pytest.fixture()
def table(dp):
    name = f"{CAT}.{SCH}.zz_r2_it_{uuid.uuid4().hex[:8]}"
    dp.execute(f"CREATE TABLE {dp.qualify(*name.split('.'))} (id STRING NOT NULL, dom STRING, n BIGINT, ok BOOLEAN, "
               "ts TIMESTAMP, jour DATE, montant DECIMAL(10,2)) USING DELTA")
    dp.execute(f"ALTER TABLE {dp.qualify(*name.split('.'))} ADD CONSTRAINT n_positif CHECK (n IS NULL OR n >= 0)")
    try:
        yield name
    finally:
        dp.execute(f"DROP TABLE IF EXISTS {dp.qualify(*name.split('.'))}")


def _all(dp, table):
    return dp.query(f"SELECT * FROM {dp.qualify(*table.split('.'))} ORDER BY id")["rows"]


# --- Identité, lecture, métadonnées --------------------------------------------------------------------------------
def test_identity_is_the_calling_user(ws, dp):
    assert dp.current_user() == ws.current_user.me().user_name


def test_metadata_real(dp):
    from backend import providers as P
    assert CAT in dp.list_catalogs() and SCH in dp.list_schemas(CAT)
    assert "agents" in {t["name"] for t in dp.list_tables(CAT, SCH)}
    cols = {c["name"] for c in dp.describe_table(f"{CAT}.{SCH}.agents")}
    assert {"agent_id", "status"} <= cols
    try:
        assert isinstance(dp.column_tags(f"{CAT}.{SCH}.agents"), dict)
    except P.DataPermissionError:
        pass   # droits sur information_schema.column_tags absents : erreur normalisée attendue


def test_errors_real(dp):
    from backend import providers as P
    with pytest.raises(P.DataNotFound):
        dp.query(f"SELECT * FROM {CAT}.{SCH}.zz_table_inexistante_r2")
    with pytest.raises(P.DataPermissionError):
        dp.query("SELECT * FROM system.billing.usage LIMIT 1")      # pas d'USE CATALOG system (anomalie A07)
    with pytest.raises(P.DataError):
        dp.query("SELEC 1")


# --- Persistance et atomicité --------------------------------------------------------------------------------------
def test_upsert_insert_update_and_types(dp, table):
    rows = [{"id": "a", "dom": "d1", "n": 1, "ok": True, "ts": dt.datetime(2026, 11, 27, 21, 0, 5),
             "jour": dt.date(2026, 11, 27), "montant": decimal.Decimal("12.34")},
            {"id": "b", "dom": "d1", "n": None, "ok": None, "ts": None, "jour": None, "montant": None}]
    assert dp.upsert(table, rows, keys=["id"]) == 2
    got = _all(dp, table)
    assert [r["id"] for r in got] == ["a", "b"]
    assert got[0]["n"] == "1" and got[0]["ok"] == "true" and got[0]["jour"] == "2026-11-27"
    assert got[0]["montant"] == "12.34" and got[0]["ts"].startswith("2026-11-27T21:00:05")
    assert got[1]["n"] is None
    dp.upsert(table, [{"id": "a", "dom": "d1", "n": 5}, {"id": "c", "dom": "d2", "n": 7}], keys=["id"],
              update_columns=["n"])
    got = {r["id"]: r for r in _all(dp, table)}
    assert set(got) == {"a", "b", "c"} and got["a"]["n"] == "5" and got["a"]["ok"] == "true" and got["c"]["n"] == "7"


def test_upsert_is_all_or_nothing(dp, table):
    from backend import providers as P
    dp.upsert(table, [{"id": "a", "n": 1}], keys=["id"])
    before = _all(dp, table)
    with pytest.raises(P.DataError):     # 2e ligne viole la contrainte : rien n'est écrit
        dp.upsert(table, [{"id": "a", "n": 2}, {"id": "z", "n": -1}], keys=["id"])
    with pytest.raises(P.DataError):     # valeur non convertible : échec (FAILFAST), pas de NULL silencieux
        dp.upsert(table, [{"id": "a", "n": 3}, {"id": "y", "n": "abc"}], keys=["id"])
    assert _all(dp, table) == before


def test_replace_where_equality_delete_and_range(dp, table):
    from backend import providers as P
    dp.upsert(table, [{"id": "a", "dom": "d1", "jour": dt.date(2026, 11, 1)},
                      {"id": "b", "dom": "d1", "jour": dt.date(2026, 11, 2)},
                      {"id": "c", "dom": "d2", "jour": dt.date(2026, 10, 1)}], keys=["id"])
    assert dp.replace_where(table, {"dom": "d1"}, [{"id": "x", "dom": "d1", "n": 9}]) == 1
    assert [(r["id"], r["dom"]) for r in _all(dp, table)] == [("c", "d2"), ("x", "d1")]   # d2 intact
    assert dp.replace_where(table, {"dom": "d1"}, []) == 0
    assert [r["id"] for r in _all(dp, table)] == ["c"]
    dp.replace_where(table, {"jour": (">=", dt.date(2026, 10, 1))},
                     [{"id": "k1", "dom": "kpi", "jour": dt.date(2026, 10, 15)}])
    assert [r["id"] for r in _all(dp, table)] == ["k1"]
    before = _all(dp, table)
    with pytest.raises(P.DataError):     # ligne hors fenêtre : Delta refuse toute l'instruction
        dp.replace_where(table, {"jour": (">=", dt.date(2026, 10, 1))},
                         [{"id": "k2", "dom": "kpi", "jour": dt.date(2026, 10, 20)},
                          {"id": "old", "dom": "kpi", "jour": dt.date(2020, 1, 1)}])
    assert _all(dp, table) == before


# --- Modèles --------------------------------------------------------------------------------------------------------
def test_llm_chat_stream_usage(lp):
    from backend import providers as P
    msgs = [{"role": "user", "content": "Réponds uniquement par le mot OK."}]
    r = lp.chat(MODEL, msgs, max_tokens=20)
    assert "OK" in r["message"]["content"] and r["usage"]["total_tokens"] > 0
    seen = []
    r2 = P.check_chat_result(lp.chat_stream(MODEL, msgs, max_tokens=20, on_text=seen.append))
    assert "".join(seen) == r2["message"]["content"] and r2["usage"]["total_tokens"] > 0
    assert MODEL in {m["name"] for m in lp.list_models()}


def test_llm_tool_calling(lp):
    tools = [{"type": "function", "function": {"name": "list_tables", "description": "Liste les tables d'un schéma",
              "parameters": {"type": "object", "properties": {"schema": {"type": "string"}}, "required": ["schema"]}}}]
    r = lp.chat(MODEL, [{"role": "user", "content": "Appelle l'outil list_tables pour le schéma ai_studio."}],
                tools=tools, max_tokens=200)
    calls = r["message"].get("tool_calls") or []
    assert calls and calls[0]["function"]["name"] == "list_tables"
    assert json.loads(calls[0]["function"]["arguments"]).get("schema") == "ai_studio"


def test_llm_structured_output(lp):
    fmt = {"type": "json_schema", "json_schema": {"name": "verdict", "strict": True, "schema": {
        "type": "object", "properties": {"statut": {"type": "string", "enum": ["ok", "ko"]}, "score": {"type": "integer"}},
        "required": ["statut", "score"], "additionalProperties": False}}}
    r = lp.chat(MODEL, [{"role": "user", "content": "Donne un verdict ok avec un score de 7."}], max_tokens=100,
                response_format=fmt)
    data = json.loads(r["message"]["content"])
    assert data["statut"] in ("ok", "ko") and isinstance(data["score"], int)


def test_llm_unknown_endpoint_is_normalised(lp):
    from backend import providers as P
    with pytest.raises(P.LLMError):
        lp.chat("databricks-endpoint-inexistant-r2", [{"role": "user", "content": "?"}], max_tokens=5)
