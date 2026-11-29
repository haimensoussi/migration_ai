"""R2 — adaptateurs Databricks : conformité au contrat, SQL généré, erreurs, identité, capacités, atomicité.

Sans réseau : SqlClient / ModelClient sont remplacés par des doubles qui enregistrent les appels.
"""
import datetime as dt
import json

import pytest

from backend import providers as P
from backend.providers.databricks_data import MAX_WRITE_ROWS, DatabricksDataProvider, classify_error
from backend.providers.databricks_llm import DatabricksLLMProvider, classify_error as llm_classify

TYPES = [("id", "string"), ("n", "bigint"), ("ok", "boolean"), ("ts", "timestamp"), ("jour", "date"),
         ("montant", "decimal(10,2)")]


class FakeSql:
    def __init__(self, fail=None, types=TYPES):
        self.calls, self.fail, self.types = [], fail, types

    def query(self, statement, params=None, row_limit=None):
        self.calls.append((statement, params))
        if self.fail:
            raise self.fail
        s = statement.strip().upper()
        if s.startswith("DESCRIBE"):
            rows = [{"col_name": n, "data_type": t, "comment": None} for n, t in self.types] + \
                   [{"col_name": "", "data_type": "", "comment": ""}, {"col_name": "# Partition", "data_type": ""}]
            return {"columns": ["col_name", "data_type", "comment"], "rows": rows, "truncated": False, "types": {}}
        if s.startswith("SHOW CATALOGS"):
            return _res([{"catalog": "dataops_dev"}, {"catalog": "main"}])
        if s.startswith("SHOW SCHEMAS"):
            return _res([{"databaseName": "ai_studio"}])
        if s.startswith("SHOW TABLES"):
            return _res([{"database": "ai_studio", "tableName": "agents", "isTemporary": "false"},
                         {"database": "", "tableName": "tmp_v", "isTemporary": "true"}])
        if "COLUMN_TAGS" in s:
            return _res([{"column_name": "email", "tag_name": "pii", "tag_value": "oui"},
                         {"column_name": "email", "tag_name": "classe", "tag_value": None}])
        if "CURRENT_USER()" in s:
            return _res([{"u": "agent@sncf.fr"}])
        return _res([])

    def execute(self, statement, params=None):
        self.query(statement, params)

    def last(self):
        return self.calls[-1]


def _res(rows):
    cols = list(rows[0]) if rows else []
    return {"columns": cols, "rows": rows, "truncated": False, "types": {c: "STRING" for c in cols}}


class FakeModel:
    def __init__(self, fail=None, message=None):
        self.calls, self.fail = [], fail
        self.message = message or {"role": "assistant", "content": "OK"}

    def list_chat_endpoints(self):
        return [{"name": "databricks-claude-sonnet-4-6", "task": "llm/v1/chat"}, {"name": "mon-agent", "task": "llm/v1/chat"}]

    def chat(self, endpoint, messages, tools=None, temperature=None, max_tokens=8192, response_format=None):
        self.calls.append(("chat", endpoint, tools, max_tokens, response_format))
        if self.fail:
            raise self.fail
        return {"message": self.message, "usage": {"prompt_tokens": 17, "completion_tokens": 4, "flag": True},
                "finish_reason": "stop"}

    def chat_stream(self, endpoint, messages, tools=None, temperature=None, max_tokens=8192, on_text=None,
                    response_format=None):
        self.calls.append(("stream", endpoint, tools, max_tokens, response_format))
        if self.fail:
            raise self.fail
        if on_text:
            on_text("O"), on_text("K")
        return {"message": self.message, "usage": {"input_tokens": 3, "output_tokens": 2}, "finish_reason": "stop"}


# --- Contrat ----------------------------------------------------------------------------------------------------
def test_adapters_satisfy_contracts():
    assert isinstance(DatabricksDataProvider(FakeSql()), P.DataProvider)
    assert isinstance(DatabricksLLMProvider(FakeModel()), P.LLMProvider)
    caps = DatabricksDataProvider(FakeSql()).capabilities
    assert caps.dialect == "databricks" and caps.native_upsert and caps.native_replace_where and caps.column_tags
    assert caps.extras["atomic_writes"] and caps.extras["max_write_rows"] == MAX_WRITE_ROWS


def test_adapters_require_an_existing_client_and_never_build_one():
    with pytest.raises(P.DataError):
        DatabricksDataProvider(None)
    with pytest.raises(P.LLMError):
        DatabricksLLMProvider(None)
    import backend.providers.databricks_data as dd, backend.providers.databricks_llm as dl
    for mod in (dd, dl):
        src = open(mod.__file__, encoding="utf-8").read()
        assert "WorkspaceClient" not in src and "import databricks" not in src and "app_client" not in src


# --- Lecture, métadonnées, identité ---------------------------------------------------------------------------
def test_query_delegates_unchanged_and_result_is_contract_shaped():
    sql = FakeSql()
    dp = DatabricksDataProvider(sql)
    r = dp.query("SELECT :a AS x", {"a": 1}, row_limit=5)
    assert sql.last() == ("SELECT :a AS x", {"a": 1}) and P.check_query_result(r)


def test_metadata_methods():
    dp = DatabricksDataProvider(FakeSql())
    assert dp.list_catalogs() == ["dataops_dev", "main"]
    assert dp.list_schemas("dataops_dev") == ["ai_studio"]
    assert dp.list_tables("dataops_dev", "ai_studio") == [
        {"catalog": "dataops_dev", "schema": "ai_studio", "name": "agents", "full_name": "dataops_dev.ai_studio.agents"}]
    cols = dp.describe_table("dataops_dev.ai_studio.agents")
    assert [c["name"] for c in cols] == [n for n, _ in TYPES]          # s'arrête avant les sections # ...
    assert dp.column_tags("dataops_dev.ai_studio.Agents") == {"email": {"pii": "oui", "classe": ""}}


def test_column_tags_query_is_parameterised():
    sql = FakeSql()
    DatabricksDataProvider(sql).column_tags("dataops_dev.ai_studio.agents")
    stmt, params = sql.last()
    assert "`dataops_dev`.information_schema.column_tags" in stmt and params == {"s": "ai_studio", "t": "agents"}


def test_current_user_from_identity_or_sql():
    assert DatabricksDataProvider(FakeSql(), user="x@sncf.fr").current_user() == "x@sncf.fr"
    sql = FakeSql()
    dp = DatabricksDataProvider(sql)
    assert dp.current_user() == "agent@sncf.fr" and dp.current_user() == "agent@sncf.fr"
    assert sum("current_user()" in c[0] for c in sql.calls) == 1        # mis en cache


@pytest.mark.parametrize("bad", ["agents", "a.b.c;DROP", "a.`b`.c", "a.b c.d"])
def test_names_validated_before_any_sql(bad):
    sql = FakeSql()
    with pytest.raises(P.DataError):
        DatabricksDataProvider(sql).describe_table(bad)
    assert sql.calls == []


def test_qualify():
    dp = DatabricksDataProvider(FakeSql())
    assert dp.qualify("dataops_dev", "ai_studio", "agents") == "`dataops_dev`.`ai_studio`.`agents`"
    for bad in ((), ("a`b",), ("a", "b;c")):
        with pytest.raises(P.DataError):
            dp.qualify(*bad)


# --- Erreurs normalisées -----------------------------------------------------------------------------------------
class PermissionDenied(Exception):   # même nom que l'erreur du SDK
    pass


@pytest.mark.parametrize("exc,expected", [
    (P.DataError("[INSUFFICIENT_PERMISSIONS] Insufficient privileges: User does not have USE SCHEMA"), P.DataPermissionError),
    (P.DataError("PERMISSION_DENIED: User does not have SELECT on table"), P.DataPermissionError),
    (PermissionDenied("no CAN_USE on warehouse"), P.DataPermissionError),
    (P.DataError("[TABLE_OR_VIEW_NOT_FOUND] The table or view `x` cannot be found"), P.DataNotFound),
    (P.DataError("[SCHEMA_NOT_FOUND] schema absent"), P.DataNotFound),
    (P.DataTimeout("Requête annulée après 120 s"), P.DataTimeout),
    (P.DataError("[PARSE_SYNTAX_ERROR] Syntax error"), P.DataError),
    (ConnectionError("réseau"), P.DataError),
])
def test_data_errors_are_normalised(exc, expected):
    sql = FakeSql(fail=exc)
    with pytest.raises(expected) as ei:
        DatabricksDataProvider(sql).query("SELECT 1")
    assert type(ei.value) is expected and (ei.value.__cause__ is exc or ei.value is exc)


def test_legacy_sql_errors_are_normalised_errors():
    from backend.sql_client import SqlError, SqlTimeout
    assert issubclass(SqlError, P.DataError) and issubclass(SqlTimeout, P.DataTimeout)
    assert issubclass(SqlTimeout, SqlError) and issubclass(SqlError, RuntimeError)
    assert isinstance(classify_error(SqlTimeout("t")), P.DataTimeout)
    assert type(classify_error(SqlError("PERMISSION_DENIED: x"))) is P.DataPermissionError


# --- upsert : une seule instruction MERGE, paramétrée, typée -------------------------------------------------------
ROWS = [{"id": "a", "n": 1, "ts": dt.datetime(2026, 11, 27, 21, 0), "montant": __import__("decimal").Decimal("1.50")},
        {"id": "b", "n": None, "ts": None, "montant": None}]


def test_upsert_single_atomic_merge():
    sql = FakeSql()
    n = DatabricksDataProvider(sql).upsert("dataops_dev.ai_studio.t", ROWS, keys=["id"])
    writes = [c for c in sql.calls if not c[0].startswith("DESCRIBE")]
    assert n == 2 and len(writes) == 1                                   # un seul ordre d'écriture
    stmt, params = writes[0]
    assert stmt.startswith("MERGE INTO `dataops_dev`.`ai_studio`.`t` AS t USING (SELECT")
    assert "ON t.`id` = s.`id`" in stmt and "UPDATE SET t.`n` = s.`n`, t.`ts` = s.`ts`, t.`montant` = s.`montant`" in stmt
    assert ("from_json(:dp_rows, 'ARRAY<STRUCT<`id`: string, `n`: bigint, `ts`: timestamp, `montant`: decimal(10,2)>>', "
            "map('mode', 'FAILFAST'))") in stmt
    assert list(params) == ["dp_rows"]
    payload = json.loads(params["dp_rows"])
    assert payload[0] == {"id": "a", "n": 1, "ts": "2026-11-27T21:00:00", "montant": "1.50"} and payload[1]["n"] is None


def test_upsert_update_columns_and_insert_only():
    sql = FakeSql()
    DatabricksDataProvider(sql).upsert("c.s.t", ROWS, keys=["id"], update_columns=["n"])
    assert "UPDATE SET t.`n` = s.`n` WHEN NOT" in sql.last()[0]
    DatabricksDataProvider(sql).upsert("c.s.t", ROWS, keys=["id"], update_columns=[])
    assert "WHEN MATCHED" not in sql.last()[0]


@pytest.mark.parametrize("rows,keys,upd", [
    (ROWS, [], None),                                                      # pas de clé
    (ROWS, ["absent"], None),                                              # clé absente
    ([{"id": "a"}, {"id": "a"}], ["id"], None),                            # doublon dans le lot
    ([{"id": None}], ["id"], None),                                        # clé nulle
    ([{"id": "a", "n": 1}, {"id": "b"}], ["id"], None),                    # colonnes hétérogènes
    ([{"id": "a", "x; DROP TABLE t": 1}], ["id"], None),                  # injection par nom de colonne
    ([{"id": "a", "inconnue": 1}], ["id"], None),                         # colonne inconnue de la table
    (ROWS, ["id"], ["id"]),                                                # clé dans update_columns
    ([{"id": "a", "blob": b"x"}], ["id"], None),                          # type non transmissible (colonne inconnue)
])
def test_upsert_refuses_before_writing(rows, keys, upd):
    sql = FakeSql()
    with pytest.raises(P.DataError):
        DatabricksDataProvider(sql).upsert("c.s.t", rows, keys=keys, update_columns=upd)
    assert not [c for c in sql.calls if c[0].startswith("MERGE")]


def test_write_size_limit_refuses_instead_of_splitting():
    sql = FakeSql()
    rows = [{"id": str(i)} for i in range(MAX_WRITE_ROWS + 1)]
    with pytest.raises(P.DataError, match="atomicité"):
        DatabricksDataProvider(sql).upsert("c.s.t", rows, keys=["id"])
    assert not [c for c in sql.calls if c[0].startswith("MERGE")]


def test_values_never_concatenated_into_sql():
    sql = FakeSql()
    evil = "x'); DROP TABLE agents; --"
    DatabricksDataProvider(sql).upsert("c.s.t", [{"id": evil}], keys=["id"])
    stmt, params = sql.last()
    assert evil not in stmt and evil in json.loads(params["dp_rows"])[0]["id"]


def test_unexpected_column_type_is_refused():
    sql = FakeSql(types=[("id", "string'); DROP")])
    with pytest.raises(P.DataError, match="Type"):
        DatabricksDataProvider(sql).upsert("c.s.t", [{"id": "a"}], keys=["id"])


# --- replace_where (E4) : prédicat structuré, une seule instruction ----------------------------------------------
def test_replace_where_equality_like_publication():
    sql = FakeSql()
    n = DatabricksDataProvider(sql).replace_where("c.s.t", {"id": "dom"}, [{"id": "dom", "n": 1}, {"id": "dom", "n": 2}])
    stmt, params = sql.last()
    assert n == 2 and stmt.startswith("INSERT INTO `c`.`s`.`t` REPLACE WHERE `id` = CAST(:dp_m0 AS string) SELECT")
    assert "CAST(NULL AS boolean) AS `ok`" in stmt                       # colonnes absentes : NULL typé
    assert params["dp_m0"] == "dom" and len(json.loads(params["dp_rows"])) == 2
    assert len([c for c in sql.calls if not c[0].startswith("DESCRIBE")]) == 1


def test_replace_where_empty_rows_is_single_delete():
    sql = FakeSql()
    assert DatabricksDataProvider(sql).replace_where("c.s.t", {"id": "dom"}, []) == 0
    assert sql.last() == ("DELETE FROM `c`.`s`.`t` WHERE `id` = CAST(:dp_m0 AS string)", {"dp_m0": "dom"})


def test_replace_where_operators_cover_date_window():
    sql = FakeSql()
    DatabricksDataProvider(sql).replace_where(
        "c.s.t", {"jour": (">=", dt.date(2026, 11, 1)), "id": ("in", ["a", "b"]), "ok": None}, [])
    stmt, params = sql.last()
    assert "`jour` >= CAST(:dp_m0 AS date)" in stmt and "`id` IN (CAST(:dp_m1_0 AS string), CAST(:dp_m1_1 AS string))" in stmt
    assert "`ok` IS NULL" in stmt and params == {"dp_m0": "2026-11-01", "dp_m1_0": "a", "dp_m1_1": "b"}


@pytest.mark.parametrize("match,rows", [
    ({}, []),                                                              # prédicat vide : toute la table
    ({"id": ("LIKE", "a%")}, []),                                          # opérateur non autorisé
    ({"id": ("in", [])}, []),
    ({"inconnue": 1}, []),
    ({"n": (">", None)}, []),
    ({"id": "dom"}, [{"id": "autre", "n": 1}]),                            # ligne hors prédicat
    ({"id": "dom"}, [{"n": 1}]),                                           # colonne de prédicat absente
])
def test_replace_where_refuses_before_writing(match, rows):
    sql = FakeSql()
    with pytest.raises(P.DataError):
        DatabricksDataProvider(sql).replace_where("c.s.t", match, rows)
    assert all(c[0].startswith("DESCRIBE") for c in sql.calls)


# --- LLM : E1, E2, erreurs, jetons --------------------------------------------------------------------------------
def test_llm_model_name_is_passed_as_endpoint_E1():
    fm = FakeModel()
    r = DatabricksLLMProvider(fm).chat("databricks-claude-sonnet-4-6", [{"role": "user", "content": "?"}])
    assert fm.calls[0][:2] == ("chat", "databricks-claude-sonnet-4-6") and P.check_chat_result(r)
    assert r["usage"] == {"prompt_tokens": 17, "completion_tokens": 4, "total_tokens": 21}


def test_llm_capabilities_and_structured_output_E2():
    lp = DatabricksLLMProvider(FakeModel(), overrides={"mon-agent-json": P.LLMCapabilities(structured_output=True)})
    assert lp.capabilities("databricks-claude-sonnet-4-6").structured_output
    assert not lp.capabilities("mon-agent").structured_output and lp.capabilities("mon-agent-json").structured_output
    fmt = {"type": "json_schema", "json_schema": {"name": "r", "schema": {"type": "object"}}}
    with pytest.raises(P.CapabilityNotSupported):
        lp.chat("mon-agent", [], response_format=fmt)
    lp.chat("databricks-claude-sonnet-4-6", [], response_format=fmt)
    assert lp._client.calls[-1][4] == fmt
    lp.chat("databricks-claude-sonnet-4-6", [])
    assert lp._client.calls[-1][4] is None                                # absent = comportement historique


def test_llm_tool_calling_capability_and_token_cap():
    lp = DatabricksLLMProvider(FakeModel(), overrides={"sans-outils": P.LLMCapabilities(tool_calling=False,
                                                                                         max_output_tokens=100)})
    with pytest.raises(P.CapabilityNotSupported):
        lp.chat("sans-outils", [], tools=[{"type": "function"}])
    lp.chat("sans-outils", [], max_tokens=5000)
    assert lp._client.calls[-1][3] == 100


def test_llm_streaming_relays_text_and_falls_back_without_capability():
    fm, seen = FakeModel(), []
    lp = DatabricksLLMProvider(fm, overrides={"no-stream": P.LLMCapabilities(streaming=False)})
    r = lp.chat_stream("databricks-x", [], on_text=seen.append)
    assert seen == ["O", "K"] and r["usage"] == {"prompt_tokens": 3, "completion_tokens": 2, "total_tokens": 5}
    seen.clear()
    lp.chat_stream("no-stream", [], on_text=seen.append)
    assert seen == ["OK"] and fm.calls[-1][0] == "chat"


def test_llm_list_models():
    assert DatabricksLLMProvider(FakeModel()).list_models() == [
        {"name": "databricks-claude-sonnet-4-6", "task": "chat"}, {"name": "mon-agent", "task": "chat"}]


@pytest.mark.parametrize("msg,expected", [
    ("Appel du modèle x en échec : PERMISSION_DENIED: User does not have permission to query", P.LLMPermissionError),
    ("HTTP 403", P.LLMPermissionError),
    ("Appel du modèle x en échec : REQUEST_LIMIT_EXCEEDED", P.LLMRateLimited),
    ("HTTP 429", P.LLMRateLimited),
    ("Read timed out", P.LLMTimeout),
    ("Réponse vide du modèle x.", P.LLMError),
])
def test_llm_errors_are_normalised(msg, expected):
    from backend.model_client import ModelError
    exc = ModelError(msg)
    with pytest.raises(expected) as ei:
        DatabricksLLMProvider(FakeModel(fail=exc)).chat("databricks-x", [])
    assert type(ei.value) is expected and ei.value.__cause__ is exc
    assert issubclass(ModelError, P.LLMError)


def test_llm_malformed_tool_call_is_rejected():
    bad = {"role": "assistant", "content": "", "tool_calls": [{"id": "1", "function": {"name": "t", "arguments": "{x"}}]}
    with pytest.raises(P.LLMError):
        DatabricksLLMProvider(FakeModel(message=bad)).chat("databricks-x", [])


def test_missing_model_is_refused():
    with pytest.raises(P.LLMError):
        DatabricksLLMProvider(FakeModel()).chat("", [])
    assert llm_classify(P.CapabilityNotSupported("x")).__class__ is P.CapabilityNotSupported


# --- ModelClient : ajout response_format sans changement du comportement historique --------------------------------
class FakeApi:
    def __init__(self):
        self.bodies = []

    def do(self, method, path, body=None):
        self.bodies.append(body)
        return {"choices": [{"message": {"content": "OK"}, "finish_reason": "stop"}], "usage": {}}


def test_model_client_body_unchanged_without_response_format():
    from backend.model_client import ModelClient
    w = type("W", (), {"api_client": FakeApi()})()
    mc = ModelClient(w)
    mc.chat("ep", [{"role": "user", "content": "?"}], max_tokens=10)
    assert w.api_client.bodies[-1] == {"messages": [{"role": "user", "content": "?"}], "max_tokens": 10}
    mc.chat("ep", [], response_format={"type": "json_object"})
    assert w.api_client.bodies[-1]["response_format"] == {"type": "json_object"}
