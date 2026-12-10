"""EIA Factory L01 : WorkforceSpec, catalogue de capacités et Data Mesh sans vocabulaire métier dans le Core."""
import importlib.util
import pathlib

import pytest

from backend import sector_packs as SP
from backend.eia import mesh_architect as ma
from backend.eia import workforce_spec as ws
from backend.packs.demo_vocabulary import PACK as VOCAB
from tools.catalog import BUILTIN_TOOLS

_spec = importlib.util.spec_from_file_location("t_mesh", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t_mesh)
KNOWN = {t.tool_id for t in BUILTIN_TOOLS}


@pytest.fixture
def vocab():
    SP.register(VOCAB)
    yield
    SP.unregister(VOCAB.manifest.pack_id)


def _spec_of(builder, **kw):
    d, c = builder()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m)
    return d, m, a, ws.build(plan_id="p1", discovery=d, mesh=m, eia=a, **kw)


def test_core_has_no_business_vocabulary():
    SP.unregister(VOCAB.manifest.pack_id)
    assert not hasattr(ma, "LABELS")
    assert ma.label("sales") == "Sales" and ma.label("orders") == "Orders"      # mot de la table, sans traduction
    d, c = t_mesh.sales()
    assert [x["nom"] for x in ma.propose_mesh(d, c, "Horizon")["domaines"]] == ["Sales"]


def test_vocabulary_comes_from_a_sector_pack(vocab):
    assert SP.validate(VOCAB) == []
    assert ma.label("sales") == "Ventes" and ma.label("orders") == "Commandes"
    assert ma.label("x", vocab=[("x", "Libellé")]) == "Libellé"


def test_capability_catalog_only_declares_existing_tools_and_templates():
    assert ws.check_catalog(KNOWN) == []
    sim = ws.capability("simulation")                 # L03 : calcul déterministe, sans outil HAKIM dédié
    assert sim["statut"] == "partiel" and not sim["producteurs"] and sim["limite"]
    with pytest.raises(ws.SpecError):
        ws.capability("inconnue")


def test_spec_is_valid_and_links_contracts(vocab):
    _, _, a, s = _spec_of(t_mesh.sales)
    assert ws.validate(s, KNOWN) == []
    ids = {e["id"] for e in s["employes"]}
    assert set(a["agents"]) < ids and any(e.get("role") == "manager" and e["template"] == "AG06" for e in s["employes"])
    for m in s["missions"]:                            # chaque mission a un contrat d'entrée et un livrable
        assert m["entree"]["id"] and m["sortie"] in {d["id"] for d in s["livrables"]}
        assert m["id"].isascii()
    assert all(d["preuve"] == "L0" and d["statut"] == "a_produire" for d in s["livrables"])   # rien n'est produit
    prev = next(d for d in s["livrables"] if d["producteur"].startswith("ag01"))
    assert prev["consommateurs"]                       # collaboration : le diagnostic est consommé en aval
    down = [m for m in s["missions"] if m["employe"] in prev["consommateurs"]]
    assert any(prev["id"] in m["entree"]["livrables_amont"] and prev["mission"] in m["dependances"] for m in down)


def test_origins_and_no_invented_target(vocab):
    _, _, _, s = _spec_of(t_mesh.sales)
    assert s["domaine"]["origine"] == "decouvert"
    assert s["objectifs"] and all(o["origine"] == "hypothese" and o["valeur_cible"] is None for o in s["objectifs"])
    bad = {**s, "objectifs": [{**s["objectifs"][0], "valeur_cible": 0.15}]}
    assert any("valeur cible" in e for e in ws.validate(bad))
    _, _, _, s2 = _spec_of(t_mesh.sales, objectives=[{"id": "ca", "description": "CA +15 %", "valeur_cible": 0.15},
                                                    {"id": "fid", "parent_id": "ca", "contribution_cible": 0.04}])
    assert [o["origine"] for o in s2["objectifs"]] == ["saisi", "saisi"] and ws.validate(s2, KNOWN) == []


def test_same_inputs_reuse_the_spec_new_inputs_version_it(vocab):
    d, m, a, s = _spec_of(t_mesh.sales)
    again = ws.build(plan_id="p1", discovery=d, mesh=m, eia=a, previous=s)
    assert again["reutilisee"] and again["version"] == 1 and again["fingerprint"] == s["fingerprint"]
    v2 = ws.build(plan_id="p1", discovery=d, mesh=m, eia=a, previous=s, objectives=[{"description": "x"}])
    assert (v2["version"], v2["parent_version"], v2["reutilisee"]) == (2, 1, False)


def test_multi_domain_keeps_mutualised_employees_and_honest_coverage(vocab):
    _, _, a, s = _spec_of(t_mesh.enterprise)
    assert ws.validate(s, KNOWN) == []
    assert len(s["equipes"]) == 2 and len(s["employes"]) == len(a["agents"]) + 2
    assert any(e["mutualise"] and len(e["equipes"]) == 2 for e in s["employes"])
    cov = s["couverture"]
    assert "simulation" in cov["TRANSFORM"]["verifiable"] and "simulation" not in s["capacites_manquantes"]
    assert "strategy" in cov["GROW"]["texte_seulement"] and "strategy" not in cov["GROW"]["verifiable"]


def test_validation_rejects_broken_contracts(vocab):
    _, _, _, s = _spec_of(t_mesh.sales)
    m0 = s["missions"][0]
    broken = {**s, "missions": [{**m0, "autonomie": "N3", "approbation": "aucune"}] + s["missions"][1:],
              "livrables": [{**s["livrables"][0], "statut": "produit"}] + s["livrables"][1:]}
    errs = ws.validate(broken)
    assert any("N3 sans validation humaine" in e for e in errs) and any("L0" in e for e in errs)
    with pytest.raises(ws.SpecError):
        ws.build(plan_id="p", discovery={}, mesh={}, eia={})
