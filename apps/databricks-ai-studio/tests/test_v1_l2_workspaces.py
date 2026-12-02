"""V1 L2 : Workspaces Enterprise / Domain / Project, héritage des droits, contexte HAKIM, profils, OPT-14."""
from pathlib import Path

import pytest

from backend import workspaces as WS
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.runtime.task_context import TaskContext
from ui.navigation import build_pages

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
BASE = """
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.organizations (org_id STRING, name STRING, status STRING, created_by STRING, created_at TIMESTAMP, updated_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.domains (domain_id STRING, org_id STRING, name STRING, description STRING, status STRING, created_by STRING, created_at TIMESTAMP, updated_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.role_assignments (assignment_id STRING, principal_type STRING, principal STRING, role STRING, scope_type STRING, scope_id STRING, status STRING, granted_by STRING, granted_at TIMESTAMP, revoked_by STRING, revoked_at TIMESTAMP);
"""


@pytest.fixture
def svc():
    db = MemoryDatabase()
    db.load_script((ROOT / "database/workspace_schema.sql").read_text(encoding="utf-8") + BASE)
    db.grant("app", "dataops_dev.ai_studio.*")
    d = InMemoryDataProvider(db, "app")
    d.upsert(T("organizations"), [{"org_id": "sncf_reseau", "name": "SNCF Réseau", "status": "actif"}], keys=["org_id"])
    d.upsert(T("domains"), [{"domain_id": i, "org_id": "sncf_reseau", "name": n, "status": s} for i, n, s in
                            [("supply_chain", "Supply Chain", "actif"), ("pte", "PTE", "actif"), ("old", "Ancien", "archive")]],
             keys=["domain_id"])
    rows = [("1", "user", "dev@sncf.fr", "agent_developer", "domain", "supply_chain", "actif"),
            ("2", "user", "admin@sncf.fr", "platform_admin", "platform", None, "actif"),
            ("3", "user", "metier@sncf.fr", "agent_user", "domain", "pte", "actif"),
            ("4", "user", "revoque@sncf.fr", "agent_developer", "domain", "pte", "revoque")]
    d.upsert(T("role_assignments"), [dict(zip(["assignment_id", "principal_type", "principal", "role", "scope_type",
                                               "scope_id", "status"], r)) for r in rows], keys=["assignment_id"])
    return WS.WorkspaceService(d, T)


def keys(accs):
    return [(a.workspace.key, a.read_only) for a in accs]


def test_tree_has_enterprise_domains_without_archived(svc):
    t = svc.tree()
    assert t.enterprise.name == "SNCF Réseau" and [d.name for d in t.domains] == ["PTE", "Supply Chain"]


def test_platform_role_inherits_everything(svc):
    acc = svc.accesses("admin@sncf.fr")
    assert keys(acc) == [("enterprise:sncf_reseau", False), ("domain:pte", False), ("domain:supply_chain", False)]
    assert all("platform_admin" in a.roles for a in acc) and acc[1].via == "hérité"


def test_domain_role_sees_its_domain_and_enterprise_as_context_only(svc):
    acc = svc.accesses("DEV@sncf.fr")              # casse de l'e-mail ignorée
    assert keys(acc) == [("enterprise:sncf_reseau", True), ("domain:supply_chain", False)]


def test_no_assignment_or_revoked_gives_no_access(svc):
    assert svc.accesses("inconnu@sncf.fr") == [] and svc.accesses("revoque@sncf.fr") == []
    with pytest.raises(DataPermissionError):
        svc.require("inconnu@sncf.fr", "domain:pte")


def test_create_project_rights_inheritance_and_owner(svc):
    p = svc.create_project("dev@sncf.fr", "supply_chain", "Jumeau Argenteuil", "Jumeau de gare")
    assert p.type == "PROJECT" and p.parent_id == "supply_chain" and p.owner == "dev@sncf.fr"
    a = svc.access("dev@sncf.fr", p.key)
    assert a is not None and {"agent_developer", "project_owner"} <= set(a.roles)
    assert svc.access("metier@sncf.fr", p.key) is None          # autre domaine : invisible
    assert svc.access("admin@sncf.fr", p.key) is not None        # héritage platform
    with pytest.raises(ProviderConfigError):
        svc.create_project("dev@sncf.fr", "supply_chain", "jumeau argenteuil")   # doublon
    with pytest.raises(DataPermissionError):
        svc.create_project("metier@sncf.fr", "pte", "Projet PTE")               # agent_user : pas de création
    with pytest.raises(DataPermissionError):
        svc.create_project("dev@sncf.fr", "pte", "Projet PTE")                  # domaine sans droit
    with pytest.raises(ProviderConfigError):
        svc.create_project("dev@sncf.fr", "supply_chain", "x")                 # nom invalide
    with pytest.raises(ProviderConfigError):
        svc.create_project("admin@sncf.fr", "inexistant", "Projet fantôme")


def test_project_owner_without_role_still_has_access(svc):
    p = svc.create_project("admin@sncf.fr", "pte", "Diagnostic PTE")
    svc.data.upsert(T("project_workspaces"), [{"project_id": p.workspace_id, "owner": "metier@sncf.fr"}],
                    keys=["project_id"])
    assert "project_owner" in svc.access("metier@sncf.fr", p.key).roles


TEAMS = [{"name": "Achats", "filiere": "Supply Chain", "status": "publie"},
         {"name": "Travaux", "filiere": "PTE", "status": "publie"},
         {"name": "Socle", "filiere": None, "status": "publie"}]


def test_context_changes_with_workspace_and_never_leaks(svc):
    p = svc.create_project("dev@sncf.fr", "supply_chain", "Jumeau Argenteuil")
    c = svc.context("dev@sncf.fr", p.key, TEAMS)
    assert c["workspace"]["chemin"] == "SNCF Réseau > Supply Chain > Jumeau Argenteuil"
    assert [e["nom"] for e in c["equipes"]] == ["Achats", "Socle"]
    adm = svc.context("admin@sncf.fr", "domain:pte", TEAMS)
    assert [e["nom"] for e in adm["equipes"]] == ["Travaux", "Socle"]
    assert [e["nom"] for e in svc.context("admin@sncf.fr", "enterprise:sncf_reseau", TEAMS)["equipes"]] == \
        ["Achats", "Travaux", "Socle"]
    # Workspace inaccessible demandé : repli sur un Workspace accessible, rien de PTE n'est servi
    leak = svc.context("dev@sncf.fr", "domain:pte", TEAMS)
    assert leak["workspace"]["id"] == "supply_chain" and "Travaux" not in str(leak)
    assert svc.context("inconnu@sncf.fr", "domain:pte", TEAMS)["workspace"] is None
    assert {o["cle"] for o in c["autres_workspaces"]} == {"domain:supply_chain"}


def test_profile_and_navigation_hide_technical_pages(svc):
    assert WS.WorkspaceService.profile(svc.accesses("dev@sncf.fr")) == "technique"
    assert WS.WorkspaceService.profile(svc.accesses("metier@sncf.fr"), "metier") == "metier"
    assert WS.WorkspaceService.profile(svc.accesses("metier@sncf.fr")) == "technique"   # défaut conservateur
    files = lambda prof: {f for v in build_pages(lambda f, t, i, d: f, prof).values() for f in v}  # noqa: E731
    assert WS.TECHNICAL_PAGES <= files("technique") and not (WS.TECHNICAL_PAGES & files("metier"))
    assert len(files("technique")) == 31 and len(files("metier")) == 31 - len(WS.TECHNICAL_PAGES)   # V1.1 I5a + I5b : + 4 pages Factory


def test_task_context_shares_results_without_echo():
    tc = TaskContext(workspace="SNCF Réseau > Supply Chain", goal="Analyser les retards")
    assert tc.wrap("Q1", "a").startswith("Contexte de tâche partagé") and "Question : Q1" in tc.wrap("Q1", "a")
    tc.add("a", "Retards concentrés sur 3 fournisseurs. " * 50)
    w = tc.wrap("Q2", "b")
    assert "Résultat déjà obtenu de a" in w and len(tc.notes[0][1]) <= 601
    assert "Résultat déjà obtenu de a" not in tc.render("a")
    for i in range(10):
        tc.add(f"x{i}", "r")
    assert len(tc.notes) == 6 and len(tc.render()) <= 2400
    assert TaskContext().wrap("Q") == "Q"


def test_orchestrator_and_ui_wiring():
    o = (ROOT / "backend/orchestrator.py").read_text(encoding="utf-8")
    assert "task_context=None" in o and "tc.wrap(question, agent)" in o and "self.task_context.add(" in o
    s = (ROOT / "ui/state.py").read_text(encoding="utf-8")
    assert "task_context=TaskContext(" in s and "def workspace_context" in s and "def user_profile" in s
    h = (ROOT / "views/hakim.py").read_text(encoding="utf-8")
    assert "workspace_actif" in h and "changement_de_workspace" in h
    assert "team_visible" in (ROOT / "views/equipes.py").read_text(encoding="utf-8")
    assert "create_project" in (ROOT / "ui/layout.py").read_text(encoding="utf-8")
    assert '"project"' in (ROOT / "backend/policy_engine.py").read_text(encoding="utf-8")


def test_header_uses_only_streamlit_apis_available_on_the_app():
    src = (ROOT / "ui/layout.py").read_text(encoding="utf-8")
    assert "popover(" in src and "icon=" not in src     # popover(icon=) refusé par la version de l'App
