"""MIG04 : objectifs mesurables (réel / projection / cible séparés, aucune cible inventée), décomposition en
missions sans employé codé en dur, livrables versionnés, validés et traçables."""
import datetime as dt
import importlib.util
import pathlib

import pytest

from backend.eia import deliverables as dl
from backend.eia import mesh_architect as ma
from backend.eia import objectives as ob
from backend.eia import workforce_spec as ws
from backend.eia import workforce_versions as wv
from backend.eia.kpi import month_add
from backend.runtime.artifacts import ArtifactStore
from tools.catalog import BUILTIN_TOOLS

KNOWN = {t.tool_id for t in BUILTIN_TOOLS}
_s = importlib.util.spec_from_file_location("t_mesh_mig4", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_s)
_s.loader.exec_module(t_mesh)
_l = importlib.util.spec_from_file_location("t_l02_mig4", pathlib.Path(__file__).with_name("test_l02_dynamic_skills.py"))
t_l02 = importlib.util.module_from_spec(_l)
_l.loader.exec_module(t_l02)

OBJ = {"description": "CA des commandes +15 %", "kpi_ref": "ca_ht", "variation_cible_pct": 15,
       "reference_debut": "2025-01", "reference_fin": "2025-12", "cible_debut": "2026-01", "cible_fin": "2026-12",
       "responsable": "direction@sncf.fr"}


def _series():
    s, p = {}, "2024-11"
    while p <= "2026-10":
        s[p] = 100.0 if p < "2026-01" else 105.0
        p = month_add(p, 1)
    return s


def _spec():
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    return ws.build(plan_id="p1", discovery=d, mesh=m, eia=ma.design_eia(m))


def test_target_is_never_invented():
    with pytest.raises(ob.ObjectiveError, match="jamais déduite"):
        ob.normalize({**OBJ, "variation_cible_pct": None})
    with pytest.raises(ob.ObjectiveError, match="référence"):
        ob.normalize({**OBJ, "reference_debut": ""})
    assert ob.normalize(OBJ)["origine"] == "saisi" and ob.normalize(OBJ)["statut"] == "a_valider"


def test_measure_separates_real_projection_and_target():
    fc = [{"periode": "2026-11", "valeur": 110.0}, {"periode": "2026-12", "valeur": 110.0}]
    m = ob.measure(OBJ, _series(), fc, last_complete="2026-10")
    assert m["reference"] == 1200 and m["cible"] == 1380
    assert m["reel"]["valeur"] == 1050 and len(m["reel"]["periodes"]) == 10
    assert m["projection"]["valeur"] == 1270 and m["ecart"] == -110 and m["statut"] == "en_retard"
    assert m["ecart_detecte"] and "pas un résultat acquis" in m["rappel"]
    assert ob.measure({**OBJ, "tolerance_pct": 10}, _series(), fc)["statut"] == "dans_la_tolerance"
    inc = ob.measure(OBJ, _series(), fc[:1])
    assert inc["statut"] == "projection_incomplete" and inc["ecart"] is None and not inc["ecart_detecte"]
    s = _series()
    del s["2025-06"]
    with pytest.raises(ob.ObjectiveError, match="incomplète"):
        ob.measure(OBJ, s, fc)


def test_decomposition_selects_employees_from_the_spec_and_chains_missions():
    spec = _spec()
    plan = ob.decompose(OBJ, spec)
    caps_in_spec = {c for e in spec["employes"] for c in e["capacites"]}
    assert {m["capacite"] for m in plan["missions"]} == {c for _, c, *_ in ob.CHAIN if c in caps_in_spec}
    assert {u["capacite"] for u in plan["non_couvert"]} == {c for _, c, *_ in ob.CHAIN if c not in caps_in_spec}
    by_id = {e["id"]: e for e in spec["employes"]}
    for m in plan["missions"]:
        assert m["capacite"] in by_id[m["employe"]]["capacites"] and m["objectif"] == plan["objectif"]["id"]
    assert plan["missions"][0]["declencheur"] == "objectif" and not plan["missions"][0]["dependances"]
    assert all(b["dependances"] == [a["id"]] for a, b in zip(plan["missions"], plan["missions"][1:]))
    assert len(plan["collaborateurs"]) >= 2                                      # mission collaborative
    ex = next((m for m in plan["missions"] if m["etape"] == "EXÉCUTER"), None)
    assert ex is None or (ex["autonomie"] == "N3" and "validation humaine" in ex["approbation"])


def test_applied_objective_gives_a_valid_versioned_spec():
    spec = _spec()
    plan = ob.decompose(OBJ, spec)
    s2 = ob.apply(spec, plan)
    assert ws.validate(s2, KNOWN) == [] and s2["version"] == spec["version"] + 1
    assert ob.apply(s2, ob.decompose(OBJ, s2))["missions"].count(plan["missions"][0]) <= 1   # réapplication propre
    s3 = ob.apply(s2, ob.decompose(OBJ, s2))
    assert len([m for m in s3["missions"] if m.get("objectif") == plan["objectif"]["id"]]) == len(plan["missions"])
    w = wv.activate(wv.stage(wv.stage(None, spec), s2), "a@sncf.fr", KNOWN)
    assert any(o["id"] == plan["objectif"]["id"] for o in w["spec"]["objectifs"])


def test_deliverables_are_versioned_validated_and_traceable():
    reg = dl.DeliverableRegistry(ArtifactStore(t_l02.FakeData(), lambda n: f"c.s.{n}"))
    plan = ob.decompose(OBJ, _spec())
    contract = plan["livrables"][0]
    t0 = dt.datetime(2026, 12, 11, 8)
    r1 = reg.publish_version(dl.make_record(contract, {"ecart": -110}, proof="L1", now=t0), "a@sncf.fr", "", "prive")
    r2 = reg.publish_version(dl.make_record(contract, {"ecart": -90}, proof="L1", now=t0 + dt.timedelta(hours=1)),
                             "a@sncf.fr", "", "prive")
    assert (r1["version"], r2["version"], r2["remplace"]) == (1, 2, r1["ref"])
    assert [v["version"] for v in reg.versions(contract["id"], "a@sncf.fr")] == [2, 1]
    lin = dl.lineage(r2)
    assert lin["objectif"] == plan["objectif"]["id"] and lin["mission"] == contract["mission"]
    assert lin["producteur"] == contract["producteur"] and lin["validation"] == "a_valider"
    with pytest.raises(dl.DeliverableError, match="propre livrable"):
        reg.decide(r2["ref"], "valide", contract["producteur"])
    with pytest.raises(dl.DeliverableError, match="Motif"):
        reg.decide(r2["ref"], "rejete", "expert@sncf.fr")
    ok = reg.decide(r2["ref"], "valide", "expert@sncf.fr")
    assert ok["validation"] == "valide" and ok["validations"][0]["par"] == "expert@sncf.fr"
    with pytest.raises(dl.DeliverableError, match="L0"):
        dl.make_record(contract, {"texte": "x"}, proof="L0")
