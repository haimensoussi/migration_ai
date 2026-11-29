"""R3 — Provider Factory : assemblage par configuration, identité préservée, extensibilité, injection ui/state."""
import importlib
import os
import subprocess
import sys
import types
from pathlib import Path

import pytest

from backend import providers as P
from backend.providers import factory as F
from backend.providers.databricks_data import DatabricksDataProvider
from backend.providers.databricks_llm import DatabricksLLMProvider

ROOT = Path(__file__).resolve().parents[1]


class FakeSql:
    def __init__(self, user="agent@sncf.fr"):
        self.calls, self.user = [], user

    def query(self, statement, params=None, row_limit=None):
        self.calls.append(statement)
        return {"columns": ["u"], "rows": [{"u": self.user}], "truncated": False, "types": {"u": "STRING"}}

    def execute(self, statement, params=None):
        self.calls.append(statement)


def _settings(**kw):
    return types.SimpleNamespace(**({"data_provider": "databricks", "llm_provider": "databricks"} | kw))


def _host(sql=None, ws=None):
    return types.SimpleNamespace(sql=sql or FakeSql(), workspace=ws or object())


def test_default_configuration_builds_databricks_providers_on_the_same_clients():
    host = _host()
    b = F.build(_settings(), host, "u@sncf.fr")
    assert isinstance(b.data, DatabricksDataProvider) and isinstance(b.llm, DatabricksLLMProvider)
    assert isinstance(b.data, P.DataProvider) and isinstance(b.llm, P.LLMProvider)
    assert b.data._sql is host.sql and b.llm._client.w is host.workspace
    assert (b.data_kind, b.llm_kind, b.identity) == ("databricks", "databricks", "u@sncf.fr")


def test_missing_settings_attributes_default_to_databricks():
    b = F.build(types.SimpleNamespace(), _host(), "u@sncf.fr")
    assert (b.data_kind, b.llm_kind) == ("databricks", "databricks")


def test_data_only_bundle_for_service_account():
    b = F.build(_settings(), _host(), "app", with_llm=False)
    assert b.llm is None and b.llm_kind is None and b.identity == "app"


@pytest.mark.parametrize("host", [None, types.SimpleNamespace(sql=None, workspace=object()),
                                  types.SimpleNamespace(sql=FakeSql(), workspace=None)])
def test_no_identity_no_provider(host):
    with pytest.raises(P.ProviderConfigError):
        F.build(_settings(), host, "u@sncf.fr")


def test_current_user_comes_from_the_warehouse_not_from_headers():
    sql = FakeSql(user="vrai.utilisateur@sncf.fr")
    b = F.build(_settings(), _host(sql), "en-tete@sncf.fr")
    assert b.data.current_user() == "vrai.utilisateur@sncf.fr" and "current_user()" in sql.calls[0]


@pytest.mark.parametrize("kind,name", [("llm", "anthropic"), ("llm", "nvidia"),
                                       ("llm", "azure_openai"), ("data", "azure_sql"), ("data", "postgresql")])
def test_planned_ecosystems_are_declared_but_refused(kind, name):
    kw = {"data_kind": name} if kind == "data" else {"llm_kind": name}
    with pytest.raises(P.ProviderConfigError, match="prévu mais non développé"):
        F.build(_settings(), _host(), "u@sncf.fr", **kw)
    assert F.available()[kind][name].startswith("prévu")


def test_available_providers_in_v0_1_r10():
    av = F.available()     # R10 : fournisseurs de test hors ligne (memory, mock) en plus de Databricks
    assert [k for k, v in av["data"].items() if v == "disponible"] == ["databricks", "memory"]
    assert [k for k, v in av["llm"].items() if v == "disponible"] == ["databricks", "mock", "openai"]


def test_unknown_provider_is_refused():
    with pytest.raises(P.ProviderConfigError, match="inconnu"):
        F.build(_settings(llm_provider="inexistant"), _host(), "u@sncf.fr")


@pytest.mark.parametrize("target", ["os:system", "tools.sql_tools:run", "backend.providers.factory", "",
                                    "backendXproviders.x:y"])
def test_register_only_accepts_provider_package_targets(target):
    with pytest.raises(P.ProviderConfigError):
        F.register("llm", "nouveau", target)


def test_register_new_ecosystem_without_touching_core(monkeypatch):
    monkeypatch.setattr(F, "_LLM", dict(F._LLM))
    F.register("llm", "alias_dbx", "backend.providers.databricks_factory:build_llm")
    b = F.build(_settings(llm_provider="alias_dbx"), _host(), "u@sncf.fr")
    assert b.llm_kind == "alias_dbx" and isinstance(b.llm, P.LLMProvider)
    for kind, name in (("cache", "x1"), ("llm", "Nom Invalide")):
        with pytest.raises(P.ProviderConfigError):
            F.register(kind, name, "backend.providers.databricks_factory:build_llm")


@pytest.mark.parametrize("fn,msg", [("build_data", "contrat DataProvider"), ("build_llm", "contrat LLMProvider")])
def test_non_conforming_provider_is_refused(monkeypatch, fn, msg):
    import backend.providers.databricks_factory as DF
    monkeypatch.setattr(DF, fn, lambda s, h, i: object())
    with pytest.raises(P.ProviderConfigError, match=msg):
        F.build(_settings(), _host(), "u@sncf.fr")


def test_factory_imports_no_sdk_and_no_ui():
    src = (ROOT / "backend/providers/factory.py").read_text(encoding="utf-8")
    assert "databricks" not in "".join(l for l in src.splitlines() if l.startswith(("import", "from")))
    assert "streamlit" not in src
    code = ("import builtins; real = builtins.__import__\n"
            "def guard(n, *a, **k):\n"
            "    if n.split('.')[0] in ('databricks', 'streamlit'): raise ImportError('BLOQUE:' + n)\n"
            "    return real(n, *a, **k)\n"
            "builtins.__import__ = guard\n"
            "from backend.providers import factory\n"
            "b = factory.build(type('S', (), {})(), type('H', (), {'sql': object(), 'workspace': None})(), 'x', "
            "with_llm=False)\nprint(type(b.data).__name__)")
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0 and r.stdout.strip() == "DatabricksDataProvider", r.stderr


def test_settings_provider_keys(monkeypatch):
    from backend.config import load_settings
    for k in ("AI_STUDIO_DATA_PROVIDER", "AI_STUDIO_LLM_PROVIDER"):
        monkeypatch.delenv(k, raising=False)
    s = load_settings()
    assert (s.data_provider, s.llm_provider) == ("databricks", "databricks")
    monkeypatch.setenv("AI_STUDIO_LLM_PROVIDER", " OpenAI ")
    assert load_settings().llm_provider == "openai"
    monkeypatch.delenv("AI_STUDIO_OPENAI_ENABLED", raising=False)
    b = F.build(load_settings(), _host(), "u@sncf.fr")          # V3-05 : OpenAI livré, désactivé par défaut
    assert b.llm_kind == "openai" and b.llm.enabled is False
    monkeypatch.setenv("AI_STUDIO_DATA_PROVIDER", "x;drop")
    with pytest.raises(ValueError):
        load_settings()


def test_tool_context_fields_are_optional_without_legacy_aliases():
    from backend.tool_registry import ToolContext
    c = ToolContext()                                    # R9 : sql / workspace / app_sql retirés
    assert (c.data, c.llm, c.app_data, c.jobs, c.max_rows) == (None, None, None, None, 200)
    assert not hasattr(c, "sql") and not hasattr(c, "workspace") and not hasattr(c, "app_sql")


# --- Injection ui/state (Streamlit simulé) ------------------------------------------------------------------------
class FakeStreamlit(types.ModuleType):
    def __init__(self):
        super().__init__("streamlit")
        self.session_state = {}
        self.context = types.SimpleNamespace(headers={})

    @staticmethod
    def cache_resource(fn):
        memo = {}

        def wrapper(*a):
            if a not in memo:
                memo[a] = fn(*a)
            return memo[a]
        wrapper.clear = memo.clear
        return wrapper

    @staticmethod
    def cache_data(*a, **k):
        def deco(fn):
            fn.clear = lambda: None
            return fn
        return deco


@pytest.fixture()
def state(monkeypatch):
    fake = FakeStreamlit()
    monkeypatch.setitem(sys.modules, "streamlit", fake)
    monkeypatch.delitem(sys.modules, "ui.state", raising=False)
    monkeypatch.setenv("DATABRICKS_WAREHOUSE_ID", "wh")
    st_mod = importlib.import_module("ui.state")
    from backend.security import UserIdentity
    from backend.tool_registry import ToolRegistry
    app_w = types.SimpleNamespace(config=types.SimpleNamespace(host="https://h"), name="app")
    users = {}

    def resolve_user(headers, host):
        tok = headers.get("X-Forwarded-Access-Token")
        w = users.setdefault(tok, types.SimpleNamespace(name=f"user-{tok}"))
        return w, UserIdentity(email=headers.get("X-Forwarded-Email"), mode="utilisateur")
    monkeypatch.setattr(st_mod, "app_client", lambda: app_w)
    monkeypatch.setattr(st_mod, "resolve_user", resolve_user)
    monkeypatch.setattr(st_mod, "registry", lambda: ToolRegistry([]))
    fake.context.headers = {"X-Forwarded-Access-Token": "t1", "X-Forwarded-Email": "alice@sncf.fr"}
    st_mod._fake, st_mod._app_w_obj = fake, app_w
    yield st_mod
    sys.modules.pop("ui.state", None)


def test_state_tool_context_injects_providers_with_user_identity(state):
    ctx = state.tool_context()
    w, sql, ident = state.user_session()
    assert ctx.user_email == "alice@sncf.fr"
    assert ctx.data._sql is sql and ctx.llm._client.w is w
    assert ctx.app_data is None
    assert state.user_providers() is state.user_providers()


def test_state_providers_follow_token_change(state):
    first = state.user_providers()
    state._fake.context.headers = {"X-Forwarded-Access-Token": "t2", "X-Forwarded-Email": "bob@sncf.fr"}
    second = state.user_providers()
    assert second is not first and second.identity == "bob@sncf.fr"
    assert second.data._sql is state.user_session()[1] and second.llm._client.w.name == "user-t2"


def test_state_app_providers_use_service_account_and_no_llm(state):
    b = state.app_providers()
    assert b.identity == "app" and b.llm is None and state.repository().sql is b.data     # R5 : persistance = DataProvider
    assert b.data._sql.w is state._app_w_obj and b.data._sql is not state.user_session()[1]


def test_state_runtimes_keep_identities_separate(state):
    c = state.build_runtime(conversation_id="c1").ctx
    assert c.data._sql is state.user_session()[1] and c.app_data is state.repository().sql   # R5
    assert c.data._sql.w.name == "user-t1" and c.app_data._sql.w is state._app_w_obj and c.conversation_id == "c1"
    assert state.build_designer().ctx.data._sql is c.data._sql


def test_views_build_contexts_through_state():
    for f in ("views/hakim.py", "views/hakim_voix.py", "views/tool_catalog.py", "views/agent_builder.py"):
        src = (ROOT / f).read_text(encoding="utf-8")
        assert "ToolContext(" not in src and "state.tool_context(" in src, f
    assert (ROOT / "ui/state.py").read_text(encoding="utf-8").count("ToolContext(") == 1
