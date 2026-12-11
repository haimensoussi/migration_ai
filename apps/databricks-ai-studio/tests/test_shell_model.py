"""Modele du shell React (ex ui/discovery_icons, ui/denf_pages, ui/denf_mesh) : tests repris de l'interface Streamlit retiree."""
import pytest

from backend.eia_factory import OrgRegistry
from backend.factory import demos as D
from backend.factory.service import build_service
from react_poc.api import shell_model as S

A = "alice@sncf.fr"


def _discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    return ({"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []},
            [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables])


@pytest.fixture(scope="module")
def orgs():
    svc, reg = build_service(), OrgRegistry()
    return {k: D.build(svc, reg, k, _discover, A)[1] for k in D.DEMOS}


def test_presentation_guideline_appended_not_replacing():
    out = S.with_presentation("Tu es SQL Assistant.")
    assert out.startswith("Tu es SQL Assistant.") and S.PRESENTATION_GUIDELINE in out
    assert S.with_presentation(out) == out and S.with_presentation("") == S.PRESENTATION_GUIDELINE


def test_search_hits_cover_registries_and_need_two_chars():
    class Tool:
        name, description, category = "Compteur gares", "compte les gares", "sql"
    ws = [{"workspace_id": "w1", "nom": "Finance Intelligence", "domaine": "finance"}]
    agents = [{"name": "Analyste budget", "category": "finance"}]
    teams = [{"name": "\u00c9quipe Finance"}]
    assert S.search_hits("f", ws, agents, teams, [Tool()]) == []
    types = {h["type"] for h in S.search_hits("finance", ws, agents, teams, [Tool()])}
    assert types == {"Workspace", "Agent", "\u00c9quipe"}
    hit = S.search_hits("gares", ws, agents, teams, [Tool()])
    assert [h["type"] for h in hit] == ["Outil"] and hit[0]["page"] == "views/tool_catalog.py"


def test_mesh_payload_matches_real_organisation(orgs):
    from backend import org_chart as OC
    for org in orgs.values():
        p = S.payload(org)
        t = OC.tree(org, S.LAYERS_DEFAULT)
        assert {n["id"] for n in p["nodes"]} == set(t["noeuds"]) and p["root"] == t["racine"]
        assert all(a in t["noeuds"] and b in t["noeuds"] for a, b in p["edges"])
    assert set(S.NODE_PAGES) == {"agent", "manager", "racine"}


def test_menu_actions_and_no_streamlit():
    import sys
    assert [label for _, label, _ in S.ACTIONS] == ["Maker Studio", "Business Portal"]
    assert "streamlit" not in sys.modules or not any(m.startswith("ui.") for m in sys.modules)
