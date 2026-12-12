"""DISCOVERY React + FastAPI : routes RUN / TRANSFORM / GROW / Gouvernance (platform_routes) et navigation dynamique.

Aucun acces Databricks : Workspace Factory en memoire, centres (decisions, actions, apprentissage) remplaces par des
doubles qui ont les memes signatures que les services du Core. Le registre de capacites et la navigation sont reels.
"""
import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.factory.org_store import OrgRegistry  # noqa: E402
from backend.factory.service import build_service  # noqa: E402
from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import navigation as NAV  # noqa: E402

USER = "dev@test.local"


class _Decisions:
    def __init__(self):
        self.rows = [{"decision_id": "d1", "title": "Publier agent", "write_class": "M3", "status": "en_attente",
                      "escalade": {"niveau": 1}, "requested_by": "autre@x"}]
        self.calls = []

    def inbox(self, user, may_validate=False, workspace_keys=None):
        return self.rows if may_validate else []

    def history(self, limit=200):
        return []

    def decide(self, decision_id, user, verdict, comment="", may_validate=False):
        if verdict == "refusee" and not comment:
            raise ValueError("Un motif est obligatoire pour refuser ou demander une variante.")
        self.calls.append((decision_id, user, verdict, may_validate))
        return {"decision_id": decision_id, "status": verdict}


class _Actions:
    def list(self, user, workspace_keys=None, may_validate=False, mission_id=""):
        return [{"action_id": "a1", "title": "Relancer", "level": "N3", "status": "en_attente_validation"},
                {"action_id": "a2", "title": "Ancienne", "level": "N0", "status": "executee"}]

    def missions(self, user, workspace_keys=None, may_validate=False):
        return []

    def execute(self, action_id, user):
        raise PermissionError("Validation requise avant ex\u00e9cution (N3).")


class _Learning:
    def inbox(self, user, workspace_keys=(), may_validate=False):
        return [{"lesson_id": "l1"}]

    def memory(self, workspace_keys, query="", k=10):
        return []


@pytest.fixture
def client(monkeypatch):
    svc, reg = build_service(None), OrgRegistry()
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    dc = _Decisions()
    sess.agents = lambda force=False: [{"agent_id": "a1", "name": "Analyste", "status": "publie", "owner": "x"}]
    sess.teams = lambda force=False: []
    sess.is_admin = lambda: False
    sess.may_validate = lambda: True
    sess.workspace_keys = lambda: []
    sess.workspace_context = lambda: {}
    sess.decision_center = lambda: dc
    sess.action_center = lambda: _Actions()
    sess.learning_center = lambda: _Learning()
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "factory_service", lambda: svc)
    monkeypatch.setattr(H, "org_registry", lambda: reg)
    monkeypatch.setattr(H, "cached_tools", lambda: [])
    return TestClient(M.app), dc


def test_navigation_declares_pillars_and_never_claims_reserved_capabilities(client):
    c, _ = client
    nav = c.get("/api/navigation").json()
    ids = [g["id"] for g in nav["groupes"]]
    # C01 : menu principal simplifie ; MENU complet conserve (routes actives, entrees masquees, rien supprime).
    assert ids == ["home", "hakim", "chat", "new_workspace", "ai_factory", "workspaces", "enterprise_cockpit",
                   "administration"]
    entries = {e["id"]: e for g in nav["groupes"] for e in g["entries"]}
    assert entries["chat"]["route"] == NAV.CHAT_ROUTE == NAV.page_target("views/chat.py")["route"]
    assert entries["new_workspace"]["route"] == NAV.NEW_WORKSPACE_ROUTE
    assert entries["ai_factory"]["route"] == NAV.AI_FACTORY_ROUTE == "/ai-factory"
    assert entries["enterprise_cockpit"]["route"] == "/run/cockpit"
    assert entries["providers"]["etat"] == NAV.OPERATIONNEL                  # migre en React (migration_routes)
    for eid in ("strategy_growth", "enterprise_twin", "physical_twin", "physical_twin_factory", "factory_portal",
                "business_portal", "transformation_center", "assessment"):
        assert eid not in entries and eid in NAV.hidden_entries(), eid           # masquees, toujours declarees
    reserved = NAV.reserved_capabilities()
    states = {e.id: NAV.entry_state(e, reserved)["etat"] for g in NAV.MENU for e in g.entries}
    for eid in ("strategy_growth", "enterprise_twin", "physical_twin", "physical_twin_factory", "assessment"):
        assert states[eid] == NAV.A_VENIR, eid                                 # jamais presentees comme operationnelles
    assert states["decision_center"] == NAV.OPERATIONNEL
    assert sum(nav["couverture"].values()) == sum(len(g.entries) for g in NAV.MENU)
    assert nav["groupes"][ids.index("workspaces")]["entries"] == []                                 # aucun Workspace invente


def test_reserved_state_follows_the_core_registry(monkeypatch):
    monkeypatch.setattr(NAV, "reserved_capabilities", lambda: {})
    e = next(e for g in NAV.MENU for e in g.entries if e.id == "strategy_growth")
    assert NAV.entry_state(e, {})["etat"] == NAV.OPERATIONNEL                 # publiee -> operationnelle, sans code front


def test_home_aggregates_real_services_only(client):
    c, _ = client
    h = c.get("/api/home").json()
    assert h["decisions"]["valeur"]["ouvertes"] == 1 and h["decisions"]["valeur"]["m3"] == 1
    assert h["decisions"]["valeur"]["en_retard"] == 1
    assert h["actions"]["valeur"]["en_cours"] == 1                            # l'action executee n'est pas comptee
    assert h["apprentissage"]["valeur"] == 1
    assert h["grow"]["etat"] == NAV.A_VENIR
    assert h["enterprise"]["erreur"] == ""


def test_home_block_error_does_not_break_page(client, monkeypatch):
    c, _ = client
    sess = H.session_for({})
    sess.action_center = lambda: (_ for _ in ()).throw(RuntimeError("table absente"))
    h = c.get("/api/home").json()
    assert h["actions"]["valeur"] is None and "table absente" in h["actions"]["erreur"]
    assert h["decisions"]["erreur"] == ""


def test_decisions_use_the_center_rules(client):
    c, dc = client
    assert c.get("/api/decisions").json()["boite"][0]["decision_id"] == "d1"
    r = c.post("/api/decisions/d1", json={"verdict": "refusee"})
    assert r.status_code == 400 and "motif" in r.json()["detail"]
    assert c.post("/api/decisions/d1", json={"verdict": "validee"}).json()["status"] == "validee"
    assert dc.calls == [("d1", USER, "validee", True)]


def test_actions_keep_n3_validation(client):
    c, _ = client
    data = c.get("/api/actions").json()
    assert data["niveaux"]["N3"] == "Ex\u00e9cuter apr\u00e8s validation" and len(data["actions"]) == 2
    r = c.post("/api/actions/a1/execute")
    assert r.status_code == 400 and "Validation" in r.json()["detail"]
    assert c.post("/api/actions/a1/inconnue").status_code == 404


def test_grow_is_announced_as_future_with_human_validation(client):
    c, _ = client
    g = c.get("/api/grow").json()
    assert g["etat"] == NAV.A_VENIR and g["validation_humaine"] is True
    assert len(g["equipe"]) == 7 and all(a["etat"] == NAV.A_VENIR for a in g["equipe"])
    assert g["portefeuille"]["erreur"] or isinstance(g["portefeuille"]["valeur"], list)


def test_capabilities_marketplace_skills_and_packs(client):
    c, _ = client
    caps = {x["id"]: x for x in c.get("/api/capabilities").json()["capacites"]}
    assert caps["GROWTH_STRATEGY"]["reservee"] is True and caps["ENT_TWIN"]["cible"] == "V3"
    mk = c.get("/api/marketplace").json()
    assert isinstance(mk["elements"], list)
    assert isinstance(c.get("/api/skills").json()["skills"], list)
    from backend import sector_packs as SP
    before = set(SP.REGISTRY.packs)
    packs = c.get("/api/sector-packs").json()
    assert {p["id"] for p in packs["packs"]} == before and set(SP.REGISTRY.packs) == before   # rien active par l'API
    builders = c.get("/api/maker").json()["builders"]
    assert {b["nom"] for b in builders} >= {"AI Employee Builder", "AI Workforce", "Tool Builder", "Flux Builder"}


def test_business_cockpits_list_and_spa_does_not_swallow_api(client):
    c, _ = client
    assert c.get("/api/business-cockpits").json()["cockpits"] == []
    assert c.get("/api/inexistante").status_code == 404
