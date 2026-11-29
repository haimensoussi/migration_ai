"""R10 — Contrats des fournisseurs de test InMemoryDataProvider (SQLite) et MockLLMProvider (scripté)."""
import pytest

from backend.providers import factory as F
from backend.providers.data import DataProvider, check_query_result
from backend.providers.errors import CapabilityNotSupported, DataError, DataNotFound, DataPermissionError, LLMError
from backend.providers.llm import LLMProvider
from backend.providers.memory_data import SQLITE, InMemoryDataProvider, MemoryDatabase, split_statements
from backend.providers.memory_llm import MockLLMProvider, call_tool, say

T = "dataops_dev.ai_studio.data_t"
CFG = "dataops_dev.ai_studio.cfg"


@pytest.fixture
def db():
    d = MemoryDatabase()
    d.load_rows(T, [{"id": 1, "nom": "a", "v": 1.5}, {"id": 2, "nom": "b", "v": 2.5}], "table de test")
    assert d.load_script("CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.cfg (k STRING NOT NULL COMMENT 'clé', "
                         "v STRING, CONSTRAINT cfg_pk PRIMARY KEY (k)) COMMENT 'config'") == []
    d.grant("u@sncf.fr", "dataops_dev.ai_studio.data_*")
    d.grant("app", CFG)
    return d


def test_protocol_and_capabilities(db):
    dp = InMemoryDataProvider(db, "u@sncf.fr")
    assert isinstance(dp, DataProvider)
    assert dp.dialect is SQLITE and dp.capabilities.dialect == "sqlite"
    assert dp.capabilities.native_upsert is False and dp.capabilities.column_tags is False
    assert dp.current_user() == "u@sncf.fr"


def test_query_three_part_names_backticks_and_params(db):
    dp = InMemoryDataProvider(db, "u@sncf.fr")
    r = dp.query("SELECT nom FROM `dataops_dev`.`ai_studio`.`data_t` WHERE id = :i", {"i": 2})
    check_query_result(r)
    assert r["rows"] == [{"nom": "b"}]
    r = dp.query(f"SELECT * FROM {T} ORDER BY id", row_limit=1)
    assert r["truncated"] is True and len(r["rows"]) == 1
    assert db.journal[-1]["adaptations"] == ["nom_trois_parties"]


def test_permission_denied_and_not_found(db):
    dp = InMemoryDataProvider(db, "u@sncf.fr")
    with pytest.raises(DataPermissionError):
        dp.query(f"SELECT * FROM {CFG}")
    with pytest.raises(DataNotFound):
        InMemoryDataProvider(db, "x", superuser=True).query("SELECT * FROM dataops_dev.ai_studio.absente")
    assert db.journal[-2]["statut"] == "refus"


def test_databricks_only_sql_fails_loudly(db):
    """Aucune réponse programmée : le SQL propre à Databricks échoue et est journalisé (inventaire R10)."""
    app = InMemoryDataProvider(db, "app")
    with pytest.raises(DataError):
        app.execute(f"INSERT INTO {CFG} (k, v) VALUES ('a', from_json('{{}}', 'map<string,string>'))")
    with pytest.raises(DataError):    # V0.3 : MERGE mono-ligne traduit ; MERGE depuis une table reste refusé
        app.execute(f"MERGE INTO {CFG} t USING {CFG} s ON t.k = s.k "
                    "WHEN NOT MATCHED THEN INSERT (k) VALUES (s.k)")
    assert [j["statut"] for j in db.journal[-2:]] == ["echec", "echec"]
    assert db.journal[-1]["appelant"].startswith("tests/")


def test_metadata(db):
    dp = InMemoryDataProvider(db, "u@sncf.fr")
    assert dp.list_catalogs() == ["dataops_dev"] and dp.list_schemas("dataops_dev") == ["ai_studio"]
    t = dp.list_tables("dataops_dev", "ai_studio", details=True)
    assert [x["name"] for x in t] == ["data_t"] and t[0]["comment"] == "table de test"
    app = InMemoryDataProvider(db, "app")
    cols = app.describe_table(CFG)
    assert [c["name"] for c in cols] == ["k", "v"] and cols[0]["comment"] == "clé" and cols[0]["type"] == "text"
    assert app.list_tables("dataops_dev", "ai_studio")[0]["comment"] == "config"
    with pytest.raises(CapabilityNotSupported):
        dp.column_tags(T)


def test_upsert_and_replace_where_atomic(db):
    app = InMemoryDataProvider(db, "app")
    assert app.upsert(CFG, [{"k": "a", "v": "1"}, {"k": "b", "v": "2"}], ["k"]) == 2
    app.upsert(CFG, [{"k": "a", "v": "9"}], ["k"])
    assert app.query(f"SELECT v FROM {CFG} WHERE k = 'a'")["rows"] == [{"v": "9"}]   # STRING -> TEXT : '9' reste texte
    with pytest.raises(DataError):
        app.upsert(CFG, [{"k": "c", "v": "1"}, {"k": "c", "v": "2"}], ["k"])
    with pytest.raises(DataError):
        app.replace_where(CFG, {}, [])
    with pytest.raises(DataError):   # ligne hors prédicat : rien n'est écrit
        app.replace_where(CFG, {"k": "a"}, [{"k": "z", "v": "0"}])
    assert app.replace_where(CFG, {"k": ("in", ["a", "b"])}, [{"k": "a", "v": "x"}]) == 1
    assert app.query(f"SELECT k, v FROM {CFG} ORDER BY k")["rows"] == [{"k": "a", "v": "x"}]


def test_sqlite_dialect_fragments_run(db):
    dp = InMemoryDataProvider(db, "u@sncf.fr")
    d = dp.dialect
    lit = "'2026-01-02 10:00:00'"
    sql = (f"SELECT {d.count_if('v > 2')} AS n, {d.approx_distinct('nom')} AS dn, {d.as_text('id')} AS t, "
           f"{d.date_of(lit)} AS j, {d.since_days(7)} AS s, {d.days_ago_date(1)} AS a, {d.month_start()} AS m FROM {T}")
    r = dp.query(sql)["rows"][0]
    assert r["n"] == 1 and r["dn"] == 2 and r["j"] == "2026-01-02"


def test_split_statements_ignores_semicolons_in_literals_and_comments():
    assert split_statements("SELECT 'a;b'; -- c'est ; un commentaire\nSELECT 2;") == ["SELECT 'a;b'", "SELECT 2"]


def test_ddl_add_columns_adapted_and_logged(db):
    assert db.load_script(f"ALTER TABLE {CFG} ADD COLUMNS (w STRING COMMENT 'x, y', z INT)") == []
    assert [c["name"] for c in InMemoryDataProvider(db, "app").describe_table(CFG)] == ["k", "v", "w", "z"]
    assert db.journal[-1]["adaptations"] == ["ddl_add_columns"]


def test_mock_llm_contract():
    m = MockLLMProvider([call_tool("execute_sql", query="SELECT 1"), say("fini"), LLMError("panne")])
    assert isinstance(m, LLMProvider) and m.list_models() == [{"name": "mock-chat", "task": "chat"}]
    r = m.chat("mock-chat", [{"role": "user", "content": "q"}])
    assert r["finish_reason"] == "tool_calls" and r["message"]["tool_calls"][0]["function"]["name"] == "execute_sql"
    chunks = []
    assert m.chat_stream("mock-chat", [{"role": "user", "content": "q"}], on_text=chunks.append)["message"]["content"] == "fini"
    assert "".join(chunks) == "fini"
    with pytest.raises(LLMError, match="panne"):
        m.chat("mock-chat", [{"role": "user", "content": "q"}])
    with pytest.raises(LLMError, match="épuisé"):
        m.chat("mock-chat", [{"role": "user", "content": "q"}])
    with pytest.raises(LLMError, match="inconnu"):
        m.chat("autre", [{"role": "user", "content": "q"}])
    with pytest.raises(CapabilityNotSupported):
        MockLLMProvider(["x"]).chat("mock-chat", [{"role": "user", "content": "q"}], response_format={"type": "json"})


def test_mock_llm_routing_by_system_prompt():
    m = MockLLMProvider({"Superviseur": ["s"], "Carto": ["c"]})
    assert m.chat("mock-chat", [{"role": "system", "content": "Rôle : Carto"}, {"role": "user", "content": "q"}])[
        "message"]["content"] == "c"
    assert m.calls[-1]["route"] == "Carto"


def test_factory_selects_memory_and_mock_by_configuration():
    from types import SimpleNamespace
    s = SimpleNamespace(data_provider="memory", llm_provider="mock", default_model="mock-chat")
    mdb = MemoryDatabase()
    b = F.build(s, SimpleNamespace(memory=mdb, llm_script=["ok"]), "u@sncf.fr")
    assert isinstance(b.data, InMemoryDataProvider) and isinstance(b.llm, MockLLMProvider)
    assert b.data.current_user() == "u@sncf.fr" and b.data.db is mdb and b.jobs is None
