"""HAKIM React : fichiers Excel et resultats de l'Agent Mesh (react_poc/api/hakim_outputs.py + routes)."""
import base64

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.security import UserIdentity  # noqa: E402
from react_poc.api import hakim_outputs as HO  # noqa: E402
from react_poc.api import hakim_service as HS  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from tools.smartart_tools import build_smartart  # noqa: E402

XLSX = b"PK\x03\x04 contenu xlsx"


@pytest.fixture
def env(monkeypatch):
    sess = H.UserSession("k", None, None, UserIdentity(email="dev@test.local", mode="developpement"))
    s = HS.new_state()
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(HS, "state", lambda _sess: s)
    return TestClient(M.app), s


def _xl(title="Ventes"):
    return {"titre": title, "nom_fichier": f"{title}.xlsx", "contenu_b64": base64.b64encode(XLSX).decode()}


def test_excel_reference_then_download(env):
    c, s = env
    ref = HO.register_excel(s, _xl())
    assert ref == {"id": "F1", "titre": "Ventes", "nom_fichier": "Ventes.xlsx"}       # le message ne porte pas le contenu
    assert HO.register_excel(s, {"titre": "vide"}) is None
    r = c.get("/api/hakim/files/F1")
    assert r.status_code == 200 and r.content == XLSX
    assert r.headers["content-type"].startswith("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert "Ventes.xlsx" in r.headers["content-disposition"] and r.headers["cache-control"] == "no-store"
    assert c.get("/api/hakim/files/F9").status_code == 404


def test_mesh_view_keeps_route_delegation_and_outputs(env):
    c, s = env
    sa = build_smartart("processus", "Cl\u00f4ture", [{"texte": "Collecte"}, {"texte": "Contr\u00f4le"}, {"texte": "Publication"}])
    chart = {"type": "barres", "titre": "CA", "x": "m", "y": "v", "colonnes": ["m", "v"], "lignes": [{"m": "a", "v": 1}],
             "requete": "SELECT 1"}
    mesh = {"acheminement": "HakimAI \u2192 Finance \u2192 Chef (chef) \u2192 Analyste", "events": [
        {"tool_id": "ask_agent", "status": "succes", "arguments": {"agent": "analyste", "question": "CA par mois ?"},
         "result": {"agent_affiche": "Analyste", "reponse": "Voici le CA.", "outils": [{"outil": "run_sql", "statut": "succes"}],
                    "_ui_charts": [chart], "_ui_excels": [_xl("CA")],
                    "_ui_kpis": [{"titre": "KPI", "indicateurs": [{"libelle": "CA", "valeur_affichee": "1 M\u20ac"}]}]},
         "error": None, "duration_ms": 900},
        {"tool_id": "render_smartart", "status": "succes", "arguments": {}, "result": {"_ui_smartart": sa}, "error": None,
         "duration_ms": 5},
        {"tool_id": "run_sql", "status": "erreur", "arguments": {}, "result": None, "error": "Table absente", "duration_ms": 3}]}
    m = HO.mesh_view(s, mesh)
    assert m["acheminement"].endswith("Analyste") and len(m["etapes"]) == 3
    d, sm, err = m["etapes"]
    assert d["agent"] == "Analyste" and d["question"] == "CA par mois ?" and d["reponse"] == "Voici le CA."
    assert d["visuels"] == ["M1"] and d["excels"][0]["id"] == "F1" and d["kpis"][0]["indicateurs"][0]["valeur"] == "1 M\u20ac"
    assert sm["visuels"] == ["M2"] and err["statut"] == "erreur" and err["erreur"] == "Table absente"
    assert s["visuals"] == {}                                          # les visuels de HAKIM (rapports) ne sont pas touches
    assert c.get("/api/hakim/visuals/M1").json()["titre"] == "CA"
    v = c.get("/api/hakim/visuals/M2").json()
    assert v["type"] == "smartart" and v["forme"] == "processus" and len(v["elements"]) == 3
    assert c.get("/api/hakim/files/F1").content == XLSX
    assert HO.mesh_view(s, None) is None


def test_report_download_html_and_markdown(env):
    """F13 : memes telechargements que report_view.render_report (contenu et nom de fichier)."""
    c, s = env
    s["reports"]["R1"] = {"titre": "Bilan T3 : Finance", "markdown": "# Bilan\n\u00e9t\u00e9", "html": "<h1>Bilan</h1>"}
    h = c.get("/api/hakim/reports/R1/download?format=html")
    assert h.status_code == 200 and h.text == "<h1>Bilan</h1>" and h.headers["content-type"].startswith("text/html")
    assert "Bilan_T3___Finance.html" in h.headers["content-disposition"]
    m = c.get("/api/hakim/reports/R1/download?format=md")
    assert m.status_code == 200 and m.content.decode("utf-8") == "# Bilan\n\u00e9t\u00e9"
    assert "Bilan_T3___Finance.md" in m.headers["content-disposition"]
    assert c.get("/api/hakim/reports/R1/download?format=pdf").status_code == 404
    assert c.get("/api/hakim/reports/R9/download?format=html").status_code == 404
    # rapport produit par un agent de l'equipe : conserve cote serveur, meme telechargement
    mv = HO.mesh_view(s, {"acheminement": "x", "events": [{"tool_id": "generate_report", "status": "succes", "arguments": {},
                         "result": {"_ui_report": {"titre": "R", "markdown": "m", "html": "<p>h</p>"}}}]})
    ref = mv["etapes"][0]["rapports"][0]
    assert ref == {"id": "MR1", "titre": "R"} and "markdown" not in ref
    assert c.get("/api/hakim/reports/MR1/download?format=html").text == "<p>h</p>"
    assert c.get("/api/hakim/reports/MR1").json()["markdown"] == "m"
