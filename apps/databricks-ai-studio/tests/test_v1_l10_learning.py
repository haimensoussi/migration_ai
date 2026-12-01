"""V1 L10 : Learning Center — bilans prévu / réalisé (Action Center, EIA), enseignements validés par second regard,
mémoire par Workspace, réutilisation tracée (critère « enseignement validé réutilisé »), outil HAKIM."""
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import hakim
from backend import learning as LN
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from tools.learning_tools import consulter_enseignements

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
ENS = "Prévoir un fournisseur de secours dès le lancement des achats de rails."


@pytest.fixture
def lc():
    db = MemoryDatabase()
    db.load_script((ROOT / "database/learning_schema.sql").read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    return LN.LearningCenter(InMemoryDataProvider(db, "app"), T)


def test_bilan_action_mission():
    acts = [{"status": "executee", "created_at": "2026-12-01T10:00:00", "executed_at": "2026-12-01T12:00:00"},
            {"status": "echec", "error": "ConnectionError: DNS"}, {"status": "annulee"}]
    b = LN.bilan_action_mission({"mission_id": "MI-1", "title": "M", "decision_id": "D-1"}, acts)
    assert (b["prevu"], b["realise"], b["echecs"], b["annulees"], b["en_cours"]) == (3, 1, 1, 1, 0)
    assert b["taux_realisation"] == 0.333 and b["delai_moyen_h"] == 2.0 and b["evaluable"]
    assert any("DNS" in c for c in b["constats"]) and "causalité" in b["limite"]
    p = LN.bilan_action_mission({"mission_id": "MI-2"}, [{"status": "preparee"}])
    assert not p["evaluable"] and p["en_cours"] == 1
    assert LN.bilan_action_mission({}, [])["taux_realisation"] is None


def test_bilan_eia_mission():
    learn = {"mission_id": "m1", "taches_total": 4, "taches_faites": 4, "evaluable": True, "limite": "x",
             "comparaisons": [{"metric": "ponct", "dimension": "", "evaluable": True, "ecart": 1.5, "unite_ecart": "points",
                               "favorable": True}, {"metric": "k2", "dimension": "Nord", "evaluable": False}]}
    b = LN.bilan_eia_mission(learn)
    assert b["kpi_evalues"] == 1 and b["kpi_favorables"] == 1 and "+1.5 points (favorable)" in b["constats"][0]
    nb = LN.bilan_eia_mission({"mission_id": "m2", "evaluable": False, "motif": "mission non clôturée"})
    assert not nb["evaluable"] and "non clôturée" in nb["constats"][-1]


def test_propose_validate_second_regard(lc):
    with pytest.raises(ProviderConfigError, match="trop court"):
        lc.propose(title="t", enseignement="court", kind="pattern", user="a@sncf.fr", workspace_key="domain:sc")
    with pytest.raises(ProviderConfigError, match="rattaché à un Workspace"):
        lc.propose(title="t", enseignement=ENS, kind="pattern", user="a@sncf.fr")
    r = lc.propose(title="Rails", enseignement=ENS, kind="pattern", user="a@sncf.fr", workspace_key="domain:sc",
                   source_kind="mission_action", source_id="MI-1")
    assert r["status"] == "propose" and lc.memory(["domain:sc"]) == []          # pas en mémoire avant validation
    with pytest.raises(DataPermissionError, match="Validation réservée"):
        lc.decide(r["lesson_id"], "v@sncf.fr", "valide")
    with pytest.raises(DataPermissionError, match="Second regard"):
        lc.decide(r["lesson_id"], "a@sncf.fr", "valide", may_validate=True)
    with pytest.raises(ProviderConfigError, match="Motif"):
        lc.decide(r["lesson_id"], "v@sncf.fr", "refuse", may_validate=True)
    v = lc.decide(r["lesson_id"], "v@sncf.fr", "valide", may_validate=True)
    assert v["status"] == "valide" and v["validated_by"] == "v@sncf.fr"
    with pytest.raises(ProviderConfigError, match="déjà traité"):
        lc.decide(r["lesson_id"], "v@sncf.fr", "refuse", "x", may_validate=True)
    assert [x["lesson_id"] for x in lc.inbox("v@sncf.fr", ["domain:sc"], True)] == []


def test_memory_scope_and_reuse(lc):
    a = lc.propose(title="Rails", enseignement=ENS, kind="pattern", user="a@sncf.fr", workspace_key="domain:sc")
    e = lc.propose(title="Nuits", enseignement="Garder 15 % de nuits de réserve sur les chantiers de nuit.",
                   kind="hypothese", user="a@sncf.fr", scope="entreprise")
    for x in (a, e):
        lc.decide(x["lesson_id"], "v@sncf.fr", "valide", may_validate=True)
    assert {r["lesson_id"] for r in lc.memory(["domain:sc"])} == {a["lesson_id"], e["lesson_id"]}
    assert [r["lesson_id"] for r in lc.memory(["domain:pte"])] == [e["lesson_id"]]       # mémoire par Workspace
    assert [r["lesson_id"] for r in lc.memory(["domain:sc"], "fournisseur rails")] == [a["lesson_id"]]
    with pytest.raises(DataPermissionError):
        lc.reuse(a["lesson_id"], "b@sncf.fr", "x", ["domain:pte"])
    lc.reuse(a["lesson_id"], "b@sncf.fr", "mission suivante", ["domain:sc"], "domain:sc")
    lc.reuse(a["lesson_id"], "c@sncf.fr", "autre", ["domain:sc"])
    assert lc.reuse_counts() == {a["lesson_id"]: 2}
    p = lc.propose(title="P", enseignement=ENS, kind="pattern", user="a@sncf.fr", workspace_key="domain:sc")
    with pytest.raises(ProviderConfigError, match="validé"):
        lc.reuse(p["lesson_id"], "a@sncf.fr", "x", ["domain:sc"])


def test_promote_and_retire(lc):
    a = lc.propose(title="Rails", enseignement=ENS, kind="pattern", user="a@sncf.fr", workspace_key="project:x")
    with pytest.raises(ProviderConfigError):
        lc.promote(a["lesson_id"], "v@sncf.fr", True)
    lc.decide(a["lesson_id"], "v@sncf.fr", "valide", may_validate=True)
    up = lc.promote(a["lesson_id"], "v@sncf.fr", True)
    assert up["scope"] == "domaine" and up["status"] == "propose" and up["version"] == 2
    with pytest.raises(ProviderConfigError, match="Motif"):
        lc.retire(a["lesson_id"], "v@sncf.fr", "", True)
    assert lc.retire(a["lesson_id"], "v@sncf.fr", "obsolète", True)["status"] == "retire"
    assert lc.memory(["project:x"]) == []


def test_hakim_tool_reads_memory_and_traces_reuse(lc):
    a = lc.propose(title="Rails", enseignement=ENS, kind="pattern", user="a@sncf.fr", workspace_key="domain:sc")
    lc.decide(a["lesson_id"], "v@sncf.fr", "valide", may_validate=True)
    spec = next(t for t in hakim.TOOLS if t.tool_id == "consulter_enseignements")
    assert spec.read_only
    plat = SimpleNamespace(user="u@sncf.fr", learning=(lc, ["domain:sc"], "domain:sc"))
    import tools.learning_tools as m
    m_p = m._p
    m._p = lambda ctx: plat
    try:
        out = consulter_enseignements(SimpleNamespace(), "fournisseur rails")
    finally:
        m._p = m_p
    assert out["enseignements"][0]["id"] == a["lesson_id"] and "règle officielle" in out["consigne"]
    assert lc.reuse_counts() == {a["lesson_id"]: 1}
    assert "consulter_enseignements" in hakim.EIA_INSTRUCTIONS


def test_ui_wiring_l10():
    n = (ROOT / "ui/navigation.py").read_text(encoding="utf-8")
    assert "views/learning.py" in n
    v = (ROOT / "views/hakim.py").read_text(encoding="utf-8")
    assert "plat.learning = (state.learning_center()" in v
