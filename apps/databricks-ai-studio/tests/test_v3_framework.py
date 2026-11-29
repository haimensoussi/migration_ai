"""V0.3 — lot V3-01 : Dynamic Provider Framework (registre, secrets, santé, profils, résolution)."""
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.providers import factory as F
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.health import check, describe_capabilities
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.providers.profiles import ProfileStore, WorkspaceProviderProfile
from backend.providers.resolver import parse_model_ref, resolve_model, resolve_provider
from backend.providers.secrets import SecretRef, redact

ROOT = Path(__file__).resolve().parents[1]
S = SimpleNamespace(data_provider="databricks", llm_provider="databricks",
                    default_model="databricks-claude-sonnet-4-6")


# --- Registre ---------------------------------------------------------------------------------------------------
def test_seven_families_plus_jobs():
    assert F.FAMILIES == ("data", "llm", "catalog", "identity", "storage", "embedding", "vector_store", "jobs")


def test_legacy_inventory_is_unchanged():
    av = F.available()
    assert [k for k, v in av["data"].items() if v == "disponible"] == ["databricks", "memory"]
    assert [k for k, v in av["llm"].items() if v == "disponible"] == ["databricks", "mock", "openai"]
    assert set(av) == set(F.FAMILIES)


@pytest.mark.parametrize("kind,name,expected", [("data", "databricks", "validé"), ("llm", "mock", "test"),
                                                ("data", "memory", "test"), ("llm", "nvidia", "prévu"),
                                                ("vector_store", "azure_ai_search", "prévu"),
                                                ("storage", "inexistant", "inconnu"), ("cache", "x", "inconnu")])
def test_status(kind, name, expected):
    assert F.status(kind, name) == expected


def test_only_validated_providers_are_activable():
    F.require_activable("data", "databricks")
    for kind, name, why in (("llm", "mock", "réservé aux tests"), ("llm", "anthropic", "prévu"),
                            ("catalog", "nimporte", "inconnu")):
        with pytest.raises(ProviderConfigError, match=why):
            F.require_activable(kind, name)


def test_register_new_family_is_available_but_not_activable_until_validated(monkeypatch):
    monkeypatch.setattr(F, "_EXTRA", {k: dict(v) for k, v in F._EXTRA.items()})
    monkeypatch.setattr(F, "_VALIDATED", set(F._VALIDATED))
    F.register("storage", "local_fs", "backend.providers.memory_data:build_data")
    assert F.status("storage", "local_fs") == "disponible"
    with pytest.raises(ProviderConfigError, match="non validé"):
        F.require_activable("storage", "local_fs")
    F.register("storage", "local_fs", "backend.providers.memory_data:build_data", validated=True)
    F.require_activable("storage", "local_fs")
    with pytest.raises(ProviderConfigError):
        F.register("storage", "x2", "os:system")


def test_catalogue_lists_every_family_without_duplicates():
    cat = F.catalogue()
    keys = [(c["family"], c["name"]) for c in cat]
    assert len(keys) == len(set(keys))
    assert {c["family"] for c in cat} >= {"data", "llm", "catalog", "identity", "storage", "embedding",
                                          "vector_store"}
    assert {"family": "llm", "name": "nvidia", "status": "prévu", "detail": "NVIDIA NIM (ultérieur)"} in cat


def test_build_one_refuses_without_identity_and_planned():
    with pytest.raises(ProviderConfigError, match="identité"):
        F.build_one("storage", "x", S, None, "u")
    with pytest.raises(ProviderConfigError, match="prévu"):
        F.build_one("storage", "azure_blob", S, object(), "u")


# --- Secrets ----------------------------------------------------------------------------------------------------
def test_secret_refs_parse_and_never_show_values(monkeypatch):
    ref = SecretRef.parse("env:OPENAI_API_KEY")
    monkeypatch.setenv("OPENAI_API_KEY", "valeur-tres-secrete")
    assert ref.resolve() == "valeur-tres-secrete" and ref.is_configured()
    assert "valeur" not in repr(ref) and str(ref) == "env:OPENAI_API_KEY"
    s = SecretRef.parse("secret:ai-studio/openai-key")
    assert s.resolve(lambda scope, key: f"{scope}|{key}") == "ai-studio|openai-key"
    assert not s.is_configured()          # aucun lecteur fourni


@pytest.mark.parametrize("text", ["sk-proj-abcdefghijklmnop", "dapi0123456789abcdef", "OPENAI_API_KEY",
                                  "vault:x", "secret:sansclé", "env:minuscule", "A" * 48])
def test_values_and_malformed_refs_are_refused(text):
    with pytest.raises(ProviderConfigError):
        SecretRef.parse(text)


def test_missing_secret_and_reader_failure_do_not_leak(monkeypatch):
    monkeypatch.delenv("ABSENT_KEY", raising=False)
    with pytest.raises(ProviderConfigError, match="absent"):
        SecretRef.parse("env:ABSENT_KEY").resolve()
    def boom(scope, key):
        raise RuntimeError("token=XYZ123 refusé")
    with pytest.raises(ProviderConfigError) as e:
        SecretRef.parse("secret:s/k").resolve(boom)
    assert "XYZ123" not in str(e.value)
    assert redact("erreur avec sk-12345", "sk-12345") == "erreur avec ***"


# --- Santé et capacités -----------------------------------------------------------------------------------------
def test_health_states():
    t = iter([0.0, 0.010, 0.0, 5.0, 0.0, 0.001])
    clock = lambda: next(t)
    assert check("llm", "a", SimpleNamespace(health=lambda: True), clock=clock).state == "ok"
    assert check("llm", "b", SimpleNamespace(health=lambda: {"ok": True}), clock=clock).state == "degrade"
    def ko():
        raise RuntimeError("clé sk-secrete invalide")
    st = check("llm", "c", SimpleNamespace(health=ko), clock=clock)
    assert st.state == "ko" and "sk-secrete" not in st.detail and not st.ok
    assert check("llm", "d", object()).state == "inconnu"


def test_capabilities_of_existing_providers():
    db = MemoryDatabase()
    caps = describe_capabilities(InMemoryDataProvider(db, "u"))
    assert caps["dialect"] == "sqlite" and caps["native_upsert"] is False
    assert describe_capabilities(object()) == {}


# --- Profils Workspace ------------------------------------------------------------------------------------------
TBL = "dataops_dev.ai_studio.provider_profiles"


@pytest.fixture
def store():
    db = MemoryDatabase()
    assert db.load_script((ROOT / "database/provider_schema.sql").read_text(encoding="utf-8")) == []
    db.grant("app", TBL)
    return ProfileStore(InMemoryDataProvider(db, "app"), TBL)


def test_profile_roundtrip_admin_only(store):
    p = WorkspaceProviderProfile("ws-1", {"data": "databricks"}, {"llm": "databricks:databricks-claude-sonnet-4-6"},
                                 {"openai": "secret:ai-studio/openai-key"})
    assert store.get("ws-1") is None
    with pytest.raises(DataPermissionError):
        store.save(p, actor="u@sncf.fr", is_admin=False)
    saved = store.save(p, actor="admin@sncf.fr", is_admin=True)
    got = store.get("ws-1")
    assert got.providers == {"data": "databricks"} and got.secrets == {"openai": "secret:ai-studio/openai-key"}
    assert got.updated_by == "admin@sncf.fr" and saved.updated_at


@pytest.mark.parametrize("providers,models,secrets,why", [
    ({"llm": "openai"}, {}, {}, "non validé"),
    ({"llm": "mock"}, {}, {}, "réservé aux tests"),
    ({"cache": "x"}, {}, {}, "inconnue"),
    ({}, {"llm": "anthropic:claude"}, {}, "prévu"),
    ({}, {}, {"openai": "sk-proj-0123456789abcdef"}, "valeur de secret"),
])
def test_invalid_profiles_are_refused(store, providers, models, secrets, why):
    with pytest.raises(ProviderConfigError, match=why):
        store.save(WorkspaceProviderProfile("ws-2", providers, models, secrets), actor="a", is_admin=True)
    assert store.get("ws-2") is None


def test_missing_table_means_global_configuration_but_denial_is_not_hidden():
    db = MemoryDatabase()
    db.grant("app", TBL)                         # droit accordé, table pas encore créée
    assert ProfileStore(InMemoryDataProvider(db, "app"), TBL).get("ws-1") is None
    with pytest.raises(DataPermissionError):     # un refus d'accès n'est jamais masqué
        ProfileStore(InMemoryDataProvider(MemoryDatabase(), "app"), TBL).get("ws-1")


# --- Résolution -------------------------------------------------------------------------------------------------
def test_parse_model_ref_keeps_existing_endpoints():
    assert parse_model_ref("databricks-claude-sonnet-4-6") == ("databricks", "databricks-claude-sonnet-4-6")
    assert parse_model_ref("openai:gpt-5.1") == ("openai", "gpt-5.1")
    with pytest.raises(ProviderConfigError):
        parse_model_ref("  ")


def test_precedence_agent_team_workspace_global():
    prof = WorkspaceProviderProfile("ws", {}, {"llm": "databricks:ws-model"})
    assert resolve_model(S).source == "global" and resolve_model(S).model == "databricks-claude-sonnet-4-6"
    assert resolve_model(S, prof).model == "ws-model"
    r = resolve_model(S, prof, team_model="team-model")
    assert (r.model, r.source) == ("team-model", "equipe")
    r = resolve_model(S, prof, team_model="team-model", agent_model="agent-model")
    assert (r.provider, r.model, r.source) == ("databricks", "agent-model", "agent")


def test_invalid_choice_is_refused_without_silent_fallback():
    with pytest.raises(ProviderConfigError, match="agent"):
        resolve_model(S, agent_model="openai:gpt-5.1")       # OpenAI pas encore livré (lot V3-05)
    with pytest.raises(ProviderConfigError, match="workspace"):
        resolve_provider("llm", S, WorkspaceProviderProfile("ws", {"llm": "mock"}))


def test_global_configuration_stays_authoritative_for_tests():
    r = resolve_provider("data", SimpleNamespace(data_provider="memory"))
    assert (r.provider, r.source) == ("memory", "global")
    assert resolve_provider("storage", S).provider == "databricks"


def test_framework_modules_import_without_sdk_or_network():
    code = ("import builtins, socket\nreal = builtins.__import__\n"
            "def guard(n, *a, **k):\n"
            "    if n.split('.')[0] in ('databricks', 'streamlit', 'requests', 'openai'): raise ImportError(n)\n"
            "    return real(n, *a, **k)\n"
            "builtins.__import__ = guard\n"
            "socket.socket.connect = lambda *a, **k: (_ for _ in ()).throw(OSError('reseau'))\n"
            "import backend.providers.secrets, backend.providers.health, backend.providers.profiles, "
            "backend.providers.resolver\nprint('ok')")
    r = subprocess.run([sys.executable, "-B", "-c", code], cwd=ROOT, capture_output=True, text=True,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr
