"""EIA Factory L03 : simulation what-if, Workforce Assessment non compensatoire, exécution par la workforce minimale."""
import datetime as dt
import importlib.util
import pathlib

import pytest

from backend import sector_packs as SP
from backend.eia import deliverables as dl
from backend.eia import mesh_architect as ma
from backend.eia import simulation as sim
from backend.eia import skills_engine as se
from backend.eia import workforce_assessment as wa
from backend.eia import workforce_executor as wx
from backend.eia import workforce_spec as ws
from backend.packs.demo_vocabulary import PACK as VOCAB
from backend.runtime.artifacts import ArtifactStore
from tools.catalog import BUILTIN_TOOLS

_here = pathlib.Path(__file__)
_s1 = importlib.util.spec_from_file_location("t_mesh3", _here.with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_s1)
_s1.loader.exec_module(t_mesh)
_s2 = importlib.util.spec_from_file_location("t_l02", _here.with_name("test_l02_dynamic_skills.py"))
t_l02 = importlib.util.module_from_spec(_s2)
_s2.loader.exec_module(t_l02)
KNOWN = {t.tool_id for t in BUILTIN_TOOLS}
PERIODS = [f"{2024 + (i // 12)}-{i % 12 + 1:02d}" for i in range(24)]
VALUES = [100 + 10 * (i % 12) + 2 * i for i in range(24)]
T0 = dt.datetime(2026, 12, 10, 8, 0, 0)


@pytest.fixture(autouse=True)
def vocab():
    SP.register(VOCAB)
    yield
    SP.unregister(VOCAB.manifest.pack_id)


def _spec():
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    a = ma.design_eia(m)
    return d, ws.build(plan_id="p1", discovery=d, mesh=m, eia=a)


def _registry():
    return dl.DeliverableRegistry(ArtifactStore(t_l02.FakeData(), lambda n: f"c.s.{n}"))


# ------------------------------------------------------------------ simulation : prédire, simuler, optimiser distincts
def test_simulation_applies_only_entered_hypotheses():
    r = sim.simulate(PERIODS, VALUES, 6, [{"nom": "Prix +5 %", "hypotheses": [{"libelle": "hausse de prix", "variation_pct": 5}]},
                                          {"nom": "Baisse", "hypotheses": [{"libelle": "perte client", "variation_pct": -10,
                                                                             "a_partir_de": "2026-03"}]}])
    ref, (up, down) = r["reference"], r["scenarios"]
    assert r["preuve"] == "L1" and "pas une prévision" in r["nature"] and ref["methode"]
    assert up["total"] == pytest.approx(ref["total"] * 1.05, abs=0.1) and up["ecart_pct"] == pytest.approx(5, abs=0.01)
    assert down["points"][0]["valeur"] == ref["points"][0]["valeur"]          # avant 2026-03 : inchangé
    assert down["points"][-1]["valeur"] == pytest.approx(ref["points"][-1]["valeur"] * 0.9, abs=0.01)
    assert all(h["origine"] == "saisi" for s in r["scenarios"] for h in s["hypotheses"])
    best = sim.choose(r, "max")
    assert best["retenu"] == "Prix +5 %" and "pas un solveur" in best["nature"] and best["validation"] == "a_valider"
    assert sim.choose(r, "max", max_total=ref["total"])["retenu"] == "Baisse"
    assert sim.choose(r, "max", min_total=10 ** 9)["retenu"] is None


@pytest.mark.parametrize("bad", [[], [{"nom": "", "hypotheses": [{"libelle": "x", "variation_pct": 1}]}],
                                 [{"nom": "a", "hypotheses": []}],
                                 [{"nom": "a", "hypotheses": [{"libelle": "x", "variation_pct": -150}]}],
                                 [{"nom": "a", "hypotheses": [{"variation_pct": 1}]}]])
def test_simulation_refuses_missing_or_invalid_hypotheses(bad):
    with pytest.raises(sim.SimulationError):
        sim.simulate(PERIODS, VALUES, 3, bad)


# ------------------------------------------------------------------ Workforce Assessment
def test_assessment_has_14_dimensions_and_no_global_score():
    d, s = _spec()
    r = wa.assess(s, KNOWN, discovery=d)
    assert [x["dimension"] for x in r["dimensions"]] == list(wa.DIMENSIONS) and len(wa.DIMENSIONS) == 14
    assert r["score_global"] is None and r["verdict"] == "a_valider"           # Skills non affectées / non validées
    assert next(x for x in r["dimensions"] if x["dimension"] == "preuves")["numerateur"] == 0   # rien produit


def test_gates_are_non_compensatory():
    d, s = _spec()
    s2, skills, journal = se.equip(s, known_tools=KNOWN)
    valid = [{**x, "statut": "valide"} for x in skills]
    assert wa.assess(s2, KNOWN, discovery=d, skills=valid, skill_journal=journal)["verdict"] == "pret_a_construire"
    assert wa.assess(s2, KNOWN, skills=valid)["verdict"] == "bloque"              # données non prouvées
    m0 = next(m for m in s2["missions"] if m["autonomie"] == "N3")
    unsafe = {**s2, "missions": [{**m, "approbation": "aucune"} if m is m0 else m for m in s2["missions"]]}
    r = wa.assess(unsafe, KNOWN, discovery=d, skills=valid, skill_journal=journal)
    assert r["verdict"] == "bloque" and {"securite", "gouvernance", "contrat"} <= set(r["portes_bloquantes_en_echec"])
    # les autres dimensions restent bonnes : la moyenne aurait masqué l'échec
    assert next(x for x in r["dimensions"] if x["dimension"] == "tracabilite")["valeur_pct"] == 100


# ------------------------------------------------------------------ exécution
def _forecast_input():
    return {"prediction": {"compute": "forecast", "args": {"periods": PERIODS, "values": VALUES, "horizon": 3},
                           "hypotheses": ["série fournie par l'appelant"]}}


def test_execution_computes_once_then_reuses():
    _, s = _spec()
    reg = _registry()
    r = wx.execute("Prévois les ventes des trois prochains mois", s, user="a@x", workspace_keys=["w"], registry=reg,
                   compute_inputs=_forecast_input(), workspace_key="w", now=T0)
    st = {x["employe"][:4]: x["statut"] for x in r["etapes"]}
    assert st == {"ag01": "non_execute", "ag02": "produit"} and r["statut"] == "partiel"
    assert r["compteurs"]["calculs"] == 1 and r["compteurs"]["appels_modele"] == 0 and r["actions_reelles"] == 0
    rec = next(iter(r["livrables"].values()))
    assert rec["preuve"] == "L1" and rec["resultat"]["forecast"]["points"] and rec["ref"].startswith("art://")
    again = wx.execute("Prévois les ventes des trois prochains mois", s, user="b@x", workspace_keys=["w"], registry=reg,
                       compute_inputs=_forecast_input(), now=T0 + dt.timedelta(hours=1))
    assert {x["employe"][:4]: x["statut"] for x in again["etapes"]}["ag02"] == "reutilise"
    assert again["compteurs"]["calculs"] == 0 and again["compteurs"]["reutilisations"] == 1


def test_execution_waits_for_human_validation_and_never_acts():
    _, s = _spec()
    r = wx.execute("Prépare et automatise une campagne", s, user="a@x")
    assert [x["statut"] for x in r["etapes"]] == ["en_attente_validation"] and r["statut"] == "aucun_livrable"
    mid = r["etapes"][0]["mission"]
    ok = wx.execute("Prépare et automatise une campagne", s, user="a@x", approvals=[mid])
    assert ok["etapes"][0]["statut"] == "non_execute" and ok["actions_reelles"] == 0


def test_agent_text_is_l0_and_not_a_deliverable():
    _, s = _spec()
    calls = []

    def runner(emp, mission, upstream):
        calls.append(emp["id"])
        return "Analyse rédigée"
    r = wx.execute("Pourquoi les ventes baissent-elles ?", s, user="a@x", runner=runner)
    assert r["etapes"][0]["statut"] == "reponse_texte" and r["etapes"][0]["preuve"] == "L0"
    assert r["livrables"] == {} and r["compteurs"]["appels_modele"] == len(calls) == 1


def test_execution_refuses_undeclared_compute_and_isolates_technical_errors():
    _, s = _spec()
    bad = wx.execute("Prévois les ventes", s, user="a@x", compute_inputs={"prediction": {"compute": "excel_workbook"}})
    assert {x["employe"][:4]: x["statut"] for x in bad["etapes"]}["ag02"] == "refuse"
    err = wx.execute("Prévois les ventes", s, user="a@x",
                     compute_inputs={"prediction": {"compute": "forecast", "args": {"periods": PERIODS[:2],
                                                                                    "values": VALUES[:2], "horizon": 3}}})
    step = next(x for x in err["etapes"] if x["employe"].startswith("ag02"))
    assert step["statut"] == "erreur_technique" and "Historique insuffisant" in step["raison"]
