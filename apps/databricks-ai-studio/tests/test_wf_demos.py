"""V1.1 I4 (L14, L16, L20) — EIA Factory liée au Workspace, organigramme dynamique, 4 Workspaces de démonstration.

La découverte est simulée (structure de tables synthétique) : la découverte réelle des sources (droits de
l'utilisateur, transformation.discover) relève de la recette I6.
"""
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from backend import eia_factory as EF
from backend import org_chart as OC
from backend.factory import demos as D
from backend.factory import validation as V
from backend.factory.service import build_service
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase

ROOT = Path(__file__).resolve().parents[1]
A = "alice@sncf.fr"
NAMES = {"finance": "Finance Intelligence", "hr": "HR Intelligence", "project": "Project Intelligence",
         "sncf_network": "SNCF Network Intelligence"}


def discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    disc = {"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []}
    return disc, [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables]


def built(key="finance", svc=None, reg=None):
    svc, reg = svc or build_service(), reg or EF.OrgRegistry()
    m, org = D.build(svc, reg, key, discover, A)
    return svc, reg, m, org


# -- L20 : descripteurs -------------------------------------------------------------------------------------------
def test_four_demo_descriptors_with_sources_to_validate():
    ds = D.descriptors()
    assert {d["cle"]: d["nom"] for d in ds} == NAMES
    for d in ds:
        assert D.check(d) == [] and d["statut_sources"] == "à valider" and d["objectifs"]
        assert all(s.startswith("dataops_dev.ai_studio.") for s in d["sources"])


def test_no_agent_hard_coded_in_demos():                                    # S73
    for f in (ROOT / "data" / "demos").rglob("*"):
        if f.is_file():
            raw = json.loads(f.read_text(encoding="utf-8"))
            assert set(raw) <= D.ALLOWED_KEYS, f
            text = f.read_text(encoding="utf-8").lower()
            for word in ('"agents"', '"equipes"', '"handle"', '"agent_id"', "ag0", "ag10"):
                assert word not in text, (f, word)
    assert any("clé non autorisée : agents" in e for e in D.check({**D.load("hr"), "agents": ["x"]}))
    assert D.check({"cle": "x", "nom": "X", "domaine": "X", "objectifs": ["o"], "sources": ["pas_une_table"]})


def test_each_demo_gets_its_own_generated_organisation():                 # S69-S72
    svc, reg = build_service(), EF.OrgRegistry()
    orgs = {k: D.build(svc, reg, k, discover, A)[1] for k in D.DEMOS}
    teams = {k: json.dumps(o["eia"]["equipes"], sort_keys=True, default=str) for k, o in orgs.items()}
    assert len(set(teams.values())) == 4
    for k, o in orgs.items():
        assert o["concepteur"] == "AG10" and o["statut"] == "a_valider" and EF.agent_keys(o)
        objs = set(o["eia"]["objets"])
        assert objs == set(D.load(k)["sources"])                        # organisation issue des sources du Workspace
        m = svc.find(NAMES[k])
        assert m.org_ref == o["org_id"] and V.report(svc.engine, m.workspace_id)["conforme"]


# -- L14 : generate_org / apply_org -------------------------------------------------------------------------------
def test_generate_org_is_deterministic_and_needs_data():
    disc, cands = discover(["dataops_dev.ai_studio.data_sales_orders"])
    a = EF.generate_org("ws-x", disc, cands, objectives=["o"])
    b = EF.generate_org("ws-x", disc, cands, objectives=["o"])
    assert a["org_id"] == b["org_id"] and a["org_id"].startswith("org:ws-x@")
    with pytest.raises(EF.OrgError, match="Aucune table"):
        EF.generate_org("ws-x", {"tables": [{"table": "t", "erreur": "droits"}]}, [])


def test_eia_factory_does_not_use_the_workspace_architect():
    src = (ROOT / "backend" / "eia_factory.py").read_text(encoding="utf-8")
    assert "mesh_architect" in src and "backend.factory.team" not in src and "WorkspaceArchitect" not in src


def test_apply_org_links_by_reference_after_human_validation():
    svc, reg, m, org = built()
    other = svc.find("Finance Intelligence")
    assert json.dumps(other.to_dict(), default=str).count("equipe-") == 0     # aucune organisation dans le manifeste
    assert reg.get(m.org_ref)["eia"]["equipes"]
    with pytest.raises(EF.OrgError, match="Validation humaine"):
        EF.apply_org(svc.engine, reg, m.workspace_id, org, "")
    with pytest.raises(EF.OrgError, match="autre Workspace"):
        EF.apply_org(svc.engine, reg, m.workspace_id, {**org, "workspace_id": "ws-autre"}, A)
    with pytest.raises(EF.OrgError, match="AG10"):
        EF.apply_org(svc.engine, reg, m.workspace_id, {**org, "concepteur": "WF-AG02"}, A)
    assert EF.apply_org(svc.engine, reg, m.workspace_id, org, A).revision == m.revision     # idempotent


def test_apply_org_rolls_back_when_controls_fail(monkeypatch):
    svc, reg, m, org = built()
    disc, cands = discover(["dataops_dev.ai_studio.data_products"])
    new = EF.generate_org(m.workspace_id, disc, cands)
    monkeypatch.setattr(V, "report", lambda e, w: {"conforme": False, "anomalies": [{"code": "VC99"}]})
    with pytest.raises(EF.OrgError, match="VC99"):
        EF.apply_org(svc.engine, reg, m.workspace_id, new, A)
    after = svc.engine.get(m.workspace_id)
    assert after.revision == m.revision and after.org_ref == org["org_id"]


def test_demo_and_organisation_reference_persist_on_wf_tables():
    db = MemoryDatabase()
    assert db.load_script((ROOT / "database/workspace_factory_schema.sql").read_text(encoding="utf-8")) == []
    table = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
    db.grant("app", *(table(t) for t in ("wf_manifests", "wf_workspaces", "wf_journal")))
    _, _, m, org = built("sncf_network", build_service(InMemoryDataProvider(db, "app"), table))
    again = build_service(InMemoryDataProvider(db, "app"), table)
    assert again.find("SNCF Network Intelligence").org_ref == org["org_id"]


# -- L16 : organigramme -------------------------------------------------------------------------------------------
def test_tree_has_principal_manager_at_root_and_shared_agents_once():      # S57
    _, _, _, org = built()
    t = OC.tree(org)
    root = t["noeuds"][t["racine"]]
    assert root["type"] == "racine" and root["niveau"] == 0
    agents = [k for k, n in t["noeuds"].items() if n["type"] == "agent"]
    managers = {k for k, n in t["noeuds"].items() if n["type"] in ("racine", "manager")}
    for a in agents:
        assert any(p in managers and c == a for p, c in t["liens"]), a
    shared = [a for a in agents if sum(c == a for p, c in t["liens"] if p in managers) > 1]
    assert shared and len(agents) == len(set(agents))


def test_layer_filter():                                                   # S59
    _, _, _, org = built()
    only = OC.tree(org, ("managers",))
    assert {n["type"] for n in only["noeuds"].values()} <= {"racine", "manager"}
    no_tools = OC.tree(org, ("managers", "agents"))
    assert "outil" not in {n["type"] for n in no_tools["noeuds"].values()}
    assert "outil" in {n["type"] for n in OC.tree(org)["noeuds"].values()}
    for bad in (("agents",), ("managers", "inconnu")):
        with pytest.raises(ValueError):
            OC.tree(org, bad)


def test_svg_is_well_formed_static_and_escaped():
    _, _, _, org = built()
    eia = org["eia"]
    eia["equipes"][0]["chef"]["nom"] = 'Chef <b>"R&D"</b>'
    s = OC.svg(org, selected=eia["equipes"][0]["chef_handle"])
    root = ET.fromstring(s)
    assert root.get("viewBox") and "<script" not in s.lower() and "<b>" not in s and "R&amp;D" in s
    assert 'stroke="#F5A623"' in s


def test_detail_panel_for_three_agents():                                  # S58
    _, _, _, org = built("sncf_network")
    keys = sorted(org["eia"]["agents"])[:3]
    assert len(keys) == 3
    for k in keys:
        d = OC.detail(org, k)
        assert d["nom"] and d["role"] and isinstance(d["skills"], list) and isinstance(d["outils"], list)
    chef = OC.detail(org, org["eia"]["equipes"][0]["chef_handle"])
    assert chef["type"] == "manager" and chef["membres"]
    with pytest.raises(ValueError, match="inconnu"):
        OC.detail(org, "inexistant")


def test_svg_renders_a_large_organisation_quickly():                      # R06
    _, _, _, org = built()
    eia = org["eia"]
    tpl = next(iter(eia["agents"].values()))
    eia["agents"] = {f"a{i}": {**tpl, "cle": f"a{i}", "outils": []} for i in range(480)}
    eia["equipes"] = [{**e, "membres": [f"a{i}" for i in range(j, 480, len(eia["equipes"]))]}
                      for j, e in enumerate(eia["equipes"])]
    t0 = time.perf_counter()
    s = OC.svg(org)
    assert time.perf_counter() - t0 < 2 and s.count("<g id=") >= 480
