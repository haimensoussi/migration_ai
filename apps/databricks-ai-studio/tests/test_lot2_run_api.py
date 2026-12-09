"""Lot 2 : RUN (F46 F47 F48 F49 F51 F52 F60 F61). Services du Core simules au niveau de la session : on verifie les
arguments transmis, les droits et les controles de l'API ; les regles metier restent celles du Core."""
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend import learning as LN  # noqa: E402
from backend import write_classes as WC  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import migration_routes as MR  # noqa: E402

USER = "dev@test.local"


class Center:
    def __init__(self):
        self.calls, self.rows = [], {
            "D1": {"decision_id": "D1", "title": "Relance", "status": "validee", "requested_by": USER, "payload_json": '{"a": 1}'},
            "D2": {"decision_id": "D2", "title": "Note", "status": "variante", "requested_by": USER, "decision_comment": "plus court"},
            "D3": {"decision_id": "D3", "title": "Autre", "status": "validee", "requested_by": "x@sncf.fr"},
            "D4": {"decision_id": "D4", "title": "Attente", "status": "en_attente", "requested_by": USER}}

    def get(self, i):
        return self.rows.get(i)

    def history(self, n):
        return list(self.rows.values())

    def decide_batch(self, ids, user, verdict, comment, may_validate=False):
        self.calls.append((list(ids), user, verdict, comment, may_validate))
        if "D9" in ids:
            raise ValueError("Validation par lot : M1 seulement (RV7).")
        return [{"decision_id": i, "status": verdict} for i in ids]


class Actions:
    def __init__(self):
        self.calls = []

    def propose(self, **kw):
        self.calls.append(("propose", kw))
        if kw["level"] == "N4":
            raise ValueError("N4 non ouvert en V1")
        return {"action_id": "A1", "status": "preparee"}

    def mission_from_decision(self, *a):
        self.calls.append(("mission", a))
        return {"mission_id": "M1", "actions": list(a[4])}

    def missions(self, me, keys, may):
        return [{"mission_id": "M1", "title": "Mission 1"}, {"mission_id": "M2", "title": "Mission 2"}]

    def list(self, me, keys, may, mission_id=None):
        return [{"mission_id": mission_id}]


class Lessons:
    def __init__(self):
        self.calls = []

    def propose(self, **kw):
        self.calls.append(kw)
        return {"lesson_id": "L1", "status": "a_valider"}


@pytest.fixture
def world(monkeypatch):
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    center, actions, lessons = Center(), Actions(), Lessons()
    sess.may_validate = lambda: True
    sess.decision_center = lambda: center
    sess.action_center = lambda: actions
    sess.learning_center = lambda: lessons
    sess.workspace_keys = lambda: ["WK1"]
    sess.active_workspace = lambda: NS(workspace=NS(key="WK1"))
    sess.policy_gate = lambda: NS(mode="audit")
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "cached_tools", lambda: [NS(tool_id="flux_ok", category="Flux", status="publie"),
                                                    NS(tool_id="flux_brouillon", category="Flux", status="brouillon"),
                                                    NS(tool_id="sql_x", category="SQL", status="publie")])
    return TestClient(M.app), sess, center, actions, lessons

def test_batch_validation(world):
    c, sess, center, _, _ = world
    r = c.post("/api/decisions-batch", json={"ids": ["D1", "D4"]})
    assert r.status_code == 200 and r.json()["validees"] == 2                                  # F46
    assert center.calls[-1] == (["D1", "D4"], USER, "validee", "Validation par lot", True)
    assert c.post("/api/decisions-batch", json={"ids": ["D9"]}).status_code == 400            # regle RV7 du Core
    assert c.post("/api/decisions-batch", json={"ids": []}).status_code == 400
    sess.may_validate = lambda: False
    assert c.post("/api/decisions-batch", json={"ids": ["D1"]}).status_code == 403


def test_hakim_prefill(world):
    c = world[0]
    t = c.get("/api/decisions/D1/hakim").json()                                             # F47 relancer
    assert t["statut"] == "validee" and "D1" in t["texte"] and '{"a": 1}' in t["texte"]
    t = c.get("/api/decisions/D2/hakim").json()                                             # F47 variante
    assert t["statut"] == "variante" and "plus court" in t["texte"]
    assert c.get("/api/decisions/D3/hakim").status_code == 403
    assert c.get("/api/decisions/D4/hakim").status_code == 400
    assert c.get("/api/decisions/D0/hakim").status_code == 404


def test_policy_log_and_write_classes(world, monkeypatch):
    c, sess = world[0], world[1]
    seen = {}

    def query(sql, *a):
        seen["sql"] = sql
        return {"rows": [{"action": "x", "allowed": False}]}
    monkeypatch.setattr(H, "app_providers", lambda: NS(data=NS(query=query)))
    monkeypatch.setattr(H, "settings", lambda: NS(full_name=lambda t: f"cat.sch.{t}"))
    r = c.get("/api/decisions-policy").json()                                               # F48
    assert r["mode"] == "audit" and r["decisions"] == [{"action": "x", "allowed": False}]
    assert "cat.sch.policy_decisions" in seen["sql"] and "LIMIT 200" in seen["sql"]
    w = c.get("/api/write-classes").json()                                                  # F49
    assert [x["classe"] for x in w["classes"]] == list(WC.CLASSES) and len(w["outils"]) == len(WC.EXPLICIT)
    sess.may_validate = lambda: False
    assert c.get("/api/decisions-policy").status_code == 403


def test_action_and_mission_creation(world):
    c, actions = world[0], world[3]
    f = c.get("/api/actions-form").json()
    assert f["flux"] == ["flux_ok"] and f["workspace"] == "WK1"
    assert {d["decision_id"] for d in f["validees"]} == {"D1", "D3"}
    r = c.post("/api/actions", json={"titre": "Envoyer", "type": "flux", "niveau": "N3", "decision_id": "D1",
                                     "flux_id": "flux_ok", "parametres": {"to": "a"}})
    assert r.status_code == 200                                                             # F51
    kw = actions.calls[-1][1]
    assert kw["payload"] == {"flux_id": "flux_ok", "arguments": {"to": "a"}} and kw["workspace_key"] == "WK1"
    assert kw["user"] == USER and kw["level"] == "N3" and kw["decision_id"] == "D1"
    c.post("/api/actions", json={"titre": "Job", "type": "job", "job_id": 42, "parametres": {"p": 1}})
    assert actions.calls[-1][1]["payload"] == {"job_id": 42, "parameters": {"p": 1}}
    assert c.post("/api/actions", json={"titre": "x", "type": "note", "niveau": "N4"}).status_code == 400
    m = c.post("/api/missions", json={"decision_id": "D1", "titre": "M", "objectif": "o", "taches": ["t1", " ", "t2"]})
    assert m.status_code == 200 and m.json()["actions"] == ["t1", "t2"]                    # F52
    assert actions.calls[-1] == ("mission", ("D1", USER, "M", "o", ["t1", "t2"], "WK1"))


def test_bilans_and_lesson_proposal(world, monkeypatch):
    c, sess, lessons = world[0], world[1], world[4]
    monkeypatch.setattr(LN, "bilan_action_mission", lambda m, acts: {
        "source_kind": "mission_action", "source_id": m["mission_id"], "evaluable": m["mission_id"] == "M1",
        "constats": ["2 sur 3"], "prevu": 3, "realise": 2})
    b = c.get("/api/learning-bilans").json()                                                # F60
    assert [x["source_id"] for x in b["bilans"]] == ["M1", "M2"] and b["portees"] == list(LN.SCOPES)
    body = {"source": "action", "mission_id": "M1", "titre": "T", "enseignement": "E", "type": "pattern", "portee": "projet"}
    assert c.post("/api/learning-propose", json=body).status_code == 200                    # F61
    kw = lessons.calls[-1]
    assert kw["bilan"]["source_id"] == "M1" and kw["constat"] == "2 sur 3" and kw["workspace_key"] == "WK1"
    c.post("/api/learning-propose", json={**body, "portee": "entreprise"})
    assert lessons.calls[-1]["workspace_key"] == ""
    assert c.post("/api/learning-propose", json={**body, "mission_id": "M2"}).status_code == 400   # non evaluable
    assert c.post("/api/learning-propose", json={**body, "mission_id": "M7"}).status_code == 404
    eia = {**body, "source": "eia", "mission_id": "E1"}
    assert c.post("/api/learning-propose", json=eia).status_code == 400                     # bilan non calcule
    from backend.eia import engine
    monkeypatch.setattr(MR, "_team", lambda s, t: ("cfg", "repo", ["T1"]))
    monkeypatch.setattr(engine, "learn_mission", lambda cfg, repo, src, mid: {"mission_id": mid})
    monkeypatch.setattr(LN, "bilan_eia_mission", lambda learn: {"source_kind": "mission_eia", "source_id": learn["mission_id"],
                                                                "constats": ["c"], "evaluable": True})
    sess.sql = object()
    assert c.post("/api/eia/missions/E1/bilan").json()["source_id"] == "E1"                 # F60 EIA
    assert c.post("/api/learning-propose", json=eia).status_code == 200
    assert lessons.calls[-1]["source_kind"] == "mission_eia"
