"""Fonctionnalités partielles complétées : F12, F24, F76, F95, F102, F103, F104."""
from pathlib import Path

from react_poc.api import completion_routes as CR

ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "react_poc/web/src"


def _tree_ok(elements):
    names = [e["texte"] for e in elements]
    assert len(names) == len(set(names)), "noms dupliqués : le rendu hiérarchique les fusionnerait"
    assert all(e.get("parent") in set(names) for e in elements if e.get("parent"))
    assert sum(1 for e in elements if not e.get("parent")) == 1


def test_mesh_map_is_a_single_rooted_tree():
    mesh = {"domaines": [{"domaine": "PTE", "equipes": [
        {"equipe": "Analyse", "chef": {"nom": "Chef A"}, "membres": [{"nom": "Romane", "statut": "publie"}]},
        {"equipe": "Carto", "chef": None, "membres": [{"nom": "Romane", "statut": "publie"}]}]},
        {"domaine": "UDR", "equipes": [{"equipe": "Analyse", "chef": None, "membres": []}]}],
        "hors_equipe": ["Gael"]}
    el = CR.mesh_map_elements(mesh)
    _tree_ok(el)
    assert any(e["texte"] == "Gael · hors équipe" for e in el)


def test_team_org_tree_with_lead_and_members():
    teams = [{"team_id": "t1", "name": "Analyse", "filiere": "PTE", "status": "publie", "lead_agent_id": "c",
              "members": ["r", "m"]},
             {"team_id": "t2", "name": "Carto", "filiere": None, "status": "brouillon", "lead_agent_id": None,
              "members": ["r"]}]
    el = CR.team_org_elements(teams, {"c": "Chef", "r": "Romane", "m": "Margot"})
    _tree_ok(el)
    assert {"Filière PTE", "Filière Transverse"} <= {e["texte"] for e in el}
    assert next(e for e in el if e["texte"] == "Romane · Analyse")["parent"] == "Chef · chef Analyse"


def test_routes_registered():
    from react_poc.api.main import app
    routes = {getattr(r, "path", "") for r in app.routes}
    for p in ("/api/mesh/map", "/api/teams/org", "/api/teams/mine", "/api/teams", "/api/teams/{team_id}/status",
              "/api/teams/{team_id}/history", "/api/maker/flux/{flux_id}/history"):
        assert p in routes, p


def test_writes_reuse_team_repository_rules():
    src = (ROOT / "react_poc/api/completion_routes.py").read_text(encoding="utf-8")
    st = src.split("def team_status", 1)[1].split("\n@router", 1)[0]
    assert "trepo.set_status(team_id, body.statut, sess.email)" in st and "403" in st
    cr = src.split("def team_create", 1)[1].split("\n@router", 1)[0]
    assert "trepo.save(" in cr and "create_lead" in cr and "non accessibles" in cr
    # _sync_lead modifie le chef : jamais l'agent d'un autre propriétaire (hors administrateur) ; cache des agents rafraîchi
    assert 'lead.get("owner") != sess.email' in cr and "sess.agents(force=True)" in cr
    fh = src.split("def flux_history", 1)[1]
    assert "user_name = :u" in fh                       # appels des autres visibles seulement pour un administrateur


def test_frontend_wiring():
    gov = (WEB / "pages/Governance.tsx").read_text(encoding="utf-8")
    assert "<ProposalFrise" in gov and "<RunFrise" in gov
    teams = (WEB / "pages/TeamPages.tsx").read_text(encoding="utf-8")
    for t in ("Organigramme des équipes", "Créer une équipe", "Mes équipes"):
        assert f'"{t}"' in teams
    assert "<MeshMapPanel" in (WEB / "pages/PlatformPages.tsx").read_text(encoding="utf-8")
    assert "<FluxHistoryPanel" in (WEB / "pages/MakerPages.tsx").read_text(encoding="utf-8")
    vis = (WEB / "components/hakim/HakimVisual.tsx").read_text(encoding="utf-8")
    assert 'type: "scatter"' in vis and "présentés en tableau dans cette version" not in vis
