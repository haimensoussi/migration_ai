"""C03 Workspace autonome (plan technique invisible, isolation, multi-schémas), C05 AG03 spécialisé, C06 livrables."""
import datetime as dt
import importlib.util
import json
import pathlib
from types import SimpleNamespace

import pytest

from backend.eia import mesh_architect as ma
from backend.eia import strategy_growth as SG
from backend.eia import workforce_routing as wr
from backend.eia import workforce_spec as ws
from backend.factory import workspace_dimensions as WD
from backend.factory import workspace_factory as WF
from backend.transformation import MemoryTransformationStore, TransformationService
from tools.catalog import BUILTIN_TOOLS

_spec = importlib.util.spec_from_file_location("t_mesh_c03", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t_mesh)
SRC = ("cat.sales.data_sales_orders", "cat.sales.data_sales_customers", "cat.ref.dim_region")


def _ws(wid="ws_a", name="Sales (recette)", sources=SRC):
    return SimpleNamespace(workspace_id=wid, name=name, domain="Ventes", objectives=("Croissance",), sources=sources)


def _svc():
    return TransformationService(MemoryTransformationStore())


# --- C03 : domaine, connexion, plan technique -----------------------------------------------------------------------
def test_sources_grouped_by_schema_and_validated():
    g = WF.group_sources(list(SRC) + ["CAT.SALES.DATA_SALES_ORDERS"])          # doublon (casse) ignoré
    assert g == {("cat", "sales"): ["data_sales_orders", "data_sales_customers"], ("cat", "ref"): ["dim_region"]}
    for bad in ([], ["cat.sales"], ["cat.sales.t;drop"], [f"c.s.t{i}" for i in range(WF.MAX_TABLES + 1)]):
        with pytest.raises(WF.FactoryError):
            WF.group_sources(bad)


def test_v1_discovery_only_through_unity_catalog():
    other = SimpleNamespace(connection_id="sf1", name="Salesforce", technology="salesforce", status="active")
    cs = WF.connections([other])
    assert [c["decouverte"] for c in cs] == [True, False] and "v1" in cs[1]["detail"]
    assert WF.check_connection("", [other])["id"] == WF.DEFAULT_CONNECTION
    with pytest.raises(WF.FactoryError):
        WF.check_connection("sf1", [other])


def test_each_workspace_gets_its_own_technical_plan_never_an_existing_one():
    svc = _svc()
    mvp = svc.create("MVP Sales Analytics", "a@x")                            # plan existant : mêmes tables
    svc.set_perimeter(mvp["plan_id"], "a@x", "cat", "sales", ["data_sales_orders", "data_sales_customers"])
    p1, created = WF.ensure_plan(svc, _ws(), "a@x", svc.plan_contexts("a@x", False))
    assert created and p1["plan_id"] != mvp["plan_id"]
    ctx = p1["context"]
    assert ctx["workspace_id"] == "ws_a" and ctx[WF.TECH_KEY]["workspace_id"] == "ws_a" and ctx["secteur"] == "Ventes"
    again, created2 = WF.ensure_plan(svc, _ws(), "a@x", svc.plan_contexts("a@x", False))
    assert not created2 and again["plan_id"] == p1["plan_id"]                   # idempotent
    p2, _ = WF.ensure_plan(svc, _ws("ws_b", "Sales bis"), "a@x", svc.plan_contexts("a@x", False))
    assert len({mvp["plan_id"], p1["plan_id"], p2["plan_id"]}) == 3                # isolation par Workspace
    plans = svc.plan_contexts("a@x", False)
    assert WF.technical_plan(plans, "ws_a")["plan_id"] == p1["plan_id"]
    assert WF.technical_plan(plans, "ws_b")["plan_id"] == p2["plan_id"]
    assert WF.technical_plan(plans, "ws_c") is None
    # rattachement : seulement les plans désignés par le Workspace, jamais le plan MVP aux tables communes
    linked = WD.link_plans("ws_a", SRC, plans, explicit_only=True)
    assert [p["plan_id"] for p in linked] == [p1["plan_id"]]
    assert mvp["plan_id"] in [p["plan_id"] for p in WD.link_plans("ws_a", SRC, plans)]   # ancien comportement intact
    assert svc.get(mvp["plan_id"], "a@x", False)["context"].get("workspace_id") is None    # MVP non modifié


def test_technical_plan_requires_valid_domain_and_connection_before_writing():
    svc = _svc()
    with pytest.raises(WF.FactoryError):
        WF.ensure_plan(svc, _ws(sources=()), "a@x", [])
    assert svc.plan_contexts("a@x", True) == []                                  # aucune écriture


def test_multi_schema_discovery_one_run_per_schema_then_merged():
    svc = _svc()
    p, _ = WF.ensure_plan(svc, _ws(), "a@x", [])
    calls = []

    def run(cat, sch, tables):
        calls.append((cat, sch, tuple(tables)))
        return {"perimetre": f"{cat}.{sch}", "selection": tables, "tables": [{"table": f"{cat}.{sch}.{t}", "lignes": 5}
                                                                          for t in tables],
                "liens_probables": [{"de": "x", "vers": "y"}] if sch == "sales" else [], "constats": [],
                "donnees_sensibles": []}
    out = WF.discover(svc, p["plan_id"], "a@x", SRC, run)
    assert calls == [("cat", "sales", ("data_sales_orders", "data_sales_customers")), ("cat", "ref", ("dim_region",))]
    assert out == {"schemas": 2, "tables": 3, "tables_en_erreur": 0, "liens": 1, "constats": 0}
    got = svc.get(p["plan_id"], "a@x", False)
    assert len(got["discovery"]["tables"]) == 3 and "limite_fusion" in got["discovery"]
    assert [x["schema"] for x in got["context"]["_perimetres"]] == ["sales", "ref"]
    st = WF.state(got, None)
    # A1 (Universal Workspace) : étape « Périmètre des données » en tête (sources du plan technique)
    assert [e["statut"] for e in st["etapes"]] == ["fait", "fait", "a_faire", "a_faire", "a_faire"]
    assert st["prochaine_etape"] == "architecture"
    full = WF.state(got, {"arch_id": "a", "status": "deployee", "mesh": {}, "eia": {"agents": {"k": {}}}})
    assert st and all(e["statut"] == "fait" for e in full["etapes"]) and full["prochaine_etape"] is None


def test_other_user_cannot_use_a_workspace_technical_plan():
    svc = _svc()
    p, _ = WF.ensure_plan(svc, _ws(), "a@x", [])
    assert WF.technical_plan(svc.plan_contexts("b@x", False), "ws_a") is None    # règle de visibilité du Core
    with pytest.raises(Exception):
        WF.discover(svc, p["plan_id"], "b@x", SRC, lambda *a: {})


# --- C05 : AG03 = AI Strategy & Growth Manager --------------------------------------------------------------------
def _spec(mutualiser=("AG03",)):
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m, mutualiser=list(mutualiser))
    return ws.build(plan_id="p1", discovery=d, mesh=m, eia=a)


def test_ag03_specialised_with_seven_strategic_deliverables_and_valid_contract():
    s = _spec()
    sg = [e for e in s["employes"] if e.get("fonction") == ws.STRATEGY_FUNCTION]
    assert len(sg) == 1 and sg[0]["template"] == "AG03" and sg[0]["role_metier"] == ws.STRATEGY_TITLE
    assert sg[0]["fiche_poste"]["intitule"] == ws.STRATEGY_TITLE and len(sg[0]["responsabilites"]) == 12
    dels = [d for d in s["livrables"] if d.get("fonction") == ws.STRATEGY_FUNCTION]
    assert [d["nom"] for d in dels] == [x[1] for x in ws.STRATEGY_DELIVERABLES]
    assert all(d["preuve"] == "L0" and d["statut"] == "a_produire" for d in dels)    # rien n'est produit à la construction
    mis = {m["id"]: m for m in s["missions"]}
    assert all(mis[d["mission"]]["autonomie"] in ("N0", "N1") for d in dels)       # propositions, aucune exécution
    tpl = {e["id"]: e["template"] for e in s["employes"]}
    assert {"AG01", "AG02"} <= {tpl[k] for k in sg[0]["collaboration"]}
    assert ws.validate(s) == []                                                  # contrat V2 conforme
    assert not [e for e in ws.validate(s, {t.tool_id for t in BUILTIN_TOOLS}) if "sg-" in e]
    # routage minimal inchangé pour une demande d'analyse simple
    assert wr.route("Quel est le CA du mois ?", s)["mode"] == "direct"


def test_new_fingerprint_rebuilds_previous_specs_once():
    s = _spec()
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m, mutualiser=["AG03"])
    again = ws.build(plan_id="p1", discovery=d, mesh=m, eia=a, previous=s)
    assert again["reutilisee"] and again["version"] == s["version"]
    old = {**s, "fingerprint": "ancienne"}
    assert ws.build(plan_id="p1", discovery=d, mesh=m, eia=a, previous=old)["version"] == s["version"] + 1


# --- C06 : 7 livrables calculés -----------------------------------------------------------------------------------
def _series(n=30, start=(2024, 1), base=100.0, step=2.0):
    y, mth = start
    out = {}
    for i in range(n):
        out[f"{y:04d}-{mth:02d}"] = base + step * i + (10 if mth == 12 else 0)
        mth += 1
        if mth == 13:
            y, mth = y + 1, 1
    return out


KDEF = {"id": "total_orders_amount", "label": "Total amount - orders", "unit": "unité", "table": "cat.sales.orders",
        "formula": "Somme", "sql": "SELECT date_format(`d`, 'yyyy-MM') AS period, SUM(`amount`) AS value FROM {orders} "
                                   "WHERE `d` IS NOT NULL GROUP BY date_format(`d`, 'yyyy-MM') ORDER BY period"}


def test_segment_sql_and_columns_are_derived_generically():
    seg = SG.segment_kpi(KDEF, "region")
    assert "CAST(`region` AS STRING) AS dimension" in seg["sql"] and seg["sql"].endswith(", `region` ORDER BY period")
    assert SG.segment_kpi({**KDEF, "sql": "SELECT 1"}, "region") is None
    disc = {"tables": [{"table": "t", "colonnes": [
        {"nom": "region", "type": "string", "valeurs_distinctes": 5, "remplissage_pct": 100},
        {"nom": "client_id", "type": "string", "valeurs_distinctes": 9, "remplissage_pct": 100},
        {"nom": "email", "type": "string", "valeurs_distinctes": 5, "remplissage_pct": 100},
        {"nom": "libre", "type": "string", "valeurs_distinctes": 900, "remplissage_pct": 100}]}],
        "donnees_sensibles": [{"table": "t", "colonne": "email"}]}
    assert SG.segment_columns(disc, "t") == ["region"]
    assert SG.pick_kpi([{"id": "nb_x", "previsible": True, "historique_mois": 40},
                        {"id": "total_x", "previsible": True, "historique_mois": 30}])["id"] == "total_x"


def test_seven_deliverables_computed_with_explicit_nature():
    series = _series()
    segs = {"region": {"Nord": {p: v * 0.6 for p, v in series.items()},
                       "Sud": {p: (v * 0.4 if p < "2025-01" else v * 0.2) for p, v in series.items()}}}
    pack = SG.compose(_spec(), KDEF, series, segs, horizon=6, today=dt.date(2026, 12, 12))
    by = {x["cle"]: x for x in pack["livrables"]}
    assert list(by) == [x[0] for x in ws.STRATEGY_DELIVERABLES]
    assert {x["nature"] for x in pack["livrables"]} == {"calcule", "simulation", "recommandation"}
    assert all(x["statut"] == "calcule" and x["preuve"] in ("L1", "L2") for x in pack["livrables"])
    a = by["business_assessment"]["contenu"]
    last12 = sorted(series)[-12:]
    assert a["fenetre"]["actuel"] == round(sum(series[p] for p in last12), 2)        # recalcul indépendant
    opp = by["growth_opportunities"]["contenu"]
    assert opp["segments_en_recul"][0]["segment"] == "Sud" and opp["segments_en_progression"][0]["segment"] == "Nord"
    fc = by["business_forecast"]["contenu"]
    assert len(fc["points"]) == 6 and "erreur_test_pct" in fc
    sc = by["strategic_scenarios"]["contenu"]
    assert sc["scenarios"][0]["nom"] == "Tendance actuelle" and len(sc["scenarios"]) >= 2
    assert all(h["origine"] == "deduit" for x in sc["scenarios"][1:] for h in x["hypotheses"])
    st = by["growth_strategy"]["contenu"]
    assert st["axes"][0]["axe"].startswith("Reconquérir") and st["objectif_propose"]["statut"] == "a_valider"
    plan = by["business_development_plan"]["contenu"]
    assert plan["actions"] and all(x["statut"] == "a_decider" and x["niveau"] == "N3" for x in plan["actions"])
    imp = by["business_impact_assessment"]["contenu"]
    assert imp["impact_observe"] is None and imp["impact_simule"]["nature"] == "simulation"
    assert pack["manager"] and pack["manager"] == next(e["id"] for e in _spec()["employes"]
                                                       if e.get("fonction") == ws.STRATEGY_FUNCTION)
    json.dumps(pack)                                                                 # sérialisable pour l'API


def test_short_history_is_reported_not_invented():
    with pytest.raises(SG.StrategyError):
        SG.compose(None, KDEF, {"2026-01": 1.0})
    pack = SG.compose(None, KDEF, _series(n=4), {}, horizon=3)
    fc = next(x for x in pack["livrables"] if x["cle"] == "business_forecast")
    assert fc["statut"] in ("calcule", "non_calculable")
    if fc["statut"] == "non_calculable":
        assert fc["preuve"] == "L0" and "erreur" in fc["contenu"]
    assert next(x for x in pack["livrables"] if x["cle"] == "growth_opportunities")["contenu"]["raison"]
