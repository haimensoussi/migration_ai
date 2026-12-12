"""Phase 2 — D : noms d'appel proposés préfixés par le Workspace (aucun agent existant renommé)."""
import importlib.util
import pathlib

import pytest

from backend import sector_packs as SP
from backend import personas
from backend.eia import mesh_architect as ma
from backend.packs.demo_vocabulary import PACK as VOCAB

_spec = importlib.util.spec_from_file_location("t_mesh", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(t_mesh)


@pytest.fixture(autouse=True)
def _vocab():
    SP.register(VOCAB)
    yield
    SP.unregister(VOCAB.manifest.pack_id)


def _handles(a):
    return [x["handle"] for x in a["agents"].values() if x.get("handle")] + \
        [h for e in a["equipes"] for h in (e["handle"], e["chef_handle"])]


def test_single_domain_handles_use_workspace_prefix():
    d, c = t_mesh.sales()
    a = ma.design_eia(ma.propose_mesh(d, c, "Horizon"), handle_prefix="Sales recette")
    hs = _handles(a)
    assert all(h.startswith(("sales", "chef-sales")) for h in hs), hs
    assert all(personas.HANDLE.match(h) for h in hs) and len(set(hs)) == len(hs)
    assert not any(h.endswith("-2") for h in hs)


def test_collision_keeps_numeric_suffix_and_no_prefix_keeps_history():
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m, handle_prefix="Sales recette", taken=["sales-analyse"])
    assert any(x["handle"] == "sales-analyse-2" for x in a["agents"].values())
    assert _handles(ma.design_eia(m)) == _handles(ma.design_eia(m, handle_prefix=""))


def test_multi_domain_prefix_and_domain_within_limits():
    d, c = t_mesh.enterprise()
    a = ma.design_eia(ma.propose_mesh(d, c, "Horizon"), handle_prefix="Description du réseau recette")
    hs = _handles(a)
    assert all(personas.HANDLE.match(h) for h in hs) and len(set(hs)) == len(hs)
    assert all(h.startswith(("descr", "chef-descr")) for h in hs), hs
