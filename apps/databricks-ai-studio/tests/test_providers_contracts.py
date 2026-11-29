"""R1 — contrats DataProvider / LLMProvider : génériques, documentés, testables, sans SDK."""
import ast
import inspect
import os
import subprocess
import sys
import textwrap

import pytest

from backend import providers as P
from backend.providers import data as D, llm as L

APP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROVIDERS_DIR = os.path.join(APP, "backend", "providers")
FORBIDDEN = ("databricks", "streamlit", "requests", "pyspark", "openai")
CONTRACT_FILES = ("__init__.py", "errors.py", "data.py", "llm.py")


# --- Indépendance technologique ----------------------------------------------------------------------------------
def test_contracts_import_without_any_sdk():
    code = textwrap.dedent(f"""
        import importlib.abc, sys
        class Block(importlib.abc.MetaPathFinder):
            def find_spec(self, name, path=None, target=None):
                if name.split('.')[0] in {FORBIDDEN!r}:
                    raise ImportError('interdit: ' + name)
        sys.meta_path.insert(0, Block())
        sys.path.insert(0, {APP!r})
        import backend.providers as p
        assert p.DataProvider and p.LLMProvider
        assert not [m for m in sys.modules if m.split('.')[0] in {FORBIDDEN!r}]
        print('OK')
    """)
    r = subprocess.run([sys.executable, "-B", "-c", code], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and r.stdout.strip() == "OK", r.stderr


@pytest.mark.parametrize("fname", CONTRACT_FILES)
def test_contract_files_have_no_technology_import(fname):
    tree = ast.parse(open(os.path.join(PROVIDERS_DIR, fname), encoding="utf-8").read())
    mods = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Import):
            mods += [a.name for a in n.names]
        elif isinstance(n, ast.ImportFrom):
            mods.append(n.module or "")
    bad = [m for m in mods if m.split(".")[0] in FORBIDDEN or m in ("backend.sql_client", "backend.model_client",
                                                                       "backend.security")]
    assert not bad, f"{fname} importe {bad}"
    assert all(m.startswith(("backend.providers", "__future__")) or "." not in m for m in mods), mods


@pytest.mark.parametrize("proto", [P.DataProvider, P.LLMProvider])
def test_signatures_expose_no_sdk_type(proto):
    for name, fn in inspect.getmembers(proto, predicate=inspect.isfunction):
        text = str(inspect.signature(fn))
        assert "Workspace" not in text and "databricks" not in text.lower(), (name, text)


# --- Forme des interfaces (garde-fou contre les dérives) --------------------------------------------------------
def _members(proto):
    return {n for n in dir(proto) if not n.startswith("_")}


def test_data_provider_surface():
    assert _members(P.DataProvider) == {"capabilities", "query", "execute", "list_catalogs", "list_schemas",
                                        "list_tables", "describe_table", "column_tags", "upsert",
                                        "replace_where", "qualify", "current_user", "dialect"}   # R6 : + dialect


def test_llm_provider_surface():
    assert _members(P.LLMProvider) == {"list_models", "capabilities", "chat", "chat_stream"}


def test_every_contract_method_is_documented():
    for proto in (P.DataProvider, P.LLMProvider):
        assert (proto.__doc__ or "").strip()
    for fn in (D.DataProvider.query, D.DataProvider.execute, D.DataProvider.upsert, D.DataProvider.replace_where,
               D.DataProvider.column_tags, L.LLMProvider.chat, L.LLMProvider.chat_stream, L.LLMProvider.list_models):
        assert (fn.__doc__ or "").strip(), fn.__qualname__


# --- Interchangeabilité : deux doubles minimaux satisfont les contrats --------------------------------------------
from backend.providers.dialect import AnsiDialect  # noqa: E402


class TinyData:
    capabilities = P.DataCapabilities(dialect="memory")
    dialect = AnsiDialect()

    def query(self, statement, params=None, row_limit=None):
        return {"columns": ["x"], "rows": [{"x": 1}], "truncated": False, "types": {"x": "INT"}}

    def execute(self, statement, params=None): return None
    def list_catalogs(self): return ["c"]
    def list_schemas(self, catalog): return ["s"]
    def list_tables(self, catalog, schema, details=False): return [{"catalog": catalog, "schema": schema, "name": "t"}]
    def describe_table(self, full_name): return [{"name": "x", "type": "INT"}]
    def column_tags(self, full_name): raise P.CapabilityNotSupported("tags")
    def upsert(self, table, rows, keys, update_columns=None): return len(rows)
    def replace_where(self, table, match, rows): return len(rows)
    def qualify(self, *parts): return ".".join(P.check_identifier(p) for p in parts)
    def current_user(self): return None


class TinyLLM:
    def list_models(self): return [{"name": "m", "task": "chat"}]
    def capabilities(self, model): return P.LLMCapabilities(structured_output=False)

    def chat(self, model, messages, tools=None, temperature=None, max_tokens=P.DEFAULT_MAX_TOKENS,
             response_format=None):
        if response_format and not self.capabilities(model).structured_output:
            raise P.CapabilityNotSupported("structured_output")
        return {"message": {"role": "assistant", "content": "OK"}, "usage": P.normalize_usage({"input_tokens": 3}),
                "finish_reason": "stop"}

    def chat_stream(self, model, messages, tools=None, temperature=None, max_tokens=P.DEFAULT_MAX_TOKENS,
                    on_text=None, response_format=None):
        r = self.chat(model, messages, tools, temperature, max_tokens, response_format)
        if on_text:
            on_text(r["message"]["content"])
        return r


def test_doubles_satisfy_contracts_and_incomplete_objects_do_not():
    assert isinstance(TinyData(), P.DataProvider) and isinstance(TinyLLM(), P.LLMProvider)
    assert not isinstance(object(), P.DataProvider) and not isinstance(TinyData(), P.LLMProvider)


def test_core_code_written_against_contract_runs_on_any_provider():
    def count_rows(dp: P.DataProvider) -> int:          # « code Core » : ne connaît que le contrat
        return len(P.check_query_result(dp.query("SELECT :v AS x", {"v": 1}))["rows"])

    def ask(lp: P.LLMProvider) -> str:
        seen = []
        r = P.check_chat_result(lp.chat_stream("m", [{"role": "user", "content": "?"}], on_text=seen.append))
        assert seen == ["OK"]
        return r["message"]["content"]

    assert count_rows(TinyData()) == 1 and ask(TinyLLM()) == "OK"
    with pytest.raises(P.CapabilityNotSupported):
        TinyLLM().chat("m", [], response_format={"type": "json_schema"})
    with pytest.raises(P.CapabilityNotSupported):
        TinyData().column_tags("c.s.t")


# --- Aides pures -------------------------------------------------------------------------------------------------
def test_query_result_shape_matches_current_sql_client_output():
    current = {"columns": ["status", "n"], "rows": [{"status": "publie", "n": "11"}], "truncated": False,
               "types": {"status": "STRING", "n": "LONG"}}            # forme réelle relevée en R0
    assert P.check_query_result(current) is current


@pytest.mark.parametrize("bad", [
    [], {"columns": ["x"], "rows": []}, {"columns": "x", "rows": [], "truncated": False, "types": {}},
    {"columns": ["x"], "rows": [[1]], "truncated": False, "types": {}},
    {"columns": ["x"], "rows": [{"y": 1}], "truncated": False, "types": {}},
    {"columns": ["x"], "rows": [], "truncated": "non", "types": {}},
])
def test_query_result_rejects_malformed(bad):
    with pytest.raises(P.DataError):
        P.check_query_result(bad)


@pytest.mark.parametrize("name", ["t; DROP TABLE x", "a`b", "a b", "", "1abc", "x'--", None, "[t]"])
def test_identifiers_reject_injection(name):
    with pytest.raises(P.DataError):
        P.check_identifier(name)


def test_full_names():
    assert P.split_full_name("dataops_dev.ai_studio.agents") == ["dataops_dev", "ai_studio", "agents"]
    assert P.split_full_name("dbo.agents", levels=2) == ["dbo", "agents"]
    for bad in ("agents", "a.b", "a.b.c.d", "a.b;.c"):
        with pytest.raises(P.DataError):
            P.split_full_name(bad)


def test_usage_normalization_across_providers():
    databricks_like = {"cache_read_input_tokens": 0, "completion_tokens": 4, "prompt_tokens": 17,
                       "total_tokens": 21, "cache_creation_input_tokens": 0}     # relevé R0
    assert P.normalize_usage(databricks_like) == databricks_like
    assert P.normalize_usage({"input_tokens": 10, "output_tokens": 5, "flag": True, "model": "x"}) == \
        {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15}
    assert P.normalize_usage(None) == {}


def test_chat_result_checks():
    ok = {"message": {"role": "assistant", "content": "", "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "list_tables", "arguments": "{}"}}]},
        "usage": {}, "finish_reason": "tool_calls"}
    assert P.check_chat_result(ok) is ok
    bad_args = {**ok, "message": {**ok["message"], "tool_calls": [
        {"id": "c1", "type": "function", "function": {"name": "x", "arguments": "{non json"}}]}}
    for bad in ({"message": {}}, {**ok, "message": {"role": "user", "content": ""}}, bad_args,
                {**ok, "usage": None}):
        with pytest.raises(P.LLMError):
            P.check_chat_result(bad)


def test_error_hierarchy():
    assert issubclass(P.DataTimeout, P.DataError) and issubclass(P.DataPermissionError, P.DataError)
    assert issubclass(P.LLMRateLimited, P.LLMError) and issubclass(P.LLMTimeout, P.LLMError)
    for e in (P.DataError, P.LLMError, P.CapabilityNotSupported, P.ProviderConfigError):
        assert issubclass(e, P.ProviderError) and issubclass(e, RuntimeError)
    assert not issubclass(P.DataError, P.LLMError)


# --- Préparation R2 : les clients existants couvrent déjà le cœur du contrat ----------------------------------------
def _params(fn):
    return [p for p in inspect.signature(fn).parameters if p != "self"]


def test_existing_clients_are_compatible_with_contract_core():
    pytest.importorskip("databricks.sdk")
    from backend.model_client import ModelClient
    from backend.sql_client import SqlClient
    assert _params(SqlClient.query) == _params(D.DataProvider.query)
    assert _params(SqlClient.execute) == _params(D.DataProvider.execute)
    # E1 (R2) : 1er paramètre « endpoint » conservé dans ModelClient (appelants positionnels), « model » dans le
    # contrat, traduit par DatabricksLLMProvider. E2 (R2) : response_format ajouté à ModelClient (défaut None).
    for name in ("chat", "chat_stream"):
        current, contract = _params(getattr(ModelClient, name)), _params(getattr(L.LLMProvider, name))
        assert (current[0], contract[0]) == ("endpoint", "model"), name
        assert current[1:] == contract[1:], name
