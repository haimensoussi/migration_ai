"""Chat d'agent : les sorties des outils (graphiques, SmartArt/organigrammes, cartes, KPI, Excel, rapports), directes,
déléguées (ask_agent) ou d'une équipe (demander_a_equipe), sont renvoyées et servies comme dans HAKIM."""
import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.agent_runtime import ToolEvent  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import migration_routes as MR  # noqa: E402

CHART = {"type": "barres", "titre": "CA par région", "x": "region", "y": "ca", "colonnes": ["region", "ca"],
         "lignes": [{"region": "IDF", "ca": 106.0}], "requete": "SELECT 1", "tronque": False}
ORG = {"type": "organigramme", "titre": "Équipe Ventes", "elements": [{"id": "a", "libelle": "Chef"}], "liens": []}
XLS = {"titre": "Export", "nom_fichier": "ventes.xlsx", "contenu_b64": "UEsDBA=="}
REP = {"titre": "Bilan ventes", "markdown": "# Bilan", "html": "<h1>Bilan</h1>"}
KPI = {"titre": "CA", "indicateurs": [{"libelle": "CA HT", "valeur": 1, "valeur_affichee": "1 €"}]}


def ev(tool, result, status="succes", args=None):
    return ToolEvent(call_id="c", tool_id=tool, arguments=args or {}, status=status, result=result)


class Res:
    def __init__(self, events):
        self.events, self.new_messages = events, [{"role": "assistant", "content": "Voici."}]


@pytest.fixture
def sess(monkeypatch):
    s = H.UserSession("k", None, None, UserIdentity(email="dev@test.local", mode="developpement"))
    s.is_admin = lambda: False
    monkeypatch.setattr(H, "session_for", lambda headers: s)
    return s


def test_direct_delegated_and_team_outputs_are_returned_and_served(sess):
    res = Res([
        ev("execute_sql", {"lignes": 3}),                                          # sans sortie : pas d'étape
        ev("render_chart", {"titre": "CA", "_ui_chart": CHART}),
        ev("render_smartart", {"titre": "Org", "_ui_smartart": ORG}),
        ev("render_kpi", {"_ui_kpi": KPI}),
        ev("export_excel", {"_ui_excel": XLS}),
        ev("generate_report", {"_ui_report": REP}),
        ev("render_chart", None, status="erreur"),
        ev("ask_agent", {"agent_affiche": "Analyse Ventes", "statut": "succes", "reponse": "ok",
                         "_ui_charts": [CHART], "_ui_excels": [XLS]}, args={"agent": "analyse", "question": "q"}),
        ev("demander_a_equipe", {"_ui_mesh": {"acheminement": "chef", "events": [
            {"tool_id": "render_chart", "status": "succes", "arguments": {}, "result": {"_ui_chart": CHART}}]}}),
    ])
    out = MR._chat_reply({"conv": "x"}, res, [], sess)
    steps = out["sorties"]
    assert [s["outil"] for s in steps] == ["render_chart", "render_smartart", "render_kpi", "export_excel",
                                          "generate_report", "ask_agent", "render_chart"]
    assert out["reponse"] == "Voici." and len(out["outils"]) == 9                 # lignes d'outils conservées
    deleg = steps[5]
    assert deleg["agent"] == "Analyse Ventes" and len(deleg["visuels"]) == 1 and len(deleg["excels"]) == 1
    c = TestClient(M.app)
    v = c.get(f"/api/hakim/visuals/{steps[0]['visuels'][0]}")
    assert v.status_code == 200 and v.json()["titre"] == "CA par région" and v.json()["lignes"]
    sa = c.get(f"/api/hakim/visuals/{steps[1]['visuels'][0]}").json()
    assert sa["type"] == "smartart" and sa["forme"] == "organigramme" and sa["elements"]
    assert steps[2]["kpis"][0]["indicateurs"][0]["valeur"] == "1 €"
    f = c.get(f"/api/hakim/files/{steps[3]['excels'][0]['id']}")
    assert f.status_code == 200 and f.content.startswith(b"PK")
    r = c.get(f"/api/hakim/reports/{steps[4]['rapports'][0]['id']}/download?format=md")
    assert r.status_code == 200 and r.text == "# Bilan"


def test_no_session_or_no_events_gives_no_outputs(sess):
    assert MR._chat_reply({"conv": "x"}, Res([]), [], sess)["sorties"] == []
    assert MR._chat_reply({"conv": "x"}, Res([ev("render_chart", {"_ui_chart": CHART})]), [])["sorties"] == []
