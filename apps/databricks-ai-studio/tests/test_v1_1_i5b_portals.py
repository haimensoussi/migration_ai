"""V1.1 I5b (L12, L15, S51) — Factory Portal (création, supervision, validation inline, organisation, démos),
Business Portal, découverte aux droits de l'utilisateur."""
from pathlib import Path

import pytest

from backend import transformation as T
from backend.eia_factory import OrgRegistry
from backend.factory import demos as D
from backend.factory import portal_ops as PO
from backend.factory.discovery import user_discovery
from backend.factory.service import build_service

ROOT = Path(__file__).resolve().parents[1]
A, B, ADMIN = "alice@sncf.fr", "bob@sncf.fr", "admin@sncf.fr"
SRC = "dataops_dev.ai_studio.data_sales_orders\ndataops_dev.ai_studio.data_products"


def discover(tables):
    cols = [{"nom": "id", "type": "string"}, {"nom": "created_at", "type": "date"}, {"nom": "status", "type": "string"}]
    disc = {"tables": [{"table": t, "lignes": 10, "colonnes": cols} for t in tables], "liens_probables": []}
    return disc, [{"id": "nb_" + t.split(".")[-1], "table": t, "previsible": True} for t in tables]


def created(svc=None, user=A):
    svc = svc or build_service()
    p = PO.propose_create(svc, user, set(), "Finance Test", "Finance", "Suivre le CA", SRC)
    PO.decide(svc, p.proposal_id, user, set(), True)
    return svc, svc.find("Finance Test")


# -- découverte ---------------------------------------------------------------------------------------------------
def test_user_discovery_groups_by_schema_and_flags_unreadable(monkeypatch):
    calls = []

    def fake(list_tables, sql, cat, sch, prefix=None, tables=None):
        calls.append((cat, sch, tuple(tables), prefix))
        return {"tables": [{"table": f"{cat}.{sch}.{t}", "lignes": 1, "colonnes": []} for t in tables if t != "absente"],
                "liens_probables": [{"de": "x"}], "constats": [], "selection": {"catalogue": cat}}
    monkeypatch.setattr(T, "discover", fake)
    d = user_discovery(lambda c, s: [], object())(["c1.s1.a", "c1.s1.absente", "c2.s2.b"])
    assert calls == [("c1", "s1", ("a", "absente"), None), ("c2", "s2", ("b",), None)]
    assert [t["table"] for t in d["tables"] if "erreur" in t] == ["c1.s1.absente"]
    assert len(d["liens_probables"]) == 2
    with pytest.raises(ValueError, match="Source invalide"):
        user_discovery(lambda c, s: [], object())(["pas_une_table"])


# -- S44-S46 ------------------------------------------------------------------------------------------------------
def test_create_from_form_then_inline_validation():
    svc = build_service()
    with pytest.raises(PO.PortalError, match="obligatoires"):
        PO.propose_create(svc, A, set(), "", "Finance", "", "")
    p = PO.propose_create(svc, A, set(), "Finance Test", "Finance", "Suivre le CA; Marges", SRC)
    assert p.params["objectives"] == ["Suivre le CA", "Marges"] and len(p.params["sources"]) == 2
    [row] = PO.supervision(svc, "proposee")
    assert row["workflow"] == "WF-CREATE" and row["workspace"] == "Finance Test" and row["propose_par"] == A
    assert svc.find("Finance Test") is None                                   # rien avant validation humaine
    run = PO.decide(svc, p.proposal_id, A, set(), True)
    assert run.status == "reussi" and svc.find("Finance Test").owner == A
    assert PO.supervision(svc, "proposee") == [] and PO.supervision(svc, "executee")[0]["proposition"] == p.proposal_id
    [r] = PO.runs(svc)
    assert r["code"] == "create" and r["statut"] == "reussi" and r["workspace"] == "Finance Test" and r["etapes"]


def test_decision_rights_and_motivated_refusal():
    svc, m = created()
    p = svc.workflows.propose("archive", A, set(), m.workspace_id)
    assert not PO.can_decide(svc, p.proposal_id, B, set())
    with pytest.raises(PO.PortalError, match="réservée"):
        PO.decide(svc, p.proposal_id, B, set(), True)
    assert PO.can_decide(svc, p.proposal_id, ADMIN, PO.roles(True))
    with pytest.raises(PO.PortalError, match="Motif"):
        PO.decide(svc, p.proposal_id, A, set(), False, "  ")
    PO.decide(svc, p.proposal_id, A, set(), False, "Archivage prématuré")
    [row] = PO.supervision(svc, "refusee")
    assert row["motif"] == "Archivage prématuré" and svc.find("Finance Test").status == "actif"
    assert not PO.can_decide(svc, p.proposal_id, A, set())                    # déjà décidée
    with pytest.raises(PO.PortalError, match="inconnue"):
        PO.decide(svc, "inexistante", A, set(), True)


# -- S51-S53 organisation -----------------------------------------------------------------------------------------
def test_generate_then_link_organisation_by_owner_only():
    svc, m = created()
    reg = OrgRegistry()
    org = PO.generate_org(svc, m.workspace_id, discover)
    assert org["concepteur"] == "AG10" and org["statut"] == "a_valider" and set(org["eia"]["objets"]) == set(m.sources)
    assert svc.engine.get(m.workspace_id).org_ref == ""                       # génération sans effet
    with pytest.raises(PO.PortalError, match="propriétaire"):
        PO.link_org(svc, reg, m.workspace_id, org, B, set())
    PO.link_org(svc, reg, m.workspace_id, org, A, set())
    assert svc.engine.get(m.workspace_id).org_ref == org["org_id"] and org["org_id"] in reg.orgs


def test_generate_org_requires_sources():
    svc = build_service()
    p = PO.propose_create(svc, A, set(), "Vide", "Test", "o", "")
    PO.decide(svc, p.proposal_id, A, set(), True)
    with pytest.raises(PO.PortalError, match="Aucune source"):
        PO.generate_org(svc, svc.find("Vide").workspace_id, discover)


# -- démonstrations -----------------------------------------------------------------------------------------------
def test_generate_four_demos_and_rerun_is_idempotent():
    svc, reg = build_service(), OrgRegistry()
    res = PO.generate_demos(svc, reg, discover, A)
    assert [r["statut"] for r in res] == ["reussi"] * 4 and all(r["agents"] > 0 for r in res)
    assert {w["nom"] for w in svc.workspaces()} == {D.load(k)["nom"] for k in D.DEMOS}
    revs = {w["workspace_id"]: w["revision"] for w in svc.workspaces()}
    assert [r["statut"] for r in PO.generate_demos(svc, reg, discover, A)] == ["reussi"] * 4
    assert {w["workspace_id"]: w["revision"] for w in svc.workspaces()} == revs


def test_demo_errors_are_reported_without_stopping_the_others():
    def partial(tables):
        disc, cands = discover(tables)
        if any("eia_people" in t for t in tables):                            # HR : aucune table lisible
            disc["tables"] = [{"table": t, "erreur": "droits insuffisants"} for t in tables]
        elif any("data_products" in t for t in tables):                       # Finance : une table illisible
            disc["tables"][-1] = {"table": tables[-1], "erreur": "droits insuffisants"}
        return disc, [c for c in cands if any(c["table"] == t["table"] and "erreur" not in t for t in disc["tables"])]
    res = {r["demo"]: r for r in PO.generate_demos(build_service(), OrgRegistry(), partial, A)}
    assert res["hr"]["statut"] == "echec" and "droits insuffisants" in res["hr"]["detail"]
    assert res["finance"]["statut"] == "reussi" and "Tables non lues" in res["finance"]["detail"]
    assert res["project"]["statut"] == res["sncf_network"]["statut"] == "reussi"


# -- L15 Business Portal ------------------------------------------------------------------------------------------
def test_business_portal_kpis_alerts_agents():
    svc, m = created()
    bare = PO.business_portal(svc, m.workspace_id, None)
    assert bare["kpis"] == [] and bare["agents"] == [] and any(a["niveau"] == "info" for a in bare["alertes"])
    reg = OrgRegistry()
    org = PO.generate_org(svc, m.workspace_id, discover)
    PO.link_org(svc, reg, m.workspace_id, org, A, set())
    svc.workflows.propose("archive", A, set(), m.workspace_id)
    bp = PO.business_portal(svc, m.workspace_id, org)
    assert bp["objectifs"] == ["Suivre le CA"] and bp["kpis"] and all(k["agents"] for k in bp["kpis"])
    assert len(bp["agents"]) == len(org["eia"]["agents"]) and all(a["statut"].startswith("à construire") for a in bp["agents"])
    assert any("WF-ARCHIVE en attente" in a["message"] for a in bp["alertes"])


# -- pages --------------------------------------------------------------------------------------------------------
def test_pages_compile_and_are_registered():
    from ui import navigation as N
    files = {f for _, items in N.SPACES for f, _, _ in items}
    for page in ("views/factory_portal.py", "views/business_portal.py"):
        compile((ROOT / page).read_text(encoding="utf-8"), page, "exec")
        assert page in files


@pytest.fixture
def pages(monkeypatch):
    pytest.importorskip("streamlit.testing.v1")
    from types import SimpleNamespace

    from ui import state
    svc, reg = build_service(), OrgRegistry()
    PO.generate_demos(svc, reg, discover, A)
    monkeypatch.setattr(state, "factory_service", lambda: svc)
    monkeypatch.setattr(state, "org_registry", lambda: reg)
    monkeypatch.setattr(state, "current_user", lambda: SimpleNamespace(email=A))
    monkeypatch.setattr(state, "team_repository", lambda: SimpleNamespace(is_admin=lambda e: False))
    monkeypatch.chdir(ROOT)
    return svc, reg


def test_factory_portal_page_tabs(pages):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "views/factory_portal.py"), default_timeout=30)
    at.run()
    assert not at.exception
    assert [t.label for t in at.tabs] == ["Créer", "Supervision et validation", "Organisation (EIA Factory)",
                                          "Démonstrations"]


def test_business_portal_page(pages):
    from streamlit.testing.v1 import AppTest
    at = AppTest.from_file(str(ROOT / "views/business_portal.py"), default_timeout=30)
    at.run()
    assert not at.exception and any("Agents du Workspace" in s.value for s in at.subheader)
