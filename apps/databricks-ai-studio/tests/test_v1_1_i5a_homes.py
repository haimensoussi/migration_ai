"""V1.1 I5a (L02-L04, L03, L13, S57) — Accueil Factory, accueil Workspace, bandeau, sélecteur, états de workflow."""
from pathlib import Path

import pytest

from backend.eia_factory import OrgRegistry
from backend.factory import demos as D
from backend.factory import portal_model as PM
from backend.factory.service import build_service
from ui import navigation as N
from ui import wf_status as WS

ROOT = Path(__file__).resolve().parents[1]
A = "alice@sncf.fr"


def discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    disc = {"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []}
    return disc, [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables]


def demos():
    svc, reg = build_service(), OrgRegistry()
    orgs = {k: D.build(svc, reg, k, discover, A)[1] for k in D.DEMOS}
    return svc, reg, orgs


# -- navigation et services ---------------------------------------------------------------------------------------
def test_factory_space_added_and_v1_navigation_unchanged():
    spaces = dict(N.SPACES)
    assert [f for f, _, _ in spaces["Factory"]] == [PM.FACTORY_HOME, PM.WORKSPACE_HOME, "views/factory_portal.py",
                                                    "views/business_portal.py", "views/factory_cockpit.py"]   # I5b, I5c
    assert N.DEFAULT_PAGE == "views/accueil.py" and list(spaces)[0] == "Accueil"
    for space in ("Accueil", "Transformer", "Construire", "Piloter", "Jumeaux", "Gouverner"):
        assert space in spaces
    files = [f for _, items in N.SPACES for f, _, _ in items]
    assert len(files) == len(set(files))


def test_thirteen_services_without_dead_link():
    registered = {f for _, items in N.SPACES for f, _, _ in items}
    assert len(PM.SERVICES) == 13 and len({p for _, p, _ in PM.SERVICES}) == 13
    for label, page, _ in PM.SERVICES:
        assert page in registered and (ROOT / page).is_file(), label


# -- modèles -------------------------------------------------------------------------------------------------------
def test_factory_home_model_counts_from_manifests():
    svc, reg, _ = demos()
    m = svc.find("HR Intelligence")
    p = svc.workflows.propose("archive", A, set(), m.workspace_id)
    svc.workflows.approve(p.proposal_id, A)
    model = PM.factory_home(svc, lambda ref: ref in reg.orgs)
    assert len(model["cartes"]) == 4 and dict(model["kpis"])["Workspaces actifs"] == 3
    assert dict(model["kpis"])["Workspaces archivés"] == 1 and dict(model["kpis"])["Workspaces conformes"] == "3/3"
    assert all(c["organisation"] for c in model["cartes"]) and all(c["conformite"] == "12/12" for c in model["cartes"])
    assert not any(c["organisation"] for c in PM.factory_home(svc)["cartes"])       # organisation inconnue


def test_workspace_home_four_dimensions_org_chart_and_recent_works():
    svc, reg, orgs = demos()
    for key, org in orgs.items():
        m = svc.find(D.load(key)["nom"])
        model = PM.workspace_home(svc, m.workspace_id, org)
        assert list(model["dimensions"]) == list(PM.DIMENSIONS)
        assert model["principal"] and model["organigramme"].startswith("<svg")
        assert model["dimensions"]["Données"]["valeur"] == len(D.load(key)["sources"])
        assert model["dimensions"]["Intelligence"]["valeur"] == len(org["eia"]["agents"])
        assert 0 < len(model["travaux"]) <= PM.MAX_RECENT and model["travaux"][0]["action"] == "org"
        assert model["bandeau"]["derniere_activite"] == model["travaux"][0]
    bare = PM.workspace_home(svc, svc.find("HR Intelligence").workspace_id, None)
    assert bare["organigramme"] is None and bare["dimensions"]["Intelligence"]["detail"] == "Organisation non générée"


def test_workflow_status_badge_and_timeline():
    assert WS.label("proposee") == "En attente de validation" and WS.label("echec").startswith("Échec")
    for s in WS.STATES:
        assert WS.label(s) in WS.badge(s)
    assert "&lt;x&gt;" in WS.badge("<x>")
    t = WS.timeline("create", [("WF-AG01", "Leader", "fait"), ("WF-AG05", "Validation", "interrompu")])
    assert "WF-CREATE" in t and "● WF-AG01" in t and "✕ WF-AG05" in t


# -- pages (AppTest) ----------------------------------------------------------------------------------------------
def test_pages_compile():
    for page in (PM.FACTORY_HOME, PM.WORKSPACE_HOME, "ui/workspace_header.py", "ui/wf_status.py"):
        compile((ROOT / page).read_text(encoding="utf-8"), page, "exec")


@pytest.fixture
def pages(monkeypatch):
    pytest.importorskip("streamlit.testing.v1")
    from ui import state
    svc, reg, orgs = demos()
    monkeypatch.setattr(state, "factory_service", lambda: svc)
    monkeypatch.setattr(state, "org_registry", lambda: reg)
    monkeypatch.chdir(ROOT)
    return svc, reg, orgs


def app(page):
    st_testing = pytest.importorskip("streamlit.testing.v1")
    return st_testing.AppTest.from_file(str(ROOT / page), default_timeout=30)


def test_factory_home_page_renders_cards_kpis_and_services(pages):
    at = app(PM.FACTORY_HOME)
    at.run()
    assert not at.exception
    text = " ".join(m.value for m in at.markdown)
    for name in ("Finance Intelligence", "HR Intelligence", "Project Intelligence", "SNCF Network Intelligence"):
        assert name in text
    assert "Workspaces actifs" in text and len([c for c in at.caption if c.value in {d for _, _, d in PM.SERVICES}]) == 13


def test_workspace_home_page_dimensions_org_chart_and_switch(pages):
    svc, _, _ = pages
    at = app(PM.WORKSPACE_HOME)
    at.run()
    assert not at.exception
    assert [m.label for m in at.metric] == list(PM.DIMENSIONS)
    assert any("<svg" in m.value for m in at.markdown)
    first = at.selectbox(key="wf_workspace").value
    other = next(w["workspace_id"] for w in svc.workspaces() if w["workspace_id"] != first)
    at.selectbox(key="wf_workspace").set_value(other).run()
    assert not at.exception
    name = svc.engine.get(other).name
    assert any(name in m.value for m in at.markdown)
    org = pages[1].orgs[svc.engine.get(other).org_ref]
    agent = sorted(org["eia"]["agents"])[-1]
    next(s for s in at.selectbox if s.label == "Détail").set_value(agent).run()
    assert not at.exception
    assert any(org["eia"]["agents"][agent]["nom"] in m.value for m in at.markdown)          # S58 panneau de détail


def test_pages_show_empty_state_without_workspace(monkeypatch):
    pytest.importorskip("streamlit.testing.v1")
    from ui import state
    monkeypatch.setattr(state, "factory_service", lambda: build_service())
    monkeypatch.setattr(state, "org_registry", lambda: OrgRegistry())
    monkeypatch.chdir(ROOT)
    for page in (PM.FACTORY_HOME, PM.WORKSPACE_HOME):
        at = app(page)
        at.run()
        assert not at.exception and any("Aucun Workspace" in i.value for i in at.info), page
