"""V1.1 I5c (L18, S63-S65) — sauvegarde des organisations (eia_architectures), registre des KPI, cockpits."""
import datetime as dt
from pathlib import Path

import pytest

from backend import eia_factory as EF
from backend.eia import store as es
from backend.factory import cockpits as CK
from backend.factory import demos as D
from backend.factory import org_store as OS
from backend.factory import portal_ops as PO
from backend.factory.kpi_registry import KpiRegistry
from backend.factory.service import build_service
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase

ROOT = Path(__file__).resolve().parents[1]
A = "alice@sncf.fr"
TODAY = dt.date(2026, 12, 3)
SRC = "dataops_dev.ai_studio.data_sales_orders\ndataops_dev.ai_studio.data_products"


def table(t):
    return f"dataops_dev.ai_studio.{t}"


def discover(tables):
    """Découverte avec un axe temporel et une mesure : AG10 en déduit des KPI candidats calculables."""
    cols = [{"nom": "order_id", "type": "string", "remplissage_pct": 100, "cle_candidate": True},
            {"nom": "order_date", "type": "date", "remplissage_pct": 100, "min": "2024-01-05", "max": "2026-11-28"},
            {"nom": "amount", "type": "double", "remplissage_pct": 100, "min": "1", "max": "900"}]
    return {"tables": [{"table": t, "lignes": 100, "colonnes": cols} for t in tables], "liens_probables": []}


def workspace(svc=None):
    svc = svc or build_service()
    p = PO.propose_create(svc, A, set(), "Finance Test", "Finance", "Suivre le CA", SRC)
    PO.decide(svc, p.proposal_id, A, set(), True)
    return svc, svc.find("Finance Test")


def persistent(store=None):
    return OS.PersistentOrgRegistry(es.EiaRepository(store if store is not None else es.MemoryEiaStore()))


# -- organisation : KPI calculables, empreinte inchangée -----------------------------------------------------------
def test_org_carries_kpi_candidates_outside_fingerprint():
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    assert org["kpi_candidats"] and all(k["sql"] and k["alias"] and k["table"] for k in org["kpi_candidats"])
    body = {k: org[k] for k in ("workspace_id", "objectifs", "mesh", "eia")}
    assert org["org_id"] == f"org:{m.workspace_id}@{EF._fingerprint(body)}"


# -- sauvegarde des organisations ---------------------------------------------------------------------------------
def test_linked_org_is_saved_and_reloaded_after_restart():
    store = es.MemoryEiaStore()
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    PO.link_org(svc, persistent(store), m.workspace_id, org, A, set())
    [row] = store.data["eia_architectures"]
    assert (row["arch_id"], row["plan_id"], row["status"], row["decided_by"]) == (org["org_id"], m.workspace_id,
                                                                                 "eia_valide", A)
    assert [e["event_type"] for e in store.data["eia_events"]] == ["eia_valide"]
    again = persistent(store).find(svc.engine.get(m.workspace_id).org_ref)        # nouveau processus
    assert again["mesh"] == org["mesh"] and again["eia"] == org["eia"]
    assert again["kpi_candidats"] == org["kpi_candidats"] and again["concepteur"] == "AG10"
    assert again["statut"] == "validee" and again["valide_par"] == A
    PO.link_org(svc, persistent(store), m.workspace_id, org, A, set())             # idempotent
    assert len(store.data["eia_architectures"]) == 1


def test_v1_architectures_are_never_read_as_factory_orgs_and_agents_cannot_save():
    store = es.MemoryEiaStore()
    repo = es.EiaRepository(store)
    aid = repo.save_architecture("plan_x", "Plan V1", {"domaines": []}, A)
    reg = OS.PersistentOrgRegistry(repo)
    assert reg.find(aid) is None and reg.find("") is None and not reg.known("org:inconnue")
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    with pytest.raises(EF.OrgError, match="utilisateur identifié"):
        reg.put(org, "agent:hakim")


def test_compliance_rollback_retires_the_saved_org(monkeypatch):
    store = es.MemoryEiaStore()
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    real = EF.V.report
    monkeypatch.setattr(EF.V, "report", lambda e, w: {"conforme": False, "anomalies": [{"code": "VC99"}]})
    with pytest.raises(EF.OrgError, match="VC99"):
        PO.link_org(svc, persistent(store), m.workspace_id, org, A, set())
    assert svc.engine.get(m.workspace_id).org_ref == "" and store.data["eia_architectures"][0]["status"] == "retiree"
    assert persistent(store).find(org["org_id"]) is None
    monkeypatch.setattr(EF.V, "report", real)
    PO.link_org(svc, persistent(store), m.workspace_id, org, A, set())             # reprise après correction
    assert store.data["eia_architectures"][0]["status"] == "eia_valide" and len(store.data["eia_architectures"]) == 1


def test_sql_store_round_trip_on_eia_schema():
    """Mêmes requêtes SQL que l'App (SqlEiaStore) sur le DDL réel eia_schema.sql."""
    db = MemoryDatabase()
    assert db.load_script((ROOT / "database/eia_schema.sql").read_text(encoding="utf-8")) == []
    db.grant("app", table("eia_architectures"), table("eia_events"))
    store = es.SqlEiaStore(InMemoryDataProvider(db, "app"), table)
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    PO.link_org(svc, persistent(store), m.workspace_id, org, A, set())
    again = persistent(store).find(org["org_id"])
    assert again["eia"] == org["eia"] and again["kpi_candidats"] == org["kpi_candidats"]


# -- S64 registre des KPI -----------------------------------------------------------------------------------------
@pytest.fixture
def kpi_db():
    db = MemoryDatabase()
    assert db.load_script((ROOT / "database/workspace_factory_schema.sql").read_text(encoding="utf-8")) == []
    db.grant("app", table("wf_kpi_registry"))
    return db


def test_kpi_registry_registers_candidates_and_keeps_decided_status(kpi_db):
    data = InMemoryDataProvider(kpi_db, "app")
    kr = KpiRegistry(data, table)
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    PO.link_org(svc, persistent(), m.workspace_id, org, A, set())
    assert PO.register_kpis(kr, m.workspace_id, org, A) == ""
    rows = kr.list(m.workspace_id)
    assert len(rows) == len(org["kpi_candidats"]) and {r["status"] for r in rows} == {"a_valider"}
    data.execute(f"UPDATE {table('wf_kpi_registry')} SET status = 'valide' WHERE kpi_id = :k", {"k": rows[0]["kpi_id"]})
    PO.register_kpis(kr, m.workspace_id, org, A)                                  # nouvelle liaison
    after = {r["kpi_id"]: r["status"] for r in kr.list(m.workspace_id)}
    assert after[rows[0]["kpi_id"]] == "valide" and len(after) == len(rows)


def test_kpi_registry_failure_never_undoes_the_link():
    class Broken:
        def register(self, *a):
            raise RuntimeError("table absente")
    assert "table absente" in PO.register_kpis(Broken(), "ws", {"org_id": "o"}, A)
    assert PO.register_kpis(None, "ws", {"org_id": "o"}, A) == ""


# -- S63 Business Cockpit -----------------------------------------------------------------------------------------
class FakeSql:
    def __init__(self, fail_on=""):
        self.queries, self.fail_on = [], fail_on

    def query(self, q, params=None, row_limit=None):
        self.queries.append(q)
        if self.fail_on and self.fail_on in q:
            raise RuntimeError("PERMISSION_DENIED")
        months = [f"{y}-{mo:02d}" for y in (2025, 2026) for mo in range(1, 13)]
        return {"rows": [{"period": p, "value": str(100 + i)} for i, p in enumerate(months)]}


def linked():
    svc, m = workspace()
    org = PO.generate_org(svc, m.workspace_id, discover)
    reg = persistent()
    PO.link_org(svc, reg, m.workspace_id, org, A, set())
    return svc, reg, svc.engine.get(m.workspace_id), org


def test_business_cockpit_computes_v1_cards_without_thresholds():
    svc, reg, m, org = linked()
    sql = FakeSql()
    res = CK.business_cockpit(m, org, sql, TODAY)
    assert res["kpis"] and res["info"] == "" and res["seuils"] == CK.NO_THRESHOLD
    c = res["kpis"][0]
    assert c["periode"] == "2026-11" and c["valeur"] == 122.0                    # mois en cours (2026-12) exclu
    assert c["variation_mensuelle_pct"] == round(100 * 1 / 121, 2) and c["tendance"] == "hausse"
    assert c["statut"] == "à valider" and c["alertes"] == [] and len(c["serie"]) == 23
    assert all("{" not in q and "`dataops_dev`.`ai_studio`." in q for q in sql.queries)


def test_business_cockpit_isolates_unreadable_kpis_and_handles_missing_org():
    svc, reg, m, org = linked()
    res = CK.business_cockpit(m, org, FakeSql(fail_on="data_products"), TODAY)
    bad = [c for c in res["kpis"] if c["erreurs"]]
    assert bad and all(c["table"].endswith("data_products") for c in bad) and res["en_erreur"] == len(bad)
    assert any(not c["erreurs"] for c in res["kpis"])
    assert "non liée" in CK.business_cockpit(m, None, FakeSql(), TODAY)["info"]
    old = {k: v for k, v in org.items() if k != "kpi_candidats"}                  # organisation liée avant I5c
    assert "régénérez" in CK.business_cockpit(m, old, FakeSql(), TODAY)["info"]


def test_kpi_selection_spreads_tables_and_rejects_unsafe_names():
    cands = [{"id": f"{t}{i}", "table": t} for t in ("a", "b") for i in range(5)]
    assert [k["id"] for k in CK.select(cands, 4)] == ["a0", "b0", "a1", "b1"]
    assert len(CK.select(cands, 50)) == 10
    for bad in ("cat.sch.t; DROP TABLE x", "cat.sch", "`a`.b.c"):
        with pytest.raises(ValueError):
            CK.quote(bad)


# -- S65 Enterprise Cockpit, démonstrations -----------------------------------------------------------------------
def test_enterprise_cockpit_after_demos_with_kpi_registry(kpi_db):
    svc, reg = build_service(), persistent()
    kr = KpiRegistry(InMemoryDataProvider(kpi_db, "app"), table)
    res = PO.generate_demos(svc, reg, discover, A, kpis=kr)
    assert [r["statut"] for r in res] == ["reussi"] * 4 and all(r["kpi"] > 0 and r["detail"] == "" for r in res)
    ent = CK.enterprise_cockpit(svc, reg)
    tot = dict(ent["totaux"])
    assert tot["Workspaces actifs"] == 4 and tot["Organisations liées"] == 4 and tot["Workspaces conformes"] == "4/4"
    assert tot["KPI candidats"] == sum(r["kpi"] for r in res) == sum(len(kr.list(w["workspace_id"]))
                                                                      for w in svc.workspaces())
    assert {w["Workspace"] for w in ent["workspaces"]} == {D.load(k)["nom"] for k in D.DEMOS}
    assert "V3" in ent["growth_strategy"]
    fresh = persistent(reg.repo.s)                                                 # redémarrage : tout est relu
    assert dict(CK.enterprise_cockpit(svc, fresh)["totaux"])["Organisations liées"] == 4


# -- page -----------------------------------------------------------------------------------------------------------
def test_cockpit_page_compiles_and_is_registered():
    from backend.factory import portal_model as PM
    from ui import navigation as N
    files = {f for _, items in N.SPACES for f, _, _ in items}
    compile((ROOT / "views/factory_cockpit.py").read_text(encoding="utf-8"), "factory_cockpit", "exec")
    assert "views/factory_cockpit.py" in files and len(PM.SERVICES) == 13
    assert all(page in files for _, page, _ in PM.SERVICES)
