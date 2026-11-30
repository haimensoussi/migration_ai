"""V1 L6 : Team Builder trois modes (même objet, TB1), organigramme (FB32), test multi-agents avant publication
(OPT-09, TB2), Team Blueprint (TB4), dédoublonnage des tâches (OPT-16)."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import team_design as TD
from backend import teams as TM
from backend.runtime import team_testing as TT
from backend.runtime.dedup import TaskDeduplicator, task_key

ROOT = Path(__file__).resolve().parents[1]
AG = [
    {"agent_id": "lead", "name": "Chef Gares", "description": "coordonne l'équipe gares", "status": "publie",
     "tool_ids": ["agent:fre", "agent:carte"]},
    {"agent_id": "fre", "name": "Analyste fréquentation", "description": "fréquentation des gares voyageurs",
     "status": "publie", "tool_ids": ["execute_sql"]},
    {"agent_id": "carte", "name": "Cartographe", "description": "carte du réseau et des gares", "status": "publie",
     "tool_ids": ["render_map"]},
    {"agent_id": "kpi", "name": "AG01 Data Intelligence", "description": "perception exploration données KPI anomalies",
     "status": "publie", "tool_ids": ["eia_kpi"]},
    {"agent_id": "brou", "name": "Brouillon", "description": "gares", "status": "brouillon", "tool_ids": []},
]


def test_three_modes_same_object_tb1():
    m = TD.manual("Équipe Gares", "Analyser les gares", "lead", ["fre", "carte"], "Transverse", "o@sncf.fr")
    ia = TD.assisted("analyser la fréquentation et la carte des gares", AG, name="Équipe Gares IA")
    bp = TD.from_blueprint("equipe_surveillance", AG)
    for d in (m, ia, bp):
        x = d.as_dict()
        assert set(x) >= {"mode", "equipe", "roles", "limites", "empreinte", "provenance"}
        assert set(x["equipe"]) == set(TM.normalize({}))
    assert m.mode == "manuel" and m.limits == TD.DEFAULT_LIMITS
    assert TM.validate(m.team, AG, []) == []
    assert "brou" not in ia.team["members"] and set(ia.team["members"]) >= {"fre", "carte"}
    assert ia.team["lead_agent_id"] == "lead" and ia.provenance["nature"] == "mixte"
    assert "kpi" in bp.team["members"] and any("AG02" in g for g in bp.gaps) and any("AG08" in g for g in bp.gaps)


def test_assisted_without_match_reports_gap():
    d = TD.assisted("optimiser les achats de traverses", AG)
    assert d.team["members"] == [] and d.gaps and TM.validate(d.team, AG, [])


def test_blueprints_and_to_blueprint_tb4():
    ids = {b["id"] for b in TD.blueprints()}
    assert {"equipe_metier", "equipe_surveillance", "eia_factory"} <= ids
    with pytest.raises(KeyError):
        TD.from_blueprint("inconnu", AG)
    b = TD.to_blueprint({"name": "Gares", "members": ["fre"], "lead_agent_id": "lead"}, AG)
    assert b["chef"] == "Chef Gares" and b["roles"][0]["outils"] == ["execute_sql"] and b["statut"] == "à valider"


def test_org_chart_operations_fb32():
    t = TM.normalize({"name": "G", "human_owner": "o@sncf.fr", "lead_agent_id": "lead", "members": ["fre", "carte"]})
    ch = TD.org(t, AG)
    assert [n["type"] for n in ch["noeuds"]] == ["humain", "chef", "membre", "membre"]
    assert ("humain", "lead") in ch["liens"] and ("lead", "fre") in ch["liens"]
    assert "digraph" in TD.dot(ch) and "Chef Gares" in TD.dot(ch)
    assert TD.move(t, "carte", -1)["members"] == ["carte", "fre"]
    assert TD.add_member(t, "kpi")["members"] == ["fre", "carte", "kpi"] and TD.add_member(t, "lead")["members"] == t["members"]
    assert TD.remove_member(t, "fre")["members"] == ["carte"]
    assert "fre" not in TD.toggle_primary(t, "fre")["primary"]
    nl = TD.set_lead(t, None)
    assert nl["lead_agent_id"] is None
    df = TD.diff(t, TD.move(TD.add_member(t, "kpi"), "carte", -1))
    assert df["ajoutes"] == ["kpi"] and df["ordre_modifie"] and df["chef"] is None
    assert TD.fingerprint(t) == TD.fingerprint(TD.move(t, "carte", -1))     # l'ordre ne change pas la composition
    assert TD.fingerprint(t) != TD.fingerprint(TD.remove_member(t, "fre"))


def _ask(answers):
    def ask(q):
        a = answers(q)
        if isinstance(a, Exception):
            raise a
        return a
    return ask


def test_multi_agent_test_run_opt09():
    team = TM.normalize({"name": "G", "mission": "gares", "lead_agent_id": "lead", "members": ["fre", "carte"]})
    scs = TT.default_scenarios(team, AG)
    assert len(scs) == 4 and scs[2].membres == ["fre"]
    ok = TT.run(team, scs, _ask(lambda q: {"texte": "Réponse sur les gares", "evenements": [
        {"outil": "agent:fre", "statut": "succes", "agent": "fre"}, {"outil": "agent:carte", "statut": "succes",
                                                                    "agent": "carte"}]}))
    assert ok["reussi"] and ok["synthese"] == "4/4 scénario(s) réussi(s)" and ok["empreinte"] == TD.fingerprint(team)
    bad = TT.run(team, [TT.Scenario("a", ["gares"]), TT.Scenario("b", [], ["carte"]), TT.Scenario("c")],
                 _ask(lambda q: RuntimeError("panne") if q == "c" else
                      {"texte": "rien", "evenements": [{"statut": "erreur", "agent": None}], "en_attente": q == "b"}))
    r = {s["question"]: s["controles"] for s in bad["scenarios"]}
    assert not bad["reussi"] and not r["a"]["mots_attendus"] and not r["a"]["sans_erreur"]
    assert not r["b"]["delegation"] and not r["b"]["sans_ecriture"] and not r["c"]["reponse"]
    with pytest.raises(ValueError, match="TB2"):
        TT.run(team, [TT.Scenario("seul")], _ask(lambda q: {"texte": "x"}))


def test_publish_ready_tb2():
    team = {"lead_agent_id": "lead", "members": ["fre"]}
    fp = TD.fingerprint(team)
    h = lambda ok, f, at: {"action": "test", "changed_at": at, "snapshot": json.dumps({"empreinte": f, "reussi": ok})}  # noqa: E731
    assert not TT.publish_ready([], team)[0]
    assert TT.publish_ready([h(True, fp, "2026-11-30 10:00")], team)[0]
    assert "échoué" in TT.publish_ready([h(True, fp, "2026-11-30 10:00"), h(False, fp, "2026-11-30 11:00")], team)[1]
    assert "changé" in TT.publish_ready([h(True, "autre", "2026-11-30 10:00")], team)[1]


class _Sql:
    def __init__(self, team, tests):
        self.team, self.tests, self.calls = team, tests, []

    def query(self, q, p=None):
        if "team_history" in q:
            return {"rows": self.tests}
        return {"rows": [self.team]}

    def execute(self, q, p=None):
        self.calls.append((q, p))


def _repo(team, tests, require=True):
    from backend.team_repository import TeamRepository
    r = TeamRepository.__new__(TeamRepository)
    r.sql = _Sql(team, tests)
    r.s = SimpleNamespace(table=lambda n: f"c.s.{n}")
    r.agents = SimpleNamespace(list_agents=lambda: AG)
    r.require_test = require
    r.is_admin = lambda u: True
    r.list_teams = lambda include_archived=False: [team]
    return r


def test_repository_blocks_publication_without_test():
    team = {"team_id": "T1", "name": "G", "owner": "o@sncf.fr", "status": "brouillon", "lead_agent_id": "lead",
            "members": ["fre"], "handle": "g"}
    r = _repo(team, [])
    with pytest.raises(ValueError, match="Aucun test"):
        r.set_status("T1", "publie", "admin@sncf.fr")
    snap = json.dumps({"empreinte": TD.fingerprint(team), "reussi": True})
    r = _repo(team, [{"action": "test", "changed_at": "2026-11-30", "snapshot": snap}])
    r.set_status("T1", "publie", "admin@sncf.fr")
    assert any("UPDATE c.s.teams SET status" in q for q, _ in r.sql.calls)
    _repo(team, [], require=False).set_status("T1", "publie", "admin@sncf.fr")       # compatibilité
    r.record_test("T1", "o@sncf.fr", {"empreinte": "x", "reussi": False, "synthese": "0/2", "scenarios": []})
    q, p = r.sql.calls[-1]
    assert "team_history" in q and p["a"] == "test" and json.loads(p["s"])["reussi"] is False


def test_dedup_opt16():
    assert task_key("a", "Quelle est la fréquentation ?") == task_key("a", "  quelle est la frequentation")
    assert task_key("a", "x") != task_key("b", "x")
    d = TaskDeduplicator(window_s=10)
    k = task_key("a", "x")
    assert d.get(k) is None
    d.put(k, {"r": 1})
    assert d.get(k) == {"r": 1} and d.hits == 1
    o = (ROOT / "backend/orchestrator.py").read_text(encoding="utf-8")
    assert "dedup.put(k, out)" in o and '"deduplique": True' in o


def test_ui_wiring():
    v = (ROOT / "views/team_builder.py").read_text(encoding="utf-8")
    assert "TBM.mode_selector()" in v and 'TBM.blueprint_form(me)' in v and "TBM.objective_form(me)" in v
    assert "TBM.test_panel(tid, user.email)" in (ROOT / "views/equipes.py").read_text(encoding="utf-8")
    u = (ROOT / "ui/team_builder_modes.py").read_text(encoding="utf-8")
    assert "icon=" not in u and "record_test" in u and "graphviz_chart" in u
    assert "AI_STUDIO_TEAM_TEST_REQUIRED" in (ROOT / "ui/state.py").read_text(encoding="utf-8")
