"""Universal Workspace — lot BUILD : A1 (5 étapes, périmètre et impact), A9 (AI Workforce Builder), A10.1 (actions
décidées par le backend). Tests purs (aucune table, aucun LLM)."""
import importlib.util
import pathlib

import pytest

from backend.eia import mesh_architect as ma
from backend.eia import workforce_spec as ws
from backend.eia import workforce_versions as wv
from backend.factory import workspace_factory as WF
from backend.factory import workspace_members as WM

_s = importlib.util.spec_from_file_location("t_mesh_uw", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_s)
_s.loader.exec_module(t_mesh)


def _wf():
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m, mutualiser=["AG03"])
    return wv.stage(None, ws.build(plan_id="p1", discovery=d, mesh=m, eia=a), "owner@x")


# --- A1 : 5 étapes ----------------------------------------------------------------------------------------------
def test_five_build_steps_with_perimeter_first():
    assert [k for k, _ in WF.STEPS] == ["perimetre", "discovery", "architecture", "simulation_validation", "build_deploy"]
    empty = WF.state(None, None, [])
    assert [e["statut"] for e in empty["etapes"]][0] == "a_faire" and empty["prochaine_etape"] == "perimetre"
    nxt = WF.next_action(empty["etapes"], None)
    assert nxt["code"] == "perimetre"
    st = WF.state(None, None, ["c.s.t"])
    assert st["prochaine_etape"] == "discovery" and WF.next_action(st["etapes"], None)["code"] == "discovery"


def test_a11_recette_anomalies_fixed():
    from backend.factory import portal_ops as PO
    # 1. liste à virgules saisie à la création : autant de sources que de tables
    assert PO.table_list("c.s.a, c.s.b;c.s.c\nc.s.d") == ["c.s.a", "c.s.b", "c.s.c", "c.s.d"]
    # 2. périmètre mal formé : l'étape 1 n'est pas « fait »
    assert WF.state(None, None, ["c.s.a,c.s.b"])["etapes"][0]["statut"] == "a_faire"
    # 3. conception faite sans organisation : bouton et prochaine action « Construire l'organisation »
    st = WF.state({"discovery": {"t": 1}}, {"status": "mesh_valide", "eia": {"agents": {"k": {}}}}, ["c.s.t"])
    assert WF.next_action(st["etapes"], None)["code"] == "organisation"
    acts = {a["code"]: a for a in WF.actions(workspace_id="w", factory_id="p", nom="N", st=st, arch={"status": "mesh_valide"},
                                             rights=WM.rights(WM.OWNER), has_discovery=True, has_workforce=False,
                                             deployables=[])}
    assert acts["organisation"]["chemin"] == "tc/plans/p/workforce" and "valider_org" not in acts


def test_a5_response_style_applied_to_every_ai_employee():
    from backend.agent_runtime import RESPONSE_STYLE, AgentConfig, system_prompt
    cfg = AgentConfig(agent_id="a", version=1, name="Analyste", model_endpoint="m", instructions="Tu es Léa, chaleureuse.")
    p = system_prompt(cfg, {})
    assert p.startswith("Tu es Léa, chaleureuse.") and p.rstrip().endswith(RESPONSE_STYLE[-1])
    assert "2 à 4 phrases" in p and "personnalité" in p and p.count("## Style de réponse") == 1


def test_scope_impact_lists_added_removed_and_touched_employees():
    spec = _wf()["spec"]
    emp = next(e for e in spec["employes"] if (e.get("contexte") or {}).get("tables"))
    t = emp["contexte"]["tables"][0]
    cur = [f"cat.sch.{WF._tname(t)}", "cat.sch.autre"]
    imp = WF.scope_impact(cur, ["cat.sch.autre", "cat.sch.nouvelle"], spec, True, "deployee")
    assert imp["ajoutees"] == ["cat.sch.nouvelle"] and imp["retirees"] == [cur[0]]
    assert emp["id"] in [e["id"] for e in imp["employes"]] and imp["consequences"]
    assert WF.scope_impact(cur, list(cur), spec, True)["inchange"] is True
    with pytest.raises(WF.FactoryError):
        WF.scope_impact(cur, ["pas_un_nom_complet"], spec, True)


# --- A10.1 : actions décidées par le backend --------------------------------------------------------------------
def _acts(status, role, has_wf=False, deploy=("AG01",)):
    st = WF.state({"discovery": {"tables": [1]}}, {"status": status, "eia": {"agents": {"k": {}}}} if status else None, ["c.s.t"])
    return {a["code"]: a for a in WF.actions(workspace_id="ws a", factory_id="p/1", nom="N", st=st,
                                             arch={"status": status} if status else None, rights=WM.rights(role),
                                             has_discovery=True, has_workforce=has_wf, deployables=list(deploy))}


def test_actions_follow_state_and_role():
    a = _acts("", WM.OWNER)
    assert set(a) == {"discovery", "mesh"} and a["mesh"]["chemin"] == "tc/plans/p%2F1/mesh"
    assert a["discovery"]["chemin"] == "workspaces/ws%20a/factory/discover"
    b = _acts("brouillon", WM.CONTRIB)
    assert b["mesh"]["autorise"] and not b["valider_mesh"]["autorise"] and b["valider_mesh"]["motif"]
    c = _acts("mesh_valide", WM.OWNER, has_wf=True)
    assert {"design", "valider_org"} <= set(c) and c["valider_org"]["corps"] == {"status": "eia_valide"}
    d = _acts("eia_valide", WM.OWNER, deploy=())
    assert not d["construire"]["autorise"] and "déployable" in d["construire"]["motif"]
    r = _acts("eia_valide", WM.READER)
    assert all(not x["autorise"] for x in r.values())
    assert WF.actions(workspace_id="w", factory_id=None, nom="", st={}, arch=None, rights={}, has_discovery=False,
                      has_workforce=False, deployables=[]) == []


# --- A9 : AI Workforce Builder ----------------------------------------------------------------------------------
def test_evolve_keeps_active_version_and_validates():
    w = _wf()
    t = w["spec"]["equipes"][0]
    member = t["membres"][0]
    w2 = wv.evolve(w, [{"op": "ajouter_agent", "agent": {"agent_id": "a1", "nom": "Analyste", "template": "AG01"},
                        "equipe": t["id"]},
                       {"op": "modifier", "employe": member, "champs": {"nom": "Nouveau", "autonomie": "N1"}}], "owner@x")
    assert w2["spec"] == w["spec"] and w2["preparation"]["statut"] == "preparation"
    assert w2["preparation"]["version"] == w["spec"]["version"] + 1
    assert ws.validate(w2["preparation"]) == []
    added = next(e for e in w2["preparation"]["employes"] if e.get("agent_id") == "a1")
    assert added["origine"] == "saisi" and added["manager"] == t["manager"] and added["id"] in \
        next(x for x in w2["preparation"]["equipes"] if x["id"] == t["id"])["membres"]
    df = wv.diff(w2)
    assert df["ajoutes"] == [added["id"]] and member in df["modifies"] and len(df["changements"]) == 2
    w3 = wv.evolve(w2, [{"op": "retirer", "employe": added["id"]}], "owner@x")      # cumul sur la même préparation
    assert w3["preparation"]["version"] == w2["preparation"]["version"] and wv.diff(w3)["ajoutes"] == []
    act = wv.activate(w2, "owner@x")
    assert act["spec"]["version"] == w2["preparation"]["version"] and act["historique"][0]["version"] == w["spec"]["version"]
    assert wv.rollback(act, "owner@x")["spec"]["version"] == w["spec"]["version"]


def test_change_manager_reorganises_team():
    w = _wf()
    t = w["spec"]["equipes"][0]
    new, old = t["membres"][0], t["manager"]
    p = wv.evolve(w, [{"op": "changer_manager", "equipe": t["id"], "manager": new}], "o")["preparation"]
    tt = next(x for x in p["equipes"] if x["id"] == t["id"])
    assert tt["manager"] == new and old in tt["membres"] and new not in tt["membres"]
    assert ws.validate(p) == []


@pytest.mark.parametrize("op", [
    {"op": "modifier", "employe": "?", "champs": {"nom": "x"}},
    {"op": "inconnue"},
    {"op": "ajouter_agent", "agent": {"agent_id": "a", "template": "ZZ"}, "equipe": "?"},
])
def test_evolve_rejects_invalid_operations(op):
    w = _wf()
    with pytest.raises(wv.VersionError):
        wv.evolve(w, [op], "o")


def test_evolve_refuses_n5_manager_removal_and_busy_employee():
    w = _wf()
    t = w["spec"]["equipes"][0]
    busy = next(m["employe"] for m in w["spec"]["missions"] if m["employe"] != t["manager"])
    for op in ({"op": "modifier", "employe": t["membres"][0], "champs": {"autonomie": "N5"}},
               {"op": "retirer", "employe": t["manager"]}, {"op": "retirer", "employe": busy}):
        with pytest.raises(wv.VersionError):
            wv.evolve(w, [op], "o")
    with pytest.raises(wv.VersionError):
        wv.evolve({"spec": None}, [{"op": "retirer", "employe": "x"}], "o")
