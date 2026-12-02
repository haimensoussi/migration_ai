"""V1.1 I2 (L07, L08, L10, L11) — Factory Team, Skills système, Asset Generator, cycle de vie persistant.

Les agents LLM sont testés avec MockLLMProvider (réponses scriptées, aucun réseau) : MOCK_OK, pas une preuve du
comportement d'un modèle réel (recette I6).
"""
import importlib.util
import json
from dataclasses import replace
from pathlib import Path

import pytest

from backend.factory import manifest as M
from backend.factory import skills as S
from backend.factory import templates as T
from backend.factory import validation as V
from backend.factory.asset_generator import CORE_ASSETS, STANDARD_REFS
from backend.factory.assets import KINDS, Asset, register_kind
from backend.factory.capabilities import CapabilityManifest, MenuEntry
from backend.factory.engine import FactoryEngine, FactoryError
from backend.factory.persistence import ManifestRepository, PersistentStore
from backend.factory.team import INTENTS, ROLES, WORKFLOW_ROLES, Design, FactoryTeam, classify
from backend.providers.errors import LLMError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.providers.memory_llm import MockLLMProvider

ROOT = Path(__file__).resolve().parents[1]
CAT = "dataops_dev.ai_studio"
FIN = {"name": "Finance Intelligence", "domain": "Finance", "objectives": ["Améliorer la rentabilité"],
       "sources": ["Grand livre"]}
HR = {"name": "HR Intelligence", "domain": "RH", "objectives": ["Réduire le turnover"], "sources": ["Effectifs"]}


def table(n):
    return f"{CAT}.{n}"


@pytest.fixture
def db():
    d = MemoryDatabase()
    assert d.load_script((ROOT / "database/workspace_factory_schema.sql").read_text(encoding="utf-8")) == []
    d.grant("app", *(table(t) for t in ("wf_manifests", "wf_workspaces", "wf_journal")))
    return d


def persistent_team(db, llm=None):
    repo = ManifestRepository(InMemoryDataProvider(db, "app"), table)
    return FactoryTeam(FactoryEngine(store=PersistentStore(repo)), llm=llm, model="mock-chat")


def build(team, d=FIN):
    return team.builder.build(Design(d["name"], d["domain"], d["objectives"], d["sources"]), owner="alice")[0]


# -- L07 rôles et sélection dynamique --------------------------------------------------------------------------
def test_six_roles_two_llm_four_python_and_nine_workflows():
    assert len(ROLES) == 6 and [k for k, (_, t) in ROLES.items() if t == "llm"] == ["WF-AG01", "WF-AG02"]
    assert set(INTENTS) == {"create", "configure", "extend", "validate", "upgrade", "diagnose", "repair",
                            "archive", "restore"}
    assert all(len(r) < 6 for r in WORKFLOW_ROLES.values())             # jamais les 6 rôles par principe
    assert WORKFLOW_ROLES["validate"] == ("WF-AG05",) and "WF-AG02" not in WORKFLOW_ROLES["repair"]


@pytest.mark.parametrize("text,intent", [
    ("Crée un Workspace Finance", "create"), ("Configure les seuils du Workspace RH", "configure"),
    ("Ajoute une capacité au Workspace", "extend"), ("Contrôle la conformité", "validate"),
    ("Mets à niveau le template", "upgrade"), ("Diagnostique le Workspace Projets", "diagnose"),
    ("Répare le Workspace", "repair"), ("Archive le Workspace", "archive"), ("Restaure le Workspace", "restore")])
def test_rule_classifier_covers_the_nine_workflows(text, intent):
    assert classify(text) == intent


def test_leader_uses_llm_when_valid_MOCK_OK():
    llm = MockLLMProvider([json.dumps({"intent": "create", "workspace": "Finance Intelligence", "resume": "ok"})])
    t = FactoryTeam(llm=llm, model="mock-chat")
    p = t.leader.plan("Je veux un espace pour piloter la rentabilité")
    assert p.source == "llm" and p.intent == "create" and p.roles == WORKFLOW_ROLES["create"]
    assert t.usage.llm_calls == 1 and t.usage.fallbacks == 0


@pytest.mark.parametrize("step", ["pas du json", json.dumps({"intent": "supprimer_tout"}), LLMError("indispo")])
def test_leader_falls_back_to_rules_on_invalid_output_or_error(step):
    t = FactoryTeam(llm=MockLLMProvider([step]), model="mock-chat")
    p = t.leader.plan("Archive le Workspace RH")
    assert p.source == "repli_regles" and p.intent == "archive" and t.usage.fallbacks == 1


def test_leader_refuses_unrecognised_request_without_llm():
    with pytest.raises(FactoryError):
        FactoryTeam().leader.plan("bonjour")


def test_architect_never_designs_business_organisation_MOCK_OK():
    out = {"name": "x", "domain": "Finance", "objectives": ["Rentabilité"], "config": {"seuil_marge": "5"},
           "agents": [{"name": "Analyste"}], "teams": ["Finance"], "managers": ["DAF"]}
    t = FactoryTeam(llm=MockLLMProvider([json.dumps(out)]), model="mock-chat")
    d = t.architect.design(FIN)
    assert d.source == "llm" and d.removed == ["agents", "managers", "teams"]
    assert d.name == "Finance Intelligence" and d.config == {"seuil_marge": "5"}
    m, _ = t.builder.build(d, "alice")
    assert m.org_ref == "" and "agents" not in json.dumps(m.to_dict())


def test_python_roles_make_no_llm_call():
    llm = MockLLMProvider([])                                    # tout appel LLM lèverait « script épuisé »
    t = FactoryTeam(llm=llm, model="mock-chat")
    m = build(t)
    S.invoke(t, "valider_conformite", workspace_id=m.workspace_id)
    S.invoke(t, "diagnostiquer", workspace_id=m.workspace_id)
    t.lifecycle.archive(m.workspace_id, "alice")
    assert t.usage.llm_calls == 0 and t.engine.llm_calls == 0 and llm.calls == []


# -- L08 Skills et Tools système -------------------------------------------------------------------------------
def test_twelve_system_skills_with_contracts_and_tool_schemas():
    assert [s.skill_id for s in S.SKILLS] == [f"WF-SK{i:02d}" for i in range(1, 13)]
    assert {s.role for s in S.SKILLS} == set(ROLES) and {s.kind for s in S.SKILLS} == {"llm", "python"}
    assert all(s.kind == "llm" for s in S.SKILLS if s.role in ("WF-AG01", "WF-AG02"))
    sch = S.tool_schemas()
    assert len(sch) == 12 and all(x["function"]["parameters"]["required"] for x in sch)
    assert len(S.tool_schemas("WF-AG06")) == 6


def test_skill_invocation_traced_and_inputs_checked():
    t = FactoryTeam()
    m = build(t)
    rep = S.invoke(t, "WF-SK06", workspace_id=m.workspace_id)
    assert rep["conforme"] and t.trace[-1] == ("WF-SK06", "WF-AG05", "python")
    with pytest.raises(ValueError):
        S.invoke(t, "WF-SK06", workspace_id=m.workspace_id, sql="DROP TABLE x")
    with pytest.raises(KeyError):
        S.invoke(t, "WF-SK99")
    with pytest.raises(ValueError):
        S.invoke(t, "archiver_restaurer", workspace_id=m.workspace_id, operation="delete", validateur="a")


# -- L10 Asset Generator ---------------------------------------------------------------------------------------
def test_core_assets_point_to_existing_v1_modules():
    for a in CORE_ASSETS:
        assert importlib.util.find_spec(a.payload_ref) is not None, a.payload_ref


def test_generated_workspace_passes_the_12_controls_and_generation_is_idempotent():
    t = FactoryTeam()
    m = build(t)
    assert set(STANDARD_REFS) <= set(m.assets) and m.cfg()["registre_kpi"] == "initialise"
    rep = V.report(t.engine, m.workspace_id)
    assert rep["total"] == 12 and rep["conforme"], rep["anomalies"]
    again, added = t.generator.generate(m.workspace_id)
    assert added == [] and again.revision == m.revision


def test_assets_are_shared_not_copied_between_workspaces():
    t = FactoryTeam()
    a, b = build(t), build(t, HR)
    n = t.engine.assets.count()
    assert t.engine.assets.users("tool", "forecast") == {a.workspace_id, b.workspace_id}
    t.engine.assets.publish(Asset("tool", "forecast", "1.1.0", "Prévision v1.1", payload_ref="backend.eia.forecast"))
    assert t.engine.assets.count() == n + 1
    assert t.engine.assets.resolve("tool:forecast@latest").version == "1.1.0"


def test_new_asset_kind_can_be_registered():
    with pytest.raises(ValueError):
        register_kind("Bad Kind")
    register_kind("dataset")
    register_kind("dataset")
    assert KINDS.count("dataset") == 1
    KINDS.remove("dataset")


# -- L11 cycle de vie persistant -------------------------------------------------------------------------------
def test_manifests_persist_and_reload_after_restart(db):
    t = persistent_team(db)
    m = build(t)
    t2 = persistent_team(db)                                      # « redémarrage » : nouveau moteur, même base
    assert t2.engine.get(m.workspace_id) == m
    assert [x.revision for x in t2.engine.store.repo.revisions(m.workspace_id)] == list(range(1, m.revision + 1))


def test_archive_then_restore_is_identical_and_persisted(db):
    t = persistent_team(db)
    m = build(t)
    with pytest.raises(FactoryError):
        t.lifecycle.archive(m.workspace_id, "")
    arc = t.lifecycle.archive(m.workspace_id, "alice")
    assert arc.status == "archive" and t.lifecycle.archive(m.workspace_id, "alice") == arc     # idempotent
    t.engine.caps.publish(CapabilityManifest("DEMO_CAPABILITY", "Démo", "1.0.0", requires=("WS17",)))
    with pytest.raises(FactoryError):
        t.engine.activate(m.workspace_id, "DEMO_CAPABILITY", {"workspace_owner"}, "alice")
    res = t.lifecycle.restore(m.workspace_id, "alice")
    assert res.status == "actif" and res.fingerprint() == m.fingerprint() and res.revision == arc.revision + 1
    assert persistent_team(db).engine.get(m.workspace_id) == res
    actions = [j["action"] for j in t.engine.store.repo.journal(m.workspace_id)]
    assert actions[-2:] == ["archive", "restore"]


def test_rollback_moves_pointer_without_deleting_revisions(db):
    t = persistent_team(db)
    m = build(t)
    t.engine.caps.publish(CapabilityManifest("DEMO_CAPABILITY", "Démo", "1.0.0",
                                             menus=(MenuEntry("Démo", T.BUSINESS),)))
    act = t.engine.activate(m.workspace_id, "DEMO_CAPABILITY", {"workspace_owner"}, "alice")
    back = t.engine.rollback(m.workspace_id, "test")
    assert back == m and persistent_team(db).engine.get(m.workspace_id) == m
    assert act.revision in [x.revision for x in t.engine.store.repo.revisions(m.workspace_id)]


def test_diagnose_and_repair_a_damaged_workspace():
    t = FactoryTeam()
    m = build(t)
    cfg = {k: v for k, v in m.cfg().items() if k != "registre_kpi"}
    broken = t.engine.store.save(m.evolve(components=m.components[:-1], config=cfg,
                                          capabilities={"GHOST_CAP": "9.9.9"},
                                          assets=[a for a in m.assets if not a.startswith("tool:")]), "test")
    rep = t.lifecycle.diagnose(broken.workspace_id)
    codes = {a["code"] for a in rep["anomalies"]}
    assert {"VC01", "VC02", "VC04", "VC06", "VC07", "VC09"} <= codes and all(p["automatique"] for p in rep["plan"])
    with pytest.raises(FactoryError):
        t.lifecycle.repair(broken.workspace_id, "")
    fixed, after = t.lifecycle.repair(broken.workspace_id, "alice")
    assert after["conforme"], after["anomalies"]
    assert fixed.objectives == m.objectives and fixed.sources == m.sources and "GHOST_CAP" not in fixed.caps()


def test_template_upgrade_keeps_everything_and_shows_diff():
    t = FactoryTeam()
    m = t.engine.store.save(build(t).evolve(org_ref="org:finance@1"), "org")
    extra = T.Component("WS21", "Composant futur de test", T.BUSINESS, mandatory=False)
    T.register(T.WorkspaceTemplate("generic", "1.5.0", T.COMPONENTS + (extra,)))
    try:
        up, d = t.lifecycle.upgrade_template(m.workspace_id, "1.5.0", "alice")
        assert up.template == "generic@1.5.0" and d["components"] == {"ajoutes": ["WS21"], "retires": []}
        for k in ("objectives", "sources", "assets", "config", "capabilities", "org_ref"):
            assert getattr(up, k) == getattr(m, k), k
        assert V.report(t.engine, m.workspace_id)["conforme"]
        assert t.lifecycle.upgrade_template(m.workspace_id, "1.5.0", "alice")[1] == {}
    finally:
        T.TEMPLATES.pop("generic@1.5.0")


def test_zero_data_ingestion_and_isolation_controls_detect_violations():
    t = FactoryTeam()
    a, b = build(t), build(t, HR)
    bad = t.engine.store.save(a.evolve(config={**a.cfg(), "rows": "1;2;3", "lien": b.workspace_id}), "test")
    codes = {x["code"] for x in V.report(t.engine, bad.workspace_id)["anomalies"]}
    assert {"VC08", "VC12"} <= codes
    assert V.report(t.engine, b.workspace_id)["conforme"]                 # l'autre Workspace n'est pas affecté
