"""V0.3 : la page Providers s'affiche (5 onglets) et le parcours Configurer -> Tester -> Valider -> Activer
fonctionne depuis l'interface, sur Providers de test (aucun réseau)."""
from pathlib import Path
from types import SimpleNamespace

import pytest

st_testing = pytest.importorskip("streamlit.testing.v1")

from backend.providers import connections as cx
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.providers.memory_llm import MockLLMProvider

ROOT = Path(__file__).resolve().parents[1]
TBL = "dataops_dev.ai_studio.provider_connections"


@pytest.fixture
def page(monkeypatch):
    from ui import state
    db = MemoryDatabase()
    db.load_script((ROOT / "database/provider_schema.sql").read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    app = SimpleNamespace(data=InMemoryDataProvider(db, "app"))
    settings = SimpleNamespace(tool_admins=("admin@sncf.fr",), full_name=lambda t: f"dataops_dev.ai_studio.{t}",
                               data_provider="memory", llm_provider="mock")
    monkeypatch.setattr(state, "settings", lambda: settings)
    monkeypatch.setattr(state, "current_user", lambda: SimpleNamespace(email="admin@sncf.fr"))
    monkeypatch.setattr(state, "app_providers", lambda: app)
    clear = SimpleNamespace(clear=lambda: None)
    monkeypatch.setattr(state, "active_connections", clear)
    monkeypatch.chdir(ROOT)
    at = st_testing.AppTest.from_file(str(ROOT / "views/providers.py"), default_timeout=30)
    return at, app


def test_page_renders_five_tabs(page):
    at, _ = page
    at.run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Inventaire", "Connexions", "Santé", "Métriques", "Profil du Workspace"]


def test_configure_from_ui_then_lifecycle(page, monkeypatch):
    at, app = page
    at.run()
    form_inputs = {ti.label: ti for ti in at.text_input}
    form_inputs["Nom"].input("OpenAI SNCF")
    form_inputs["Référence du secret"].input("env:OPENAI_API_KEY")
    next(b for b in at.button if b.label.startswith("1. Configurer")).click()
    at.run()
    assert not at.exception
    store = cx.ConnectionStore(app.data, TBL)
    [c] = store.list()
    assert (c.name, c.technology, c.status, c.secret_ref) == ("OpenAI SNCF", "openai", "configuree", "env:OPENAI_API_KEY")
    # Tester (réseau simulé), Valider, Activer : par le magasin, comme les boutons de la page
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    import io, json
    res = cx.test_connection(c, resolver=lambda h, p: [], connect=lambda a, t: None,
                             opener=lambda r, t: io.BytesIO(json.dumps({"data": [{"id": "gpt-4.1"}]}).encode()))
    c = store.activate(store.validate(store.record_test(c, res, actor="admin@sncf.fr", is_admin=True),
                                      actor="admin@sncf.fr", is_admin=True), actor="admin@sncf.fr", is_admin=True)
    at.run()
    assert not at.exception and c.status == "activee"
    assert any("activee" in str(df.value.to_dict()) for df in at.dataframe)
