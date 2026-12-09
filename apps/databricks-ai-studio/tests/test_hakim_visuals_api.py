"""HAKIM React : contenu des visuels (SmartArt, graphique, carte) servi par /api/hakim/visuals/{id}.

Le SmartArt est construit par le vrai Core (tools.smartart_tools.build_smartart), comme creer_smartart.
"""
import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.security import UserIdentity  # noqa: E402
from react_poc.api import hakim_service as HS  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from tools.smartart_tools import build_smartart  # noqa: E402


@pytest.fixture
def env(monkeypatch):
    sess = H.UserSession("k", None, None, UserIdentity(email="dev@test.local", mode="developpement"))
    s = HS.new_state()
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(HS, "state", lambda _sess: s)
    return TestClient(M.app), s


def test_org_chart_is_served_as_structure_not_dot(env):
    c, s = env
    sa = build_smartart("hierarchie", "Organigramme Finance", [
        {"texte": "Direction", "detail": "DAF"}, {"texte": "Comptabilit\u00e9", "parent": "Direction"},
        {"texte": "Contr\u00f4le de gestion", "parent": "Direction"}, {"texte": "Paie", "parent": "Comptabilit\u00e9"}])
    s["visuals"]["V1"] = {"id": "V1", **sa, "type": "smartart", "forme": sa["type"], "requete": "", "colonnes": [], "lignes": []}
    v = c.get("/api/hakim/visuals/V1").json()
    assert v["type"] == "smartart" and v["forme"] == "hierarchie" and v["titre"] == "Organigramme Finance"
    assert [e["texte"] for e in v["elements"]] == ["Direction", "Comptabilit\u00e9", "Contr\u00f4le de gestion", "Paie"]
    assert [e["parent"] for e in v["elements"]] == ["", "Direction", "Direction", "Comptabilit\u00e9"]
    assert "dot" not in v


def test_chart_rows_are_capped_and_flagged(env):
    c, s = env
    rows = [{"mois": f"M{i}", "ca": i} for i in range(HS.MAX_VISUAL_ROWS + 10)]
    s["visuals"]["V2"] = {"id": "V2", "type": "barres", "titre": "CA", "x": "mois", "y": "ca", "colonnes": ["mois", "ca"],
                          "lignes": rows, "requete": "SELECT 1", "tronque": False}
    v = c.get("/api/hakim/visuals/V2").json()
    assert v["type"] == "barres" and len(v["lignes"]) == HS.MAX_VISUAL_ROWS and v["tronque"] is True
    assert v["requete"] == "SELECT 1" and v["x"] == "mois" and v["y"] == "ca"


def test_map_points_and_unknown_visual(env):
    c, s = env
    s["visuals"]["V3"] = {"id": "V3", "type": "carte", "titre": "Sites", "requete": "SELECT lat",
                          "carte": {"nombre_points": 2, "infobulle": ["site"],
                                    "_ui_points": [{"_lat": 48.8, "_lon": 2.3, "site": "Paris"}, {"_lat": 45.7, "_lon": 4.8, "site": "Lyon"}]}}
    v = c.get("/api/hakim/visuals/V3").json()
    assert v["type"] == "carte" and v["nombre_points"] == 2 and [p["site"] for p in v["points"]] == ["Paris", "Lyon"]
    assert c.get("/api/hakim/visuals/V9").status_code == 404
