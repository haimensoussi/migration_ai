"""WS01 Workspace Integration : rattachement générique des plans et 4 dimensions BUILD | WORK | MANAGE | GROW."""
import json

from backend.factory import workspace_dimensions as WD
from backend.transformation import MemoryTransformationStore, TransformationService

SRC = ["c.s.t_orders", "c.s.t_customers", "c.s.t_products"]


def _plan(pid, tables, owner="a@x", **extra):
    ctx = {"_perimetre": {"catalogue": "c", "schema": "s", "tables": tables}, **extra}
    return {"plan_id": pid, "name": pid, "owner": owner, "status": "en_cours", "context": json.dumps(ctx)}


def _spec(statut="brouillon", objectifs=()):
    return {"spec": {"spec_version": "2.0", "version": 1, "statut": statut, "objectifs": list(objectifs),
                     "employes": [{"id": "m", "fiche_poste": {"role": "AI Manager"}}, {"id": "e1"}, {"id": "e2"}],
                     "equipes": [{}], "missions": [{}, {}], "livrables": [{}]}, "preparation": None, "historique": []}


def test_plans_linked_by_shared_sources_or_explicit_designation_only():
    plans = [_plan("P1", ["t_orders", "t_customers", "t_other", "t_x"]), _plan("P2", ["t_hr"]),
             _plan("P3", ["t_hr"], workspace_id="W"), {"plan_id": "P4", "name": "sans contexte", "context": None}]
    out = WD.link_plans("W", SRC, plans)
    assert [p["plan_id"] for p in out] == ["P3", "P1"]                      # explicite d'abord, aucun plan sans lien
    assert out[1]["sources_communes"] == ["c.s.t_customers", "c.s.t_orders"] and out[1]["recouvrement_pct"] == 50


def test_service_plan_contexts_keeps_visibility_rule():
    st = MemoryTransformationStore()
    for p in (_plan("P1", ["t_orders"]), _plan("P2", ["t_orders"], owner="b@x")):
        st.insert_plan({**p, "updated_at": "2026-12-12"})
    svc = TransformationService(st)
    assert [p["plan_id"] for p in svc.plan_contexts("a@x", False)] == ["P1"]
    assert {p["plan_id"] for p in svc.plan_contexts("z@x", True)} == {"P1", "P2"}


def test_dimensions_states_follow_real_facts():
    ws = {"sources": SRC, "org_ref": None, "travaux": []}
    empty = WD.dimensions(ws, [])
    assert list(empty) == list(WD.DIMENSIONS) == ["BUILD", "WORK", "MANAGE", "GROW"]
    mods = {m["id"]: m for d in empty.values() for m in d["modules"]}
    assert mods["BUILD01"]["etat"] == "a_configurer" and mods["MANAGE03"]["etat"] == "a_configurer"
    assert "N4 fermé" in mods["MANAGE07"]["detail"] and "N5 désactivé" in mods["MANAGE07"]["detail"]

    linked = WD.link_plans("W", SRC, [_plan("P1", ["t_orders"])])
    linked[0]["workforce"] = WD.workforce_summary(_spec(objectifs=[{"id": "o", "origine": "deduit"}]))
    d = {m["id"]: m for v in WD.dimensions(ws, linked).values() for m in v["modules"]}
    assert d["BUILD01"]["route"] == "/transform/plans/P1/workforce" and d["BUILD03"]["detail"].startswith("1 équipe")
    assert d["MANAGE02"]["detail"].startswith("0 objectif")                 # un objectif déduit n'est pas saisi
    assert d["MANAGE03"]["etat"] == "partiel" and "WorkforceSpec active" in d["MANAGE03"]["detail"]

    ok = WD.workforce_summary(_spec("active", [{"id": "o", "origine": "saisi", "statut": "valide"}]))
    linked[0]["workforce"] = ok
    d = {m["id"]: m for v in WD.dimensions(ws, linked, n4_configure=True).values() for m in v["modules"]}
    assert d["MANAGE03"]["etat"] == "disponible" and "préautorisé" in d["MANAGE07"]["detail"]
    assert ok["managers"] == 1 and ok["objectifs_valides"] == 1


def test_no_domain_specific_wording_in_generic_module():
    src = open(WD.__file__, encoding="utf-8").read().lower()
    assert not any(w in src for w in ("sales", "ventes", "chiffre d'affaires", "ca_ht"))
