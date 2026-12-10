"""EIA Factory L04 : parcours API complet de l'AI Workforce (routes /api/tc/.../workforce), Core réel."""
import importlib.util
import pathlib
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("fastapi")
from backend.eia import mesh_architect as ma  # noqa: E402
from react_poc.api import host as H  # noqa: E402

_here = pathlib.Path(__file__)


def _load(name, file):
    s = importlib.util.spec_from_file_location(name, _here.with_name(file))
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


t_lot3 = _load("t_lot3_l04", "test_lot3_transformation_api.py")
t_mesh = _load("t_mesh_l04", "test_eia_mesh.py")
t_l02 = _load("t_l02_l04", "test_l02_dynamic_skills.py")
world = t_lot3.world
PERIODS = [f"{2024 + (i // 12)}-{i % 12 + 1:02d}" for i in range(24)]
VALUES = [100 + 10 * (i % 12) + 2 * i for i in range(24)]


@pytest.fixture
def ready(world, monkeypatch):
    c, sess, svc, repo = world
    d, cands = t_mesh.sales()
    m = ma.propose_mesh(d, cands, "Horizon")
    a = ma.design_eia(m)
    svc.plan["discovery"] = d
    repo.arch = {"arch_id": "A1", "status": "mesh_valide", "mesh": m, "eia": a, "deployment": {}, "name": "x"}
    data = t_l02.FakeData()
    monkeypatch.setattr(H, "app_providers", lambda: NS(data=data))
    monkeypatch.setattr(H, "settings", lambda: NS(full_name=lambda n: f"c.s.{n}", default_model="m"))
    sess.workspace_keys = lambda: ["WK1"]
    return c, sess, svc, repo, a


def test_full_workforce_journey(ready, monkeypatch):
    c, sess, svc, repo, a = ready
    assert c.get("/api/tc/plans/P1/workforce").json() == {"workforce": None, "ecarts": []}
    r = c.post("/api/tc/plans/P1/workforce", json={"objectifs": []})
    assert r.status_code == 200 and r.json()["ecarts"] == []
    spec = r.json()["workforce"]
    assert c.get("/api/tc/plans/P1/workforce").json()["workforce"]["fingerprint"] == spec["fingerprint"]
    # relancer la conception EIA conserve la WorkforceSpec
    monkeypatch.setattr(ma, "design_eia", lambda mesh, **kw: a)
    assert c.post("/api/tc/plans/P1/eia/design", json={"filiere": "Transverse"}).status_code == 200
    assert repo.arch["eia"]["workforce"]["fingerprint"] == spec["fingerprint"]
    # Skills (sans modèle), injectées dans les agents
    s = c.post("/api/tc/plans/P1/workforce/skills", json={})
    assert s.status_code == 200 and s.json()["ecarts"] == [] and s.json()["skills"]
    assert {j["decision"] for j in s.json()["journal"]} == {"deduite"}
    assert all(v.get("skills_prompt") for v in repo.arch["eia"]["agents"].values())
    # routage, évaluation, simulation
    rt = c.post("/api/tc/plans/P1/workforce/route", json={"demande": "Quel est le CA du mois ?"}).json()
    assert rt["mode"] == "direct" and rt["appels_modele_routage"] == 0
    ev = c.get("/api/tc/plans/P1/workforce/assessment").json()
    assert ev["verdict"] == "a_valider" and ev["score_global"] is None and len(ev["dimensions"]) == 14
    sim = c.post("/api/tc/workforce/simulate", json={"periodes": PERIODS, "valeurs": VALUES, "horizon": 3, "objectif": "max",
                                                      "scenarios": [{"nom": "A", "hypotheses": [{"libelle": "x", "variation_pct": 2}]}]})
    assert sim.status_code == 200 and sim.json()["choix"]["retenu"] == "A"
    assert c.post("/api/tc/workforce/simulate", json={"periodes": PERIODS, "valeurs": VALUES, "horizon": 3,
                                                       "scenarios": []}).status_code == 400
    # exécution déterministe : calcul une fois, réutilisé ensuite
    body = {"demande": "Prévois les ventes", "entrees_calcul": {"prediction": {"compute": "forecast", "args": {
        "periods": PERIODS, "values": VALUES, "horizon": 3}}}}
    e1 = c.post("/api/tc/plans/P1/workforce/execute", json=body).json()
    e2 = c.post("/api/tc/plans/P1/workforce/execute", json=body).json()
    assert e1["compteurs"]["calculs"] == 1 and e2["compteurs"]["reutilisations"] == 1 and e2["actions_reelles"] == 0


def test_preconditions_and_owner_rules(ready):
    c, sess, svc, repo, a = ready
    for path in ("workforce/skills", "workforce/route", "workforce/execute"):
        assert c.post(f"/api/tc/plans/P1/{path}", json={"demande": "x"}).status_code == 400   # pas encore de spec
    assert c.get("/api/tc/plans/P1/workforce/assessment").status_code == 400
    repo.arch["status"] = "brouillon"
    assert c.post("/api/tc/plans/P1/workforce", json={}).status_code == 400                # découpage non validé
    repo.arch["status"] = "mesh_valide"
    assert c.post("/api/tc/plans/P1/workforce", json={}).status_code == 200
    svc.plan["owner"] = "autre@test.local"
    assert c.get("/api/tc/plans/P1/workforce").status_code == 200                         # consultation
    assert c.post("/api/tc/plans/P1/workforce", json={}).status_code in (403, 404)
    assert c.post("/api/tc/plans/P1/workforce/skills", json={}).status_code in (403, 404)
