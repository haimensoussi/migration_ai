"""V1.1 I3 (L09, L17) — 9 workflows de la Workspace Factory et intégration HakimAI.

Sans LLM (Python First) : HakimAI renseigne les paramètres ; le comportement d'un modèle réel relève de la recette I6.
"""
import types
from pathlib import Path

import pytest

from backend import hakim
from backend.factory import templates as T
from backend.factory import validation as V
from backend.factory.capabilities import CapabilityManifest, MenuEntry
from backend.factory.engine import FactoryError
from backend.factory.service import build_service
from backend.factory.team import WORKFLOW_ROLES
from backend.factory.workflows import LABELS, MODIFYING, READ_ONLY, WORKFLOWS
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.tool_registry import ToolContext, ToolError, ToolRegistry, resolve_executor
from tools.hakim_tools import Platform

ROOT = Path(__file__).resolve().parents[1]
A, B, ADM = "alice@sncf.fr", "bob@sncf.fr", "admin@sncf.fr"
FIN = {"name": "Finance Intelligence", "domain": "Finance", "objectives": ["Améliorer la rentabilité"],
       "sources": ["Grand livre"]}
REG = ToolRegistry(hakim.TOOLS)


def table(n):
    return f"dataops_dev.ai_studio.{n}"


def created(svc, d=FIN, user=A):
    p = svc.workflows.propose("create", user, set(), None, **d)
    run = svc.workflows.approve(p.proposal_id, user)
    assert run.status == "reussi", run.detail
    return svc.engine.get(p.workspace_id)


def demo_cap(svc):
    svc.engine.caps.publish(CapabilityManifest("DEMO_CAPABILITY", "Démo", "1.0.0",
                                               menus=(MenuEntry("Démo", T.BUSINESS),)))


def failing_report(monkeypatch):
    monkeypatch.setattr(V, "report", lambda eng, wid: {"workspace_id": wid, "conformes": 11, "total": 12,
                                                       "conforme": False, "anomalies": [{"code": "VC99"}]})


# -- L09 : les 9 workflows ----------------------------------------------------------------------------------------
def test_nine_workflows_two_read_only_seven_modifying():
    assert len(WORKFLOWS) == 9 and set(READ_ONLY) | set(MODIFYING) == set(WORKFLOWS)
    assert not set(READ_ONLY) & set(MODIFYING)
    assert set(WORKFLOW_ROLES) == set(WORKFLOWS) and LABELS["create"] == "WF-CREATE"


def test_create_writes_nothing_before_human_approval():
    svc = build_service()
    p = svc.workflows.propose("create", A, set(), None, **FIN)
    assert svc.engine.store.manifests == {} and svc.engine.store.journal == []
    assert p.preview["composants"] == 20 and not p.blocking() and p.roles == WORKFLOW_ROLES["create"]
    with pytest.raises(FactoryError, match="Validation humaine"):
        svc.workflows.approve(p.proposal_id, "")
    run = svc.workflows.approve(p.proposal_id, A)
    m = svc.engine.get(p.workspace_id)
    assert run.status == "reussi" and run.report["conforme"] and m.owner == A
    assert [s[0] for s in run.steps] == list(WORKFLOW_ROLES["create"]) and {s[2] for s in run.steps} == {"fait"}


def test_proposal_is_single_use_and_can_be_rejected():
    svc = build_service()
    p = svc.workflows.propose("create", A, set(), None, **FIN)
    svc.workflows.reject(p.proposal_id, A, "pas maintenant")
    with pytest.raises(FactoryError, match="déjà traitée"):
        svc.workflows.approve(p.proposal_id, A)
    assert svc.engine.store.manifests == {}
    q = svc.workflows.propose("create", A, set(), None, **FIN)
    svc.workflows.approve(q.proposal_id, A)
    with pytest.raises(FactoryError, match="déjà traitée"):
        svc.workflows.approve(q.proposal_id, A)


def test_create_blocked_without_objective_or_when_name_exists():
    svc = build_service()
    p = svc.workflows.propose("create", A, set(), None, name="Vide", domain="X")
    assert p.blocking()
    with pytest.raises(FactoryError, match="non exécutable"):
        svc.workflows.approve(p.proposal_id, A)
    created(svc)
    assert "existe déjà" in " ".join(svc.workflows.propose("create", B, set(), None, **FIN).blocking())


def test_modifying_workflows_reserved_to_owner_or_admin():
    svc = build_service()
    m = created(svc)
    with pytest.raises(FactoryError, match="propriétaire"):
        svc.workflows.propose("archive", B, set(), m.workspace_id)
    p = svc.workflows.propose("archive", ADM, {"platform_admin"}, m.workspace_id)
    with pytest.raises(FactoryError, match="propriétaire"):
        svc.workflows.approve(p.proposal_id, B)            # le validateur doit lui aussi avoir les droits
    with pytest.raises(FactoryError, match="propriétaire"):
        svc.workflows.approve(p.proposal_id, ADM)          # rôle administrateur non présenté : refus
    assert svc.workflows.approve(p.proposal_id, ADM, {"platform_admin"}).status == "reussi"


def test_configure_shows_diff_and_refuses_organisation_or_no_change():
    svc = build_service()
    m = created(svc)
    p = svc.workflows.propose("configure", A, set(), m.workspace_id, config={"seuil_alerte": "80"})
    assert p.preview["diff"]["config"]["ajoutes"] == ["seuil_alerte"] and not p.blocking()
    assert svc.workflows.approve(p.proposal_id, A).status == "reussi"
    assert svc.engine.get(m.workspace_id).cfg()["seuil_alerte"] == "80"
    assert "agents" in " ".join(svc.workflows.propose("configure", A, set(), m.workspace_id,
                                                     config={"agents": "x"}).blocking())
    assert "aucune modification" in " ".join(svc.workflows.propose("configure", A, set(), m.workspace_id,
                                                                  config={"seuil_alerte": "80"}).blocking())


def test_extend_activates_capability_and_refuses_reserved_ids():
    svc = build_service()
    demo_cap(svc)
    m = created(svc)
    p = svc.workflows.propose("extend", A, set(), m.workspace_id, capability="DEMO_CAPABILITY")
    assert p.preview["menus"] == ["Démo"] and svc.workflows.approve(p.proposal_id, A).status == "reussi"
    assert svc.engine.get(m.workspace_id).caps() == {"DEMO_CAPABILITY": "1.0.0"}
    for cid in ("ENT_TWIN", "GROWTH_STRATEGY", "PHYSICAL_CORE", "TWIN_SYNC"):
        assert svc.workflows.propose("extend", A, set(), m.workspace_id, capability=cid).blocking()


def test_stale_proposal_is_refused():
    svc = build_service()
    m = created(svc)
    a = svc.workflows.propose("configure", A, set(), m.workspace_id, config={"k": "1"})
    b = svc.workflows.propose("configure", A, set(), m.workspace_id, config={"k": "2"})
    svc.workflows.approve(a.proposal_id, A)
    with pytest.raises(FactoryError, match="périmée"):
        svc.workflows.approve(b.proposal_id, A)
    assert b.status == "perimee" and svc.engine.get(m.workspace_id).cfg()["k"] == "1"


def test_failed_validation_rolls_back_to_previewed_revision(monkeypatch):
    svc = build_service()
    m = created(svc)
    p = svc.workflows.propose("configure", A, set(), m.workspace_id, config={"k": "1"})
    failing_report(monkeypatch)
    run = svc.workflows.approve(p.proposal_id, A)
    after = svc.engine.get(m.workspace_id)
    assert run.status == "echec" and "VC99" in run.detail and p.status == "echec"
    assert after.revision == m.revision and "k" not in after.cfg()
    assert {s[2] for s in run.steps} == {"interrompu"}


def test_failed_creation_archives_never_deletes(monkeypatch):
    svc = build_service()
    p = svc.workflows.propose("create", A, set(), None, **FIN)
    failing_report(monkeypatch)
    assert svc.workflows.approve(p.proposal_id, A).status == "echec"
    assert svc.engine.get(p.workspace_id).status == "archive"
    assert svc.engine.store.journal[-1][2] == "create_failed"


def test_archive_then_restore_without_data_loss():
    svc = build_service()
    m = created(svc)
    p = svc.workflows.propose("archive", A, set(), m.workspace_id)
    assert p.preview["impact"]["perte_de_donnees"] is False
    svc.workflows.approve(p.proposal_id, A)
    assert svc.engine.get(m.workspace_id).status == "archive"
    assert svc.workflows.propose("archive", A, set(), m.workspace_id).blocking()
    r = svc.workflows.propose("restore", A, set(), m.workspace_id)
    assert svc.workflows.approve(r.proposal_id, A).status == "reussi"
    back = svc.engine.get(m.workspace_id)
    assert back.status == "actif" and back.assets == m.assets and back.objectives == m.objectives
    assert svc.workflows.propose("restore", A, set(), m.workspace_id).blocking()


def test_upgrade_previews_diff_then_applies():
    svc = build_service()
    m = created(svc)
    assert svc.workflows.propose("upgrade", A, set(), m.workspace_id, version="9.9.9").blocking()
    extra = T.Component("WS21", "Composant futur de test", T.BUSINESS, mandatory=False)
    T.register(T.WorkspaceTemplate("generic", "1.5.0", T.COMPONENTS + (extra,)))
    try:
        p = svc.workflows.propose("upgrade", A, set(), m.workspace_id, version="1.5.0")
        assert p.preview["diff"]["components"] == {"ajoutes": ["WS21"], "retires": []}
        assert svc.workflows.approve(p.proposal_id, A).status == "reussi"
        assert svc.engine.get(m.workspace_id).template == "generic@1.5.0"
        assert svc.workflows.propose("upgrade", A, set(), m.workspace_id, version="1.5.0").blocking()
    finally:
        T.TEMPLATES.pop("generic@1.5.0")


def test_diagnose_read_only_then_repair():
    svc = build_service()
    m = created(svc)
    assert svc.workflows.propose("repair", A, set(), m.workspace_id).blocking() == ["rien à réparer"]
    broken = svc.engine.store.save(m.evolve(components=m.components[:-1]), "test")
    rev = broken.revision
    d = svc.workflows.run("diagnose", m.workspace_id, B)               # lecture : tout utilisateur
    assert d.report["plan"] and svc.engine.get(m.workspace_id).revision == rev
    p = svc.workflows.propose("repair", A, set(), m.workspace_id)
    run = svc.workflows.approve(p.proposal_id, A)
    assert run.status == "reussi" and svc.workflows.run("validate", m.workspace_id, B).report["conforme"]
    with pytest.raises(FactoryError, match="propose"):
        svc.workflows.run("archive", m.workspace_id, A)
    with pytest.raises(FactoryError, match="lecture seule"):
        svc.workflows.propose("validate", A, set(), m.workspace_id)


def test_workflows_persist_on_wf_tables():
    db = MemoryDatabase()
    assert db.load_script((ROOT / "database/workspace_factory_schema.sql").read_text(encoding="utf-8")) == []
    db.grant("app", *(table(t) for t in ("wf_manifests", "wf_workspaces", "wf_journal")))
    svc = build_service(InMemoryDataProvider(db, "app"), table)
    m = created(svc)
    p = svc.workflows.propose("configure", A, set(), m.workspace_id, config={"k": "1"})
    svc.workflows.approve(p.proposal_id, A)
    again = build_service(InMemoryDataProvider(db, "app"), table)
    assert again.engine.get(m.workspace_id) == svc.engine.get(m.workspace_id)
    assert again.find("finance intelligence").workspace_id == m.workspace_id


# -- L17 : intégration HakimAI ------------------------------------------------------------------------------------
def hctx(svc, user=A, admin=False):
    repo = types.SimpleNamespace(s=types.SimpleNamespace(table=lambda n: f"t.{n}"))
    return ToolContext(user_email=user, platform=Platform(repo, None, user, admin, {"page": "HakimAI"},
                                                          factory=lambda: svc))


def run(c, tid, **a):
    return REG.run(REG.specs[tid], c, a)


def test_factory_tools_registered_in_the_single_hakim_runtime():
    fac = [t for t in hakim.TOOLS if t.executor.startswith("tools.hakim_factory_tools:")]
    assert [t.tool_id for t in fac] == ["factory_lister", "factory_contexte", "factory_verifier",
                                         "factory_previsualiser", "factory_executer"]
    writes = [t.tool_id for t in fac if not t.read_only]
    assert writes == ["factory_executer"] and REG.specs["factory_executer"].requires_confirmation
    for t in fac:
        resolve_executor(t.executor)
    cfg = hakim.config("mod")
    assert {t.tool_id for t in fac} <= set(cfg.tool_ids) and "Workspace Factory" in cfg.instructions
    assert cfg.agent_id == "hakimai"


def test_hakim_preview_then_execute_create():
    svc = build_service()
    c = hctx(svc)
    prev = run(c, "factory_previsualiser", workflow="create",
               parametres={"nom": "HR Intelligence", "domaine": "RH", "objectifs": "Réduire le turnover"})
    assert prev["executable"] and "_design" not in prev["apercu"] and svc.engine.store.manifests == {}
    out = run(c, "factory_executer", workflow="create",
              parametres={"nom": "HR Intelligence", "domaine": "RH", "objectifs": "Réduire le turnover"})
    assert out["statut"] == "reussi" and out["valide_par"] == A and out["conformite"] == "12/12"
    lst = run(c, "factory_lister")
    assert [w["nom"] for w in lst["workspaces"]] == ["HR Intelligence"] and len(lst["workflows"]) == 9
    ctxt = run(c, "factory_contexte", workspace="HR Intelligence")
    assert "workspace_owner" in ctxt["vos_roles"]
    assert run(c, "factory_verifier", workspace="HR Intelligence")["rapport"]["conforme"]


def test_hakim_execute_refuses_stale_revision_and_non_owner():
    svc = build_service()
    m = created(svc)
    c = hctx(svc)
    prev = run(c, "factory_previsualiser", workflow="configure", workspace=m.name, parametres={"config": {"k": "1"}})
    svc.engine.store.save(svc.engine.get(m.workspace_id).evolve(config={**m.cfg(), "z": "0"}), "autre")
    with pytest.raises(ToolError, match="a changé"):
        run(c, "factory_executer", workflow="configure", workspace=m.name, parametres={"config": {"k": "1"}},
            revision_attendue=prev["revision"])
    with pytest.raises(ToolError, match="propriétaire"):
        run(hctx(svc, B), "factory_executer", workflow="archive", workspace=m.name)
    assert run(hctx(svc, ADM, admin=True), "factory_executer", workflow="archive", workspace=m.name)["statut"] == "reussi"


def test_hakim_tools_refuse_bad_input_and_absent_factory():
    svc = build_service()
    created(svc)
    c = hctx(svc)
    with pytest.raises(ToolError, match="Paramètre inconnu"):
        run(c, "factory_previsualiser", workflow="create", parametres={"agents": ["x"]})
    with pytest.raises(ToolError, match="introuvable"):
        run(c, "factory_contexte", workspace="Inconnu")
    with pytest.raises(ToolError, match="Non exécutable"):
        run(c, "factory_executer", workflow="extend", workspace="Finance Intelligence",
            parametres={"capacite": "ENT_TWIN"})
    bare = ToolContext(user_email=A, platform=Platform(None, None, A))
    with pytest.raises(ToolError, match="non disponible"):
        run(bare, "factory_lister")


def test_confirmation_card_is_built_by_the_application():
    lines = hakim.describe_action("factory_executer", {"workflow": "archive", "workspace": "Finance Intelligence",
                                                       "revision_attendue": 3})
    assert lines[0] == "Exécuter WF-ARCHIVE sur « Finance Intelligence »" and "Révision vue : 3" in lines
    assert "jamais supprimé" in lines[-1]
