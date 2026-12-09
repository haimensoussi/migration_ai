"""Lot 3 : Transformation Center. Service de plans et memoire EIA simules ; fonctions pures du Core reelles
(etapes, portes, opportunites, organigramme, ecarts)."""
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend import transformation as T  # noqa: E402
from backend.eia import mesh_architect as ma  # noqa: E402
from backend.eia import org_designer as od  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import transformation_routes as TR  # noqa: E402

USER = "dev@test.local"


class Svc:
    progress, tracking = T.TransformationService.progress, T.TransformationService.tracking      # classmethods
    gaps, coherence = staticmethod(T.TransformationService.gaps), staticmethod(T.TransformationService.coherence)

    def __init__(self):
        self.calls, self.plan = [], {"plan_id": "P1", "name": "Plan A", "owner": USER, "context": {}, "discovery": None,
                                     "status": "brouillon"}

    def get(self, pid, user, admin):
        if pid != "P1":
            raise T.TransformationError("Plan introuvable.")
        return dict(self.plan)

    def items(self, pid, user, admin):
        return []

    def __getattr__(self, name):          # set_context, decide, decide_many, propose, set_perimeter ... : enregistres
        def f(*a, **kw):
            self.calls.append((name, a, kw))
            return 3 if name == "decide_many" else {"ok": name}
        return f


class Repo:
    def __init__(self):
        self.arch, self.calls = None, []

    def current_architecture(self, pid):
        return self.arch

    def save_architecture(self, pid, name, mesh, user):
        self.arch = {"arch_id": "A1", "status": "brouillon", "mesh": mesh, "eia": {}, "deployment": {}, "name": name}
        return "A1"

    def update_architecture(self, aid, part, value, user):
        self.calls.append(("update", part))
        self.arch[part] = value

    def set_architecture_status(self, aid, status, user):
        self.calls.append(("status", status))
        self.arch["status"] = status


@pytest.fixture
def world(monkeypatch):
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    svc, repo = Svc(), Repo()
    sess.is_admin = lambda: False
    sess.agents = lambda force=False: []
    sess.teams = lambda force=False: []
    sess.active_workspace = lambda: NS(workspace=NS(key="WK1"))
    sess.decision_center = lambda: (_ for _ in ()).throw(RuntimeError("indisponible"))
    sess.providers = lambda: NS(data="dp")
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "transformation_service", lambda: svc)
    monkeypatch.setattr(H, "cached_tools", lambda: [])
    monkeypatch.setattr(TR, "_eia_repo", lambda s: repo)
    return TestClient(M.app), sess, svc, repo


def test_plan_view_and_owner_rules(world):
    c, sess, svc, _ = world
    v = c.get("/api/tc/plans/P1").json()
    assert v["proprietaire"] is True and len(v["onglets"]) == 4 and v["cible"] is None and v["architecture"] is None
    assert v["ref"]["max_tables"] == T.MAX_TABLES and v["prochaine_action"]
    assert c.get("/api/tc/plans/P9").status_code == 400
    assert c.put("/api/tc/plans/P1/context", json={"fields": {"objectif": "x"}}).status_code == 200      # F64
    assert svc.calls[-1][0] == "set_context" and svc.calls[-1][1] == ("P1", USER, {"objectif": "x"})
    svc.plan["owner"] = "autre@sncf.fr"
    assert c.put("/api/tc/plans/P1/context", json={"fields": {}}).status_code == 403
    assert c.post("/api/tc/plans/P1/items/I1/decide", json={"status": "valide"}).status_code == 403


def test_decisions_and_opportunities(world):
    c, _, svc, _ = world
    assert c.post("/api/tc/plans/P1/items/I1/decide", json={"status": "oui"}).status_code == 400
    assert c.post("/api/tc/plans/P1/items/I1/decide", json={"status": "rejete", "note": "n"}).status_code == 200  # F72
    assert svc.calls[-1][1] == ("P1", "I1", USER, "rejete", "n")
    assert c.post("/api/tc/plans/P1/items/decide-many", json={"ids": ["a", "b"], "status": "valide"}).json() == {"n": 3}
    assert c.post("/api/tc/plans/P1/items/decide-many", json={"ids": [], "status": "valide"}).status_code == 400
    c.put("/api/tc/plans/P1/opportunities/I2", json={"fields": {"valeur": "fort"}})                           # F69
    assert svc.calls[-1][1] == ("P1", USER, "I2", {"valeur": "fort"})
    c.post("/api/tc/plans/P1/opportunities", json={"fields": {"nom": "N", "type": "agent"}})
    assert svc.calls[-1][1][2] == [{"nom": "N", "type": "cas_usage"}] and svc.calls[-1][2] == {"origin": "utilisateur"}


def test_discovery(world, monkeypatch):
    c, _, svc, _ = world
    too_many = [f"t{i}" for i in range(T.MAX_TABLES + 1)]
    assert c.post("/api/tc/plans/P1/discover", json={"catalog": "c", "schema": "s", "tables": too_many}).status_code == 400
    seen = {}
    monkeypatch.setattr(T, "provider_lister", lambda dp: "lister")
    monkeypatch.setattr(T, "provider_tags", lambda dp: "tags")
    monkeypatch.setattr(T, "discover", lambda *a, **kw: seen.update(a=a, kw=kw) or {"tables": []})
    assert c.post("/api/tc/plans/P1/discover", json={"catalog": "c", "schema": "s", "tables": ["t1"]}).status_code == 200
    assert seen["a"] == ("lister", "dp", "c", "s") and seen["kw"] == {"prefix": None, "tables": ["t1"], "tags": "tags"}
    assert [x[0] for x in svc.calls[-2:]] == ["set_perimeter", "set_discovery"]                                # F66


def test_mesh_eia_and_deployment(world, monkeypatch):
    c, _, svc, repo = world
    assert c.post("/api/tc/plans/P1/mesh", json={}).status_code == 400                    # pas de decouverte
    svc.plan["discovery"] = {"tables": []}
    monkeypatch.setattr(TR, "_cands", lambda plan: [])
    monkeypatch.setattr(ma, "propose_mesh", lambda d, cands, ent: {"entreprise": ent, "domaines": [], "dependances": []})
    assert c.post("/api/tc/plans/P1/mesh", json={"entreprise": "SNCF"}).json() == {"arch_id": "A1"}           # F127
    monkeypatch.setattr(ma, "rename_domain", lambda m, d, cands, k, n: {**m, "renomme": (k, n)})
    assert c.post("/api/tc/plans/P1/mesh/edit", json={"op": "rename", "domaine": "d1", "nom": "Gares"}).status_code == 200  # F128
    assert repo.arch["mesh"]["renomme"] == ("d1", "Gares")
    assert c.post("/api/tc/plans/P1/mesh/edit", json={"op": "merge", "domaine": "a", "absorber": "a"}).status_code == 400
    assert c.post("/api/tc/plans/P1/arch/status", json={"status": "eia_valide"}).status_code == 400            # transition
    assert c.post("/api/tc/plans/P1/arch/status", json={"status": "mesh_valide"}).status_code == 200           # F129
    assert c.post("/api/tc/plans/P1/mesh/edit", json={"op": "rename", "domaine": "d1", "nom": "X"}).status_code == 400
    eia = {"agents": {"a1": {"nom": "Agent 1", "categorie": "C1", "deployable": True}, "a2": {"nom": "A2", "deployable": False}},
           "equipes": [{"nom": "Equipe", "chef_handle": "chef", "membres": ["a1", "a2"]}]}
    monkeypatch.setattr(ma, "design_eia", lambda mesh, **kw: eia)
    assert c.post("/api/tc/plans/P1/eia/design", json={"filiere": "Transverse"}).status_code == 200            # F130
    monkeypatch.setattr(od, "instructions", lambda a, org: f"Tu es {a['nom']}")
    assert c.get("/api/tc/plans/P1/eia/agents/a1").json()["instructions"] == "Tu es Agent 1"
    assert c.post("/api/tc/plans/P1/deploy", json={"selection": ["a1"]}).status_code == 400                   # pas validee
    assert c.post("/api/tc/plans/P1/arch/status", json={"status": "eia_valide"}).status_code == 200
    got = {}
    monkeypatch.setattr(od, "deploy", lambda org, sel, ar, tr, user: got.update(sel=sel) or {"statut": "brouillon", "agents": []})
    monkeypatch.setattr(ma, "verify", lambda org, res, a, t: [{"controle": "x", "ok": True}])
    monkeypatch.setattr(H, "repository", lambda: None)
    monkeypatch.setattr(H, "team_repository", lambda: None)
    assert c.post("/api/tc/plans/P1/deploy", json={"selection": ["a2"]}).status_code == 400                   # non deployable
    r = c.post("/api/tc/plans/P1/deploy", json={"selection": ["a1", "a2"]})                                  # F131
    assert r.status_code == 200 and got["sel"] == ["a1"] and repo.arch["status"] == "deployee"
    assert repo.arch["deployment"]["controles"] == [{"controle": "x", "ok": True}]
    assert c.post("/api/tc/plans/P1/arch/status", json={"status": "retiree"}).status_code == 200              # retrait
    v = c.get("/api/tc/plans/P1").json()
    assert v["eia_graphe"]["elements"][0]["texte"] == "HAKIM"


def test_graph_conversions():
    d = {"tables": [{"table": "c.s.gares", "lignes": 3}, {"table": "c.s.trains", "lignes": 5}, {"table": "c.s.x", "erreur": "e"}],
         "liens_probables": [{"de": "c.s.trains.gare_id", "vers": "c.s.gares.id"}]}
    h = TR.heritage_art(d)
    assert [e["texte"] for e in h["elements"]] == ["gares", "trains"] and h["liens"] == [{"de": "trains", "vers": "gares", "libelle": "gare_id"}]
    o = TR.org_art({"nodes": {"root": {"nom": "Plan", "type": "plan"}, "agent:A": {"nom": "A", "type": "agent", "statut": "propose"}},
                    "edges": [("root", "agent:A")]})
    assert o["elements"][1] == {"texte": "A (agent)", "detail": "Propos\u00e9", "parent": "Plan"}
    m = TR.mesh_art({"entreprise": "E", "domaines": [{"nom": "Gares", "tables": [1], "data_products": [{"nom": "DP", "type": "source"}]}]})
    assert [e.get("parent") for e in m["elements"]] == [None, "E", "Domaine Gares"]
