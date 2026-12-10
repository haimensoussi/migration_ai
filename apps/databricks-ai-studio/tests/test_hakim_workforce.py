"""EIA Factory : HAKIM exécute une demande avec l'AI Workforce d'un plan (agents déployés, runtime existant)."""
import importlib.util
import pathlib
from types import SimpleNamespace

import pytest

from backend import hakim
from backend import sector_packs as SP
from backend.eia import mesh_architect as ma
from backend.eia import workforce_spec as ws
from backend.packs.demo_vocabulary import PACK as VOCAB
from backend.tool_registry import ToolContext, ToolError
from tools import hakim_workforce_tools as HW
from tools.hakim_tools import Platform

_s = importlib.util.spec_from_file_location("t_mesh4", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_s)
_s.loader.exec_module(t_mesh)


@pytest.fixture(autouse=True)
def vocab():
    SP.register(VOCAB)
    yield
    SP.unregister(VOCAB.manifest.pack_id)


class Repo:
    drafts: set = set()

    def get_agent(self, aid):
        return {"agent_id": aid, "name": aid, "status": "brouillon" if aid in self.drafts else "publie"}

    def get_config(self, aid):
        return SimpleNamespace(agent_id=aid, name=aid)


class Runtime:
    def __init__(self, calls, pending=None):
        self.calls, self.pending = calls, pending

    def run(self, cfg, history):
        self.calls.append((cfg.agent_id, history[0]["content"]))
        return SimpleNamespace(final_text=f"Réponse de {cfg.agent_id}", pending=self.pending)


def _setup(monkeypatch, deployed=None, pending=None, runner=True):
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m)
    spec = ws.build(plan_id="tp_1", discovery=d, mesh=m, eia=a)
    keys = [e["id"] for e in spec["employes"] if e.get("role") != "manager"]
    agents = [{"cle": k, "agent_id": f"A-{k}"} for k in (keys if deployed is None else deployed)]
    arch = {"workforce": {"spec": spec, "skills": []}, "deployment": {"agents": agents}}
    seen = {"plans": []}

    class Svc:
        def get(self, pid, user, admin):
            seen["plans"].append((pid, user))
            return {"plan_id": pid, "discovery": d}
    monkeypatch.setattr(HW, "_svc", lambda p: Svc())
    monkeypatch.setattr(HW, "_arch", lambda p, pid: arch)
    calls = []
    p = Platform(repo=Repo(), teams=None, user="a@x",
                 team_runner=(lambda cfg: (Runtime(calls, pending), cfg, [])) if runner else None)
    return ToolContext(platform=p), calls, seen


def test_tools_are_registered_for_hakim():
    ids = {t.tool_id: t for t in hakim.TOOLS}
    for k in ("workforce_routage", "workforce_executer", "workforce_evaluation"):
        assert ids[k].executor == f"tools.hakim_workforce_tools:{k}" and ids[k].read_only


def test_routing_reports_deployed_employees(monkeypatch):
    ctx, _, seen = _setup(monkeypatch, deployed=["ag01-ventes"])
    r = HW.workforce_routage(ctx, "tp_1", "Prévois les ventes des six prochains mois")
    assert r["employes_deployes"] == ["ag01-ventes"] and r["employes_non_deployes"] == ["ag02-ventes"]
    assert seen["plans"] == [("tp_1", "a@x")]                       # droits vérifiés sur le plan


def test_execution_runs_deployed_agents_in_waves_and_passes_upstream(monkeypatch):
    ctx, calls, _ = _setup(monkeypatch)
    r = HW.workforce_executer(ctx, "tp_1", "Prévois les ventes des six prochains mois")
    assert [c[0] for c in calls] == ["A-ag01-ventes", "A-ag02-ventes"]   # vague 1 puis vague 2
    assert "Livrables amont" in calls[1][1] and "Réponse de A-ag01-ventes" in calls[1][1]
    assert [s["statut"] for s in r["etapes"]] == ["reponse_texte", "reponse_texte"]
    assert r["livrables"] == {} and r["compteurs"]["appels_modele"] == 2 and r["actions_reelles"] == 0


def test_undeployed_employee_is_not_executed(monkeypatch):
    ctx, calls, _ = _setup(monkeypatch, deployed=["ag01-ventes"])
    r = HW.workforce_executer(ctx, "tp_1", "Prévois les ventes des six prochains mois")
    st = {s["employe"]: s["statut"] for s in r["etapes"]}
    assert st == {"ag01-ventes": "reponse_texte", "ag02-ventes": "non_execute"} and len(calls) == 1


def test_draft_agents_are_never_executed(monkeypatch):
    ctx, calls, _ = _setup(monkeypatch)
    ctx.platform.repo.drafts = {"A-ag02-ventes"}
    r = HW.workforce_executer(ctx, "tp_1", "Prévois les ventes des six prochains mois")
    assert [c[0] for c in calls] == ["A-ag01-ventes"]
    assert r["agents_non_publies"] == [{"employe": "ag02-ventes", "agent": "A-ag02-ventes", "statut": "brouillon"}]
    rt = HW.workforce_routage(ctx, "tp_1", "Prévois les ventes des six prochains mois")
    assert rt["employes_publies"] == ["ag01-ventes"] and set(rt["employes_deployes"]) == {"ag01-ventes", "ag02-ventes"}


def test_team_manager_maps_to_the_deployed_chef():
    spec = {"equipes": [{"id": "equipe-ventes", "domaine": "ventes", "manager": "chef-equipe-ventes"}]}
    arch = {"deployment": {"agents": [{"cle": "equipe-ventes-chef", "agent_id": "C1"}]}}  # forme réelle (plan déployé)
    assert HW._deployed(arch, spec)["chef-equipe-ventes"] == "C1"


def test_pending_tool_calls_and_n3_missions_are_never_executed(monkeypatch):
    ctx, calls, _ = _setup(monkeypatch, pending={"tool_id": "office_send"})
    r = HW.workforce_executer(ctx, "tp_1", "Pourquoi les ventes baissent-elles ?")
    assert r["appels_outils_en_attente"][0]["outil"] == "office_send"
    n3 = HW.workforce_executer(ctx, "tp_1", "Prépare et automatise une campagne")
    assert [s["statut"] for s in n3["etapes"]] == ["en_attente_validation"]


def test_execution_only_on_hakim_page_and_with_a_spec(monkeypatch):
    ctx, _, _ = _setup(monkeypatch, runner=False)
    with pytest.raises(ToolError):
        HW.workforce_executer(ctx, "tp_1", "Quel est le CA ?")
    monkeypatch.setattr(HW, "_arch", lambda p, pid: {})
    with pytest.raises(ToolError):
        HW.workforce_routage(ctx, "tp_1", "x")


def test_evaluation_uses_plan_discovery(monkeypatch):
    ctx, _, _ = _setup(monkeypatch)
    r = HW.workforce_evaluation(ctx, "tp_1")
    assert r["verdict"] == "a_valider" and r["score_global"] is None
