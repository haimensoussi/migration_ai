"""DISCOVERY React : routes des pages Streamlit migrees (react_poc/api/migration_routes.py).

Doubles aux signatures des services du Core (depot d'agents, publication, runtime, console EIA, connexions) ;
navigation, team_design et write_classes reels. Verifie les garde-fous : brouillon seulement, proprietaire,
confirmation des outils d'ecriture, test avant enregistrement, decisions humaines, administrateurs.
"""
from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

fastapi = pytest.importorskip("fastapi")
from fastapi.testclient import TestClient  # noqa: E402

from backend.security import UserIdentity  # noqa: E402
from react_poc.api import host as H  # noqa: E402
from react_poc.api import main as M  # noqa: E402
from react_poc.api import migration_routes as MR  # noqa: E402
from react_poc.api import navigation as NAV  # noqa: E402

USER = "dev@test.local"
INSTR = "Tu es un analyste des ventes rigoureux et factuel."


@dataclass
class _Cfg:                       # meme forme que AgentConfig (dataclass : dataclasses.replace dans le chat)
    agent_id: str
    name: str = "A"
    instructions: str = INSTR
    model_endpoint: str = "m"
    tool_ids: list = field(default_factory=list)
    knowledge_tables: list = field(default_factory=list)
    temperature: float = 0.1
    max_iterations: int = 8


class _Repo:
    def __init__(self):
        self.agents = {"mine": {"agent_id": "mine", "name": "A", "owner": USER, "status": "brouillon"},
                       "other": {"agent_id": "other", "name": "B", "owner": "x@y", "status": "brouillon"}}
        self.calls = []

    def get_agent(self, aid):
        return self.agents.get(aid)

    def get_config(self, aid, version=None):
        return _Cfg(aid)

    def create_agent(self, meta, cfg, user, status="brouillon"):
        self.calls.append(("create", status, user))
        return "new1"

    def save_version(self, aid, meta, cfg, user, status=None):
        self.calls.append(("version", aid, status))
        return 2

    def set_status(self, aid, status):
        self.calls.append(("status", aid, status))

    def log_tool_call(self, *a, **k):
        pass

    def log_messages(self, conv, cfg, user, msgs, start, latency, usage=None):
        return start + len(msgs)

    def save_custom_tool(self, spec, user, result, note=""):
        self.calls.append(("save_tool",))
        return 1


class _Pub:
    def __init__(self):
        self.calls = []

    def submit(self, aid, user):
        self.calls.append(("submit", aid))
        return "r1", []

    def decide(self, rid, user, approve, note=""):
        self.calls.append(("decide", rid, user, approve))
        return "publie" if approve else "refuse"


class _Res:
    def __init__(self, pending=None, text=""):
        self.pending = pending
        self.messages = [{"role": "user", "content": "q"}]
        self.new_messages = [] if pending else [{"role": "assistant", "content": text}]
        self.events, self.latency_ms, self.usage, self.final_text = [], 1, None, text


class _Runtime:
    def __init__(self):
        self.resumed = []

    def run(self, cfg, msgs):
        return _Res(pending={"tool": "write_x", "arguments": {"a": 1}, "call": {"id": "c1"}})

    def resume(self, cfg, msgs, decisions):
        self.resumed.append(decisions)
        return _Res(text="Fait.")


@pytest.fixture
def env(monkeypatch):
    repo, pub, rt = _Repo(), _Pub(), _Runtime()
    sess = H.UserSession("k", None, None, UserIdentity(email=USER, mode="developpement"))
    sess.agents = lambda force=False: [
        {"agent_id": "lead", "name": "Chef", "status": "publie", "owner": USER, "tool_ids": ["agent:m1"],
         "category": "Coordination"},
        {"agent_id": "m1", "name": "Membre 1", "status": "publie", "owner": USER},
        {"agent_id": "m2", "name": "Membre 2", "status": "publie", "owner": USER}]
    sess.teams = lambda force=False: []
    sess.is_admin = lambda: False
    sess.may_validate = lambda: False
    sess.refresh_data = lambda: None
    sess.build_runtime_for = lambda cfg, **k: (rt, cfg, [])
    monkeypatch.setattr(H, "session_for", lambda headers: sess)
    monkeypatch.setattr(H, "repository", lambda: repo)
    monkeypatch.setattr(H, "publication_service", lambda: pub)
    monkeypatch.setattr(H, "cached_tools", lambda: [])
    monkeypatch.setattr(H, "settings", lambda: SimpleNamespace(default_model="m", tool_admins=["admin@x"],
                                                              full_name=lambda n: n, table=lambda n: n))
    return TestClient(M.app), repo, pub, rt, sess


def test_navigation_has_no_streamlit_entry_left():
    states = {e.id: NAV.entry_state(e, NAV.reserved_capabilities())["etat"] for g in NAV.MENU for e in g.entries}
    assert set(states.values()) <= {NAV.OPERATIONNEL, NAV.A_VENIR}   # plus aucun etat ni lien Streamlit
    assert not hasattr(NAV, "STREAMLIT") and not hasattr(NAV, "streamlit_url")
    assert states["assessment"] == NAV.A_VENIR          # page Streamlit sans fonction : pas presentee comme migree
    for k in ("missions", "alertes", "eia_factory", "policies", "providers", "agent_builder", "validation"):
        assert states[k] == NAV.OPERATIONNEL


def test_agent_created_as_draft_only(env):
    c, repo, *_ = env
    r = c.post("/api/maker/agents", json={"name": "Nouvel", "instructions": INSTR})
    assert r.status_code == 200 and r.json()["agent_id"] == "new1"
    assert repo.calls[-1] == ("create", "brouillon", USER)


def test_only_owner_can_version_or_submit(env):
    c, repo, pub, *_ = env
    assert c.post("/api/maker/agents?agent_id=other", json={"name": "B", "instructions": INSTR}).status_code == 403
    assert c.post("/api/maker/agents/other/actions/submit").status_code == 403
    assert c.post("/api/maker/agents/mine/actions/submit").json()["demande"] == "r1"
    assert pub.calls == [("submit", "mine")]


def test_publication_decision_goes_through_service(env):
    c, _, pub, *_ = env
    r = c.post("/api/maker/validation/r9", json={"approuver": False, "note": "incomplet"})
    assert r.json()["statut"] == "refuse" and pub.calls[-1] == ("decide", "r9", USER, False)


def test_chat_write_tool_requires_explicit_decision(env):
    c, _, _, rt, _ = env
    r = c.post("/api/maker/agents/mine/chat", json={"message": "Fais-le", "nouvelle": True}).json()
    assert r["en_attente"] == {"outil": "write_x", "arguments": {"a": 1}}
    assert c.post("/api/maker/agents/mine/chat", json={"message": "encore"}).status_code == 400
    r = c.post("/api/maker/agents/mine/chat/decision", json={"approuver": False}).json()
    assert rt.resumed == [{"c1": False}] and r["en_attente"] is None and r["reponse"] == "Fait."


def test_tool_not_saved_when_test_fails(env, monkeypatch):
    from backend import tool_builder as tb
    c, repo, *_ = env
    monkeypatch.setattr(tb, "normalize", lambda d: d)
    monkeypatch.setattr(tb, "check", lambda *a: tb.Check(errors=["Requ\u00eate invalide"]))
    r = c.post("/api/maker/tools", json={"brouillon": {"name": "t"}})
    assert r.status_code == 400 and ("save_tool",) not in repo.calls


def test_eia_alert_decision_is_human_and_scoped_to_team(env, monkeypatch):
    from backend.eia import console as cs
    c, *_ = env
    seen = []
    monkeypatch.setattr(MR, "_team", lambda sess, team: (SimpleNamespace(team_id="t1"), object(), ["t1"]))
    monkeypatch.setattr(cs, "decide_alert", lambda repo, tid, user, aid, st: seen.append((tid, user, aid, st)))
    assert c.post("/api/eia/alerts/al1", json={"statut": "acquittee"}).status_code == 200
    assert seen == [("t1", USER, "al1", "acquittee")]


def test_providers_reserved_to_tool_admins(env):
    c, *_ = env
    assert c.post("/api/governance/providers/cx1/activate").status_code == 403
    assert c.post("/api/governance/providers", json={"technologie": "openai"}).status_code == 403


def test_policy_journal_hidden_from_non_validators(env):
    c, *_ = env
    r = c.get("/api/governance/policies").json()
    assert r["journal"] == [] and "r\u00e9serv\u00e9" in r["erreur"] and r["classes"]


def test_team_designer_manual_draft_and_edit(env):
    c, *_ = env
    v = c.post("/api/maker/teams/design/propose", json={"mode": "manuel", "nom": "Ventes", "mission": "Analyser",
                                                         "chef": None, "membres": ["m1", "m2"]}).json()
    assert v["brouillon"]["equipe"]["members"] == ["m1", "m2"]
    v = c.post("/api/maker/teams/design/edit", json={"brouillon": v["brouillon"], "operation": "descendre",
                                                      "agent_id": "m1"}).json()
    assert v["brouillon"]["equipe"]["members"] == ["m2", "m1"]
    assert c.post("/api/maker/teams/design/edit", json={"brouillon": v["brouillon"], "operation": "x"}).status_code == 400
