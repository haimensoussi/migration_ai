"""V1 L4 : classes d'écriture T/M1/M2/M3, politique branchée, Centre de décisions, second regard, traçabilité."""
import datetime as dt
import json
from pathlib import Path

import pytest

from backend import decisions as DC
from backend import hakim
from backend import write_classes as WC
from backend.agent_runtime import AgentConfig, AgentRuntime
from backend.governance import Governance
from backend.policy_engine import Assignment, MemoryPolicyStore, Policy, PolicyGate
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.tool_registry import ToolContext, ToolRegistry, ToolSpec
from tools.catalog import BUILTIN_TOOLS

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
_O = {"type": "object", "properties": {}}
READ = ToolSpec("lire", "Lire", "Test", "lecture", _O, _O, "tools.testing:echo_empty")
_TXT = {"type": "object", "properties": {"text": {"type": "string"}}}
SENS = ToolSpec("envoyer", "Envoyer", "Test", "envoi externe", _TXT, _O, "tools.testing:echo",
                requires_confirmation=True, read_only=False)                 # non déclaré -> M3 (WC1)
LOW = ToolSpec("noter", "Noter", "Test", "note interne", _O, _O, "tools.testing:echo_empty",
               requires_confirmation=False, read_only=False, config={"write_class": "M1"})


@pytest.fixture
def center():
    db = MemoryDatabase()
    db.load_script((ROOT / "database/decision_schema.sql").read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    return DC.DecisionCenter(InMemoryDataProvider(db, "app"), T)


def test_every_tool_declares_its_class():
    tools = {t.tool_id: t for t in list(BUILTIN_TOOLS) + list(hakim.TOOLS)}
    undeclared = [i for i, t in tools.items() if not WC.classify(t)[1]]
    assert undeclared == []                                               # 100 % des outils classés
    writes = {i for i, t in tools.items() if WC.is_write(t)}
    assert writes <= set(WC.EXPLICIT) and not (set(WC.EXPLICIT) - set(tools))
    for i in ("office_send", "http_call", "run_job", "tester_appel_http", "eia_preparer_mission"):
        assert WC.EXPLICIT[i] == "M3"
    assert WC.classify(SENS) == ("M3", False) and WC.classify(LOW) == ("M1", True) and WC.classify(READ)[0] == "L"
    assert WC.RULES["M3"]["second_regard"] and not WC.RULES["T"]["centre"]


def test_center_rules_rv3_rv4_rv5_rv7(center):
    with pytest.raises(ProviderConfigError):
        center.propose(title="x", write_class="T", requested_by="a@sncf.fr")              # WC2
    d = center.propose(title="Envoi", write_class="M3", requested_by="a@sncf.fr", tool_id="envoyer", args={"x": 1})
    assert d["status"] == "en_attente" and d["second_regard"]
    assert center.propose(title="Envoi", write_class="M3", requested_by="a@sncf.fr", tool_id="envoyer",
                          args={"x": 1})["decision_id"] == d["decision_id"]                    # pas de doublon
    with pytest.raises(DataPermissionError, match="RV3"):
        center.decide(d["decision_id"], "a@sncf.fr", "validee", may_validate=True)
    with pytest.raises(DataPermissionError):
        center.decide(d["decision_id"], "b@sncf.fr", "validee", may_validate=False)
    with pytest.raises(ProviderConfigError, match="motif"):
        center.decide(d["decision_id"], "b@sncf.fr", "refusee", may_validate=True)
    v = center.decide(d["decision_id"], "b@sncf.fr", "validee", "ok", may_validate=True)
    assert v["decided_by"] == "b@sncf.fr" and v["decided_at"]                                 # RV5
    assert center.validated_for("a@sncf.fr", "envoyer", {"x": 1})["decision_id"] == d["decision_id"]
    assert center.validated_for("a@sncf.fr", "envoyer", {"x": 2}) is None
    with pytest.raises(DataPermissionError):
        center.mark_executed(d["decision_id"], "b@sncf.fr")
    assert center.mark_executed(d["decision_id"], "a@sncf.fr", {"ok": True})["status"] == "executee"
    m1 = [center.propose(title=f"n{i}", write_class="M1", requested_by="a@sncf.fr", kind="VR09") for i in range(2)]
    m2 = center.propose(title="cfg", write_class="M2", requested_by="a@sncf.fr", kind="VR09")
    with pytest.raises(ProviderConfigError, match="RV7"):
        center.decide_batch([m1[0]["decision_id"], m2["decision_id"]], "b@sncf.fr", "validee", may_validate=True)
    assert {r["status"] for r in center.decide_batch([m["decision_id"] for m in m1], "b@sncf.fr", "validee",
                                                      may_validate=True)} == {"validee"}
    now = dt.datetime(2026, 12, 10)
    assert DC.escalation({"status": "en_attente", "due_at": dt.datetime(2026, 12, 11)}, now)["niveau"] == 0
    assert DC.escalation({"status": "en_attente", "due_at": dt.datetime(2026, 12, 9)}, now)["libelle"] == "relance"
    assert DC.escalation({"status": "en_attente", "due_at": dt.datetime(2026, 12, 1)}, now)["niveau"] == 3
    assert DC.escalation({"status": "validee", "due_at": dt.datetime(2026, 12, 1)}, now)["niveau"] == 0  # pas tacite


def test_inbox_priority_and_visibility(center):
    center.propose(title="m1", write_class="M1", requested_by="a@sncf.fr")
    center.propose(title="m3", write_class="M3", requested_by="a@sncf.fr", tool_id="t", args={})
    center.propose(title="autre", write_class="M2", requested_by="c@sncf.fr")
    box = center.inbox("b@sncf.fr", may_validate=True)
    assert [r["title"] for r in box] == ["m3", "autre", "m1"]
    mine = center.inbox("a@sncf.fr")
    assert {r["title"] for r in mine} == {"m1", "m3"}
    assert next(r for r in mine if r["title"] == "m3")["je_peux_valider"] is False           # RV3


class Model:
    def __init__(self, replies):
        self.replies = list(replies)

    def chat(self, endpoint, messages, tools=None, temperature=None, max_tokens=2048):
        return {"message": self.replies.pop(0), "usage": {}}


def _call(i, name, args=None):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": i, "type": "function", "function": {"name": name, "arguments": json.dumps(args or {})}}]}


def _rt(replies, gov):
    cfg = AgentConfig(agent_id="a", version=1, name="t", model_endpoint="m", instructions="x",
                      tool_ids=["lire", "envoyer", "noter"], max_iterations=4)
    rt = AgentRuntime(Model(replies), ToolRegistry([READ, SENS, LOW]),
                      ToolContext(user_email=gov.principal, governance=gov, conversation_id="c1"))
    return rt, cfg


def test_runtime_m3_needs_second_regard_then_runs_once(center):
    gov = Governance("a@sncf.fr", center=center, origin="HakimAI")
    rt, cfg = _rt([_call("c1", "envoyer", {"text": "x"}), {"role": "assistant", "content": "soumis"}], gov)
    res = rt.run(cfg, [{"role": "user", "content": "envoie"}])
    assert res.pending is None and res.events[0].status == "soumis" and "second regard" in res.events[0].error
    d = center.inbox("a@sncf.fr")[0]
    assert d["tool_id"] == "envoyer" and d["origin"] == "HakimAI" and d["status"] == "en_attente"
    center.decide(d["decision_id"], "b@sncf.fr", "validee", "ok", may_validate=True)
    rt, cfg = _rt([_call("c2", "envoyer", {"text": "x"}), {"role": "assistant", "content": "fait"}], gov)
    res = rt.run(cfg, [{"role": "user", "content": "envoie"}])
    assert res.pending and res.pending["tool"] == "envoyer"                  # confirmation du demandeur
    done = rt.resume(cfg, res.messages, {"c2": True})
    assert done.final_text == "fait" and done.events[-1].status == "succes"
    assert center.get(d["decision_id"])["status"] == "executee"
    assert center.validated_for("a@sncf.fr", "envoyer", {"text": "x"}) is None   # une seule exécution


def test_runtime_m1_confirmed_and_refused_are_traced(center):
    gov = Governance("a@sncf.fr", center=center)
    rt, cfg = _rt([_call("c1", "noter"), {"role": "assistant", "content": "ok"}], gov)
    res = rt.run(cfg, [{"role": "user", "content": "note"}])
    assert res.pending and res.pending["tool"] == "noter"                    # M1 non marqué : validation imposée
    rt.resume(cfg, res.messages, {"c1": True})
    rt2, _ = _rt([_call("c3", "noter", {"n": 2}), {"role": "assistant", "content": "non"}], gov)
    res2 = rt2.run(cfg, [{"role": "user", "content": "note"}])
    rt2.resume(cfg, res2.messages, {"c3": False})
    rt3, _ = _rt([_call("c4", "lire"), {"role": "assistant", "content": "lu"}], gov)
    assert rt3.run(cfg, [{"role": "user", "content": "lis"}]).pending is None
    hist = center.history()
    assert sorted(h["status"] for h in hist) == ["executee", "refusee"]       # WC3 ; lecture non tracée
    assert all(h["decided_by"] == "a@sncf.fr" and h["write_class"] == "M1" for h in hist)


def test_runtime_m3_blocked_without_center():
    gov = Governance("a@sncf.fr", center=None)
    rt, cfg = _rt([_call("c1", "envoyer"), {"role": "assistant", "content": "bloqué"}], gov)
    res = rt.run(cfg, [{"role": "user", "content": "envoie"}])
    assert res.pending is None and "indisponible" in res.events[0].error


def test_policy_engine_wired_enforce_and_journal():
    deny = Policy("P-D", "deny", ["tool.invoke"], [], ["tool:noter"], {}, 1, name="interdit")
    allow = Policy("P-A", "allow", ["*"], [], ["tool:*"], {}, 100)
    store = MemoryPolicyStore([deny, allow], [Assignment("all", "*", "agent_user", "platform")])
    gov = Governance("a@sncf.fr", gate=PolicyGate(store, mode="enforce"), center=None)
    rt, cfg = _rt([_call("c1", "noter"), {"role": "assistant", "content": "x"}], gov)
    res = rt.run(cfg, [{"role": "user", "content": "note"}])
    done = rt.resume(cfg, res.messages, {"c1": True})
    assert done.events[-1].status == "erreur" and "politique" in done.events[-1].error
    assert store.decisions and store.decisions[-1][1].policy_id == "P-D"
    audit = MemoryPolicyStore([allow], [])
    g2 = Governance("a@sncf.fr", gate=PolicyGate(audit, mode="audit"))
    g2.check(READ)
    assert audit.decisions == []                                         # lecture en audit : pas de bruit
    g2.check(LOW)
    assert len(audit.decisions) == 1 and audit.decisions[0][1].allowed  # action M journalisée


def test_ui_wiring():
    nav = (ROOT / "ui/navigation.py").read_text(encoding="utf-8")
    assert '"views/decisions.py", "Centre de décisions"' in nav
    st_src = (ROOT / "ui/state.py").read_text(encoding="utf-8")
    assert 'kw["governance"] = governance(ident.email)' in st_src and "AI_STUDIO_POLICY_MODE" in st_src
    v = (ROOT / "views/decisions.py").read_text(encoding="utf-8")
    assert "decide_batch" in v and "Relancer dans HakimAI" in v and "icon=" not in v


def test_rows_read_back_as_strings_are_normalized():
    r = DC._norm({"second_regard": "false", "created_at": "2026-11-30T10:18:30.000Z", "due_at": None})
    assert r["second_regard"] is False and r["created_at"] == dt.datetime(2026, 11, 30, 10, 18, 30)
    assert DC._norm({"second_regard": "true"})["second_regard"] is True
