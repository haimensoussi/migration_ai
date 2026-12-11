"""V1.1 I5a (L02-L04, L03, L13, S57) — Accueil Factory, accueil Workspace, bandeau, sélecteur, états de workflow."""
from pathlib import Path

import pytest

from backend.eia_factory import OrgRegistry
from backend.factory import demos as D
from backend.factory import portal_model as PM
from backend.factory.service import build_service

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




# -- pages (AppTest) ----------------------------------------------------------------------------------------------




def app(page):
    st_testing = pytest.importorskip("streamlit.testing.v1")
    return st_testing.AppTest.from_file(str(ROOT / page), default_timeout=30)






