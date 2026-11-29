"""V0.3 : supervision de toutes les familles et référentiel des connexions (hors ligne, sans réseau)."""
import io
import json
import socket
import urllib.error
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend.providers import connections as cx
from backend.providers import factory as F
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.providers.memory_extra import HashEmbeddingProvider, InMemoryVectorStore, MemoryStorage
from backend.providers.memory_llm import MockLLMProvider
from backend.providers.supervision import FAMILY_ORDER, HealthJournal, supervise, supervise_all
from backend.services import provider_center as pc

ROOT = Path(__file__).resolve().parents[1]
TBL = "dataops_dev.ai_studio.provider_connections"


def _store():
    db = MemoryDatabase()
    assert db.load_script((ROOT / "database/provider_schema.sql").read_text(encoding="utf-8")) == []
    db.grant("app", TBL)
    return cx.ConnectionStore(InMemoryDataProvider(db, "app"), TBL)


def _openai(**kw):
    return cx.new_connection("openai", "OpenAI SNCF", **{"secret_ref": "env:OPENAI_API_KEY",
                                                       "resources": {"models": ["gpt-4.1"]}, **kw})


class _Resp(io.BytesIO):
    pass


# --- Supervision ---------------------------------------------------------------------------------------------------
def test_supervision_covers_every_family_without_health_method():
    db = MemoryDatabase()
    providers = {"data": InMemoryDataProvider(db, "u"), "llm": MockLLMProvider(),
                 "catalog": SimpleNamespace(catalog_kinds=lambda: {"main": "MANAGED"}),
                 "identity": SimpleNamespace(health=lambda: True), "storage": MemoryStorage(("/Volumes/a/b/c/",)),
                 "embedding": HashEmbeddingProvider(), "vector_store": InMemoryVectorStore(), "jobs": None}
    j = HealthJournal()
    rows = supervise_all(lambda f: ("x", providers[f]), journal=j)
    assert [r.family for r in rows] == list(FAMILY_ORDER)
    state = {r.family: r.state for r in rows}
    assert state["jobs"] == "inconnu" and all(state[f] in ("ok", "degrade") for f in FAMILY_ORDER if f != "jobs")
    assert len(j.history()) == 8


def test_supervision_build_error_is_isolated_and_message_kept():
    def build(f):
        if f == "storage":
            raise ProviderConfigError("Racine de stockage trop large")
        return "m", SimpleNamespace(health=lambda: True)
    rows = {r.family: r for r in supervise_all(build, journal=None)}
    assert rows["storage"].state == "ko" and "trop large" in rows["storage"].detail
    assert rows["data"].state == "ok"


def test_vector_store_probe_requires_configured_index(monkeypatch):
    monkeypatch.delenv("AI_STUDIO_VECTOR_INDEX", raising=False)
    v = SimpleNamespace(query=lambda *a, **k: [])
    st = supervise("vector_store", "databricks", v, journal=None)
    assert st.state == "ko" and "AI_STUDIO_VECTOR_INDEX" in st.detail
    st = supervise("vector_store", "databricks", v, SimpleNamespace(vector_index="c.s.idx"), journal=None)
    assert st.state == "ok" and "c.s.idx" in st.detail


def test_supervision_rows_builds_other_families_from_host(monkeypatch):
    built = []
    monkeypatch.setattr(F, "build_one", lambda f, n, s, h, i: built.append((f, n, i)) or SimpleNamespace(health=lambda: True))
    bundle = SimpleNamespace(data=InMemoryDataProvider(MemoryDatabase(), "u"), llm=MockLLMProvider(), jobs=None,
                             data_kind="memory", llm_kind="mock", identity="u@x")
    rows = pc.supervision_rows(bundle, SimpleNamespace(), SimpleNamespace(workspace=object()))
    assert {r["Famille"] for r in rows} == set(pc.FAMILY_LABELS.values())
    assert {"identity", "storage", "embedding", "vector_store"} <= {b[0] for b in built} <= {
        "catalog", "identity", "storage", "embedding", "vector_store"}
    assert all(b[2] == "u@x" for b in built)
    assert pc.supervision_history()


# --- Configuration -------------------------------------------------------------------------------------------------
def test_every_technology_has_coherent_defaults():
    assert {"databricks", "openai", "azure_openai", "nvidia_nim", "power_automate", "entra_id"} <= set(cx.TECHNOLOGIES)
    for t in cx.TECHNOLOGIES.values():
        assert t.auth and 0 < t.port < 65536 and t.doc.startswith("https://")
        for fam, _ in t.providers:
            assert fam in F.FAMILIES


@pytest.mark.parametrize("kw,msg", [
    ({"endpoint": "http://api.openai.com/v1"}, "HTTPS"),
    ({"secret_ref": "sk-123"}, "secret_ref"),
    ({"params": {"api_key": "sk-123"}}, "en clair"),
    ({"endpoint": "https://<ressource>"}, "gabarit"),
    ({"auth_method": "basic"}, "non prise en charge"),
    ({"timeout_s": 0}, "timeout"),
])
def test_configuration_rejects_unsafe_values(kw, msg):
    with pytest.raises(ProviderConfigError, match=msg):
        _openai(**kw).check()


def test_secret_reference_in_params_is_accepted():
    assert _openai(params={"organization_key": "secret:ai-studio/org"}).check()


def test_row_round_trip_has_no_secret_value():
    c = _openai()
    row = c.to_row()
    assert "sk-" not in json.dumps(row) and cx.Connection.from_row(row).secret_ref == "env:OPENAI_API_KEY"


# --- Test de connexion ---------------------------------------------------------------------------------------------
def test_connection_test_dns_failure_gives_network_advice():
    def resolver(h, p):
        raise socket.gaierror("no")
    r = cx.test_connection(_openai(), resolver=resolver)
    assert not r["ok"] and r["cause"] == "dns" and "ouverture" in r["conseil"]


def test_connection_test_discovers_models_and_hides_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-secret-value")
    seen = {}

    def opener(req, t):
        seen["auth"], seen["url"] = req.headers.get("Authorization"), req.full_url
        return _Resp(json.dumps({"data": [{"id": "gpt-4.1"}, {"id": "text-embedding-3-small"}]}).encode())
    r = cx.test_connection(_openai(), resolver=lambda h, p: [], connect=lambda a, t: None, opener=opener)
    assert r["ok"] and r["capacites"]["elements"] == ["gpt-4.1", "text-embedding-3-small"]
    assert seen["url"] == "https://api.openai.com/v1/models" and seen["auth"] == "Bearer sk-secret-value"
    assert "sk-secret-value" not in json.dumps(r)


def test_connection_test_auth_error_classified(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")

    def opener(req, t):
        raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {}, None)
    r = cx.test_connection(_openai(), resolver=lambda h, p: [], connect=lambda a, t: None, opener=opener)
    assert r["cause"] == "authentification" and "sk-x" not in json.dumps(r)


def test_azure_openai_probe_uses_api_version_and_api_key(monkeypatch):
    monkeypatch.setenv("AZ_KEY", "k1")
    seen = {}
    c = cx.new_connection("azure_openai", "AOAI", endpoint="https://sncf.openai.azure.com", secret_ref="env:AZ_KEY",
                          auth_method="api_key")

    def opener(req, t):
        seen["url"], seen["key"] = req.full_url, req.headers.get("Api-key")
        return _Resp(b'{"data": []}')
    assert cx.test_connection(c, resolver=lambda h, p: [], connect=lambda a, t: None, opener=opener)["ok"]
    assert seen["url"].endswith("/openai/models?api-version=2024-10-21") and seen["key"] == "k1"


def test_power_automate_test_is_dns_tcp_only():
    c = cx.new_connection("power_automate", "Smart Office", endpoint="https://prod.westeurope.logic.azure.com",
                          secret_ref="secret:ai-studio/power-automate-smart-office-url")
    r = cx.test_connection(c, resolver=lambda h, p: [], connect=lambda a, t: None,
                           opener=lambda *a: pytest.fail("aucun appel HTTP"))
    assert r["ok"] and [s["etape"] for s in r["etapes"]] == ["configuration", "dns", "tcp"]


# --- Cycle de vie --------------------------------------------------------------------------------------------------
def test_lifecycle_configure_test_validate_activate_supervise(monkeypatch):
    store = _store()
    with pytest.raises(DataPermissionError):
        store.configure(_openai(), actor="u", is_admin=False)
    c = store.configure(_openai(), actor="admin@x", is_admin=True)
    assert c.status == "configuree" and not c.enabled
    with pytest.raises(ProviderConfigError, match="test de connexion réussi"):
        store.validate(c, actor="admin@x", is_admin=True)
    c = store.record_test(c, {"ok": True, "capacites": {"elements": ["gpt-4.1"]}}, actor="admin@x", is_admin=True)
    assert c.status == "testee"
    with pytest.raises(ProviderConfigError, match="validée"):
        store.activate(c, actor="admin@x", is_admin=True)
    c = store.validate(c, actor="admin@x", is_admin=True)
    c = store.activate(c, actor="admin@x", is_admin=True)
    assert (c.status, c.enabled) == ("activee", True)
    assert store.get(c.connection_id).capabilities == {"elements": ["gpt-4.1"]}
    # supervision : un test en échec suspend une connexion active
    c = store.record_test(c, {"ok": False, "cause": "dns"}, actor="admin@x", is_admin=True)
    assert (c.status, c.enabled) == ("en_echec", False)
    # une modification technique remet à « configuree »
    c2 = store.configure(cx.Connection(**{**c.__dict__, "endpoint": "https://proxy.sncf.fr/openai/v1"}),
                         actor="admin@x", is_admin=True)
    assert c2.status == "configuree" and not c2.last_test and not c2.validated_by


def test_activation_refused_for_planned_provider():
    store = _store()
    c = store.configure(cx.new_connection("purview", "Purview", endpoint="https://sncf.purview.azure.com",
                                          tenant_id="t", client_id="c"), actor="a", is_admin=True)
    c = store.validate(store.record_test(c, {"ok": True}, actor="a", is_admin=True), actor="a", is_admin=True)
    with pytest.raises(ProviderConfigError, match="non développé"):
        store.activate(c, actor="a", is_admin=True)


def test_active_connection_makes_developed_provider_activable_without_commit():
    c = cx.Connection(**{**_openai().__dict__, "status": "activee", "enabled": True})
    pairs = cx.active_providers([c])
    assert pairs == {("llm", "openai"), ("embedding", "openai")}
    try:
        assert F.status("llm", "openai") == "disponible"
        F.set_operational(pairs | {("llm", "azure_openai"), ("data", "memory")})
        assert F.status("llm", "openai") == "validé" and F.status("embedding", "openai") == "validé"
        assert F.status("llm", "azure_openai") == "prévu" and F.status("data", "memory") == "test"
        F.require_activable("llm", "openai")
        assert "openai" in F.routing_targets("databricks")
        assert any(r["detail"].startswith("validé en exploitation") for r in F.catalogue())
    finally:
        F.set_operational(set())
    assert F.status("llm", "openai") == "disponible"


def test_settings_overlay_feeds_openai_builder():
    from backend.providers.openai_llm import build_llm
    c = cx.Connection(**{**_openai(timeout_s=45, retries=2).__dict__, "status": "activee", "enabled": True})
    s = cx.SettingsOverlay(SimpleNamespace(data_provider="databricks"), cx.settings_overlay([c]))
    p = build_llm(s, SimpleNamespace(), "u")
    assert p.enabled and p.models == ("gpt-4.1",) and p.timeout_s == 45 and p.retries == 2
    assert s.data_provider == "databricks"
    assert cx.settings_overlay([_openai()]) == {}          # non activée : aucun effet


def test_form_builder_validates_json_and_assigns_id():
    base = cx.new_connection("openai", "", connection_id="")
    c = pc.connection_from_form(base, "openai", name="OA", workspace_id="default", endpoint="https://api.openai.com/v1",
                                port=443, protocol="https", api_version="", auth_method="bearer",
                                secret_ref="env:OPENAI_API_KEY", tenant_id="", client_id="",
                                resources='{"models": ["gpt-4.1"]}', params="{}", timeout_s=30, retries=3)
    assert c.connection_id.startswith("cx_") and c.resources == {"models": ["gpt-4.1"]}
    with pytest.raises(ValueError, match="JSON"):
        pc.connection_from_form(base, "openai", name="OA", resources="{", params="{}")
    assert pc.connection_rows([c])[0]["Secret (référence)"] == "env:OPENAI_API_KEY"


def test_vector_columns_configurable(monkeypatch):
    from backend.providers.databricks_factory import build_vector_store
    monkeypatch.setenv("AI_STUDIO_VECTOR_COLUMNS", "chunk_id,content,file_name")
    v = build_vector_store(SimpleNamespace(), SimpleNamespace(workspace=SimpleNamespace(vector_search_indexes=object())), "u")
    assert v.columns == ["chunk_id", "content", "file_name"]
