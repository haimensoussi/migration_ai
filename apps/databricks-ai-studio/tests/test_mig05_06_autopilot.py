"""MIG05/MIG06 : HAKIM Enterprise Autopilot de bout en bout (données synthétiques, aucun réseau) :
déclenchement sans utilisateur, collaboration de plusieurs AI Employees, livrables réels versionnés, N4 préautorisé,
N3 soumis à validation humaine puis exécuté et vérifié (L3), bilan, idempotence, garde-fous, erreur technique."""
import datetime as dt
import importlib.util
import math
import pathlib

import pytest

from backend import action_center as AC
from backend.decisions import DecisionCenter
from backend.eia import autonomy as au
from backend.eia import autopilot as ap
from backend.eia import deliverables as dl
from backend.eia import mesh_architect as ma
from backend.eia import objectives as ob
from backend.eia import workforce_spec as ws
from backend.eia import workforce_versions as wv
from backend.eia.kpi import month_add
from backend.eia.store import EiaRepository, MemoryEiaStore
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from backend.runtime.artifacts import ArtifactStore

ROOT = pathlib.Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
USER, BOSS = "autopilote@sncf.fr", "direction@sncf.fr"


def _load(name, mod):
    s = importlib.util.spec_from_file_location(mod, pathlib.Path(__file__).with_name(name))
    m = importlib.util.module_from_spec(s)
    s.loader.exec_module(m)
    return m


t_mesh = _load("test_eia_mesh.py", "t_mesh_mig56")
t_l02 = _load("test_l02_dynamic_skills.py", "t_l02_mig56")
OBJ = {"id": "obj-ca-15", "description": "CA des commandes +15 %", "kpi_ref": "ca_ht", "variation_cible_pct": 15,
       "reference_debut": "2025-01", "reference_fin": "2025-12", "cible_debut": "2026-01", "cible_fin": "2026-12",
       "kpi_dimensions": ["ca_ht_region"], "responsable": BOSS}


def _data(fail=False):
    regions = {"IDF": 1.04, "NAQ": 0.90, "ARA": 1.12}
    out = {"": {}, **{r: {} for r in regions}}
    p = "2024-11"
    while p <= "2026-10":
        season = 1 + 0.1 * math.sin(int(p[5:]) / 12 * 2 * math.pi)
        for r, g in regions.items():
            out[r][p] = round(100 * season * (g if p >= "2026-01" else 1.0), 2)
        out[""][p] = round(sum(out[r][p] for r in regions), 2)
        p = month_add(p, 1)

    def fetch(kpi):
        if fail:
            raise ConnectionError("warehouse injoignable")
        return {"": out[""]} if kpi == "ca_ht" else {r: out[r] for r in regions}
    return fetch


class Jobs:
    def __init__(self):
        self.runs = {}

    def run_now(self, job_id, parameters=None):
        rid = 100 + len(self.runs)
        self.runs[rid] = {"job_id": job_id, "parameters": parameters, "result_state": "SUCCESS"}
        return {"run_id": rid, "job_id": job_id}


@pytest.fixture
def env():
    db = MemoryDatabase()
    for f in ("decision_schema.sql", "action_center_schema.sql"):
        p = ROOT / "database" / f
        if p.exists():
            db.load_script(p.read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    data = InMemoryDataProvider(db, "app")
    dc = DecisionCenter(data, T)
    jobs, sent = Jobs(), []
    policy = au.Policy.from_config({"n4": [{"type": "notification", "action": ap.N4_ALERT}]})
    ac = AC.ActionCenter(data, T, dc, {"notification": lambda a, u: sent.append(a["title"]) or {"envoye": True},
                                       "tache": AC.internal_executor, "job": AC.job_executor(jobs, {7})},
                         n4_policy=policy)
    clock = {"t": "2026-12-11 06:00:00"}
    repo = EiaRepository(MemoryEiaStore(), clock=lambda: clock["t"])
    reg = dl.DeliverableRegistry(ArtifactStore(t_l02.FakeData(), lambda n: f"c.s.{n}"))
    d, c = t_mesh.sales()
    m = ma.propose_mesh(d, c, "Horizon")
    spec = ws.build(plan_id="p1", discovery=d, mesh=m, eia=ma.design_eia(m))
    spec = wv.stage(None, ob.apply(spec, ob.decompose(OBJ, spec)), BOSS)["spec"]   # version ACTIVE pilotée
    return {"dc": dc, "ac": ac, "jobs": jobs, "sent": sent, "policy": policy, "repo": repo, "clock": clock,
            "reg": reg, "spec": spec}


def _verify(jobs):
    def check(result):
        run = jobs.runs.get(result.get("run_id"))
        return {"ok": bool(run) and run["result_state"] == "SUCCESS", "etat": run and run["result_state"]}
    return check


def _tick(e, spec, day, fetch=None):
    e["clock"]["t"] = f"2026-12-{day:02d} 06:00:00"
    return ap.tick([spec], fetch_for=lambda s: fetch or _data(), user=USER, ledger=au.TickLedger(e["repo"]),
                   policy=e["policy"], registry=e["reg"], action_center=e["ac"],
                   job_action={"job_id": 7, "nom": "rafraîchissement du cockpit"},
                   now=dt.datetime(2026, 12, day, 6), verifier=_verify(e["jobs"]))


def test_unvalidated_objective_is_not_piloted(env):
    r = _tick(env, env["spec"], 11)
    assert r["resultats"][0]["statut"] == "ignore" and not env["sent"] and not env["jobs"].runs
    with pytest.raises(ap.AutopilotError, match="saisi"):
        ap.validate_objective({**env["spec"], "objectifs": [{"id": "x", "origine": "hypothese"}]}, "x", BOSS)


def test_full_autonomous_cycle_with_human_validation_and_verified_execution(env):
    spec = ap.validate_objective(env["spec"], "obj-ca-15", BOSS)
    r1 = _tick(env, spec, 11)
    assert r1["declenchement_utilisateur"] is False
    [res] = r1["resultats"]
    assert res["statut"] == "ecart_traite" and res["mesure"]["ecart_detecte"] and res["mesure"]["ecart"] < 0
    caps = [s["capacite"] for s in res["etapes"] if s["statut"] == "produit"]
    assert caps == ["monitoring", "analytics", "prediction", "simulation", "growth", "action"]
    assert len(res["collaborateurs"]) >= 4                                         # plusieurs employés collaborent
    assert {s["preuve"] for s in res["etapes"] if s["statut"] == "produit"} == {"L1", "L2"}
    diag = env["reg"].versions(next(s["livrable"] for s in res["etapes"] if s["capacite"] == "analytics"), USER)[0]
    assert diag["resultat"]["segments_en_recul"][0]["segment"] == "ca_ht_region:NAQ"   # cause réelle identifiée
    sim_ = env["reg"].versions(next(s["livrable"] for s in res["etapes"] if s["capacite"] == "simulation"), USER)[0]
    sc = {x["nom"]: x for x in sim_["resultat"]["scenarios"]}
    assert not sc["Tendance actuelle"]["atteint"] and sc["Atteinte de la cible"]["atteint"]
    assert sim_["resultat"]["scenario_minimal_atteignant"] == "Atteinte de la cible"
    n4 = [a for a in res["actions"] if a["niveau"] == "N4"]
    n3 = [a for a in res["actions"] if a["niveau"] == "N3"]
    assert n4[0]["statut"] == "executee" and len(env["sent"]) == 1                 # alerte N4 réellement partie
    assert n3[0]["statut"] == "en_attente_validation" and not env["jobs"].runs      # job : attend la décision
    assert res["decisions_en_attente"] == n3 and res["synthese"].startswith("art://")
    # même créneau : aucun doublon
    again = _tick(env, spec, 11)["resultats"][0]
    assert again["statut"] == "deja_traite" and len(env["sent"]) == 1
    # jour 2 sans validation : rien n'est exécuté
    r2 = _tick(env, spec, 12)["resultats"][0]
    assert r2["suivi"][0]["statut"] == "en_attente_validation" and not env["jobs"].runs
    # validation humaine (second regard) puis jour 3 : exécution réelle vérifiée, bilan
    env["dc"].decide(n3[0]["decision_id"], "valideur@sncf.fr", "validee", may_validate=True)
    r3 = _tick(env, spec, 13)["resultats"][0]
    [fu] = r3["suivi"]
    assert fu["statut"] == "executee" and fu["preuve"] == "L3" and fu["verification"]["ok"]
    assert list(env["jobs"].runs.values())[0]["job_id"] == 7
    prod = {s["capacite"]: s for s in r3["etapes"] if s["statut"] == "produit"}
    assert prod["automation"]["preuve"] == "L3" and "evaluation" in prod
    assert prod["monitoring"]["version"] == 3                                      # Produce Once : versions successives
    # jour 4 : l'action est close, pas de ré-exécution
    r4 = _tick(env, spec, 14)["resultats"][0]
    assert len(env["jobs"].runs) == 1 and all(f["action_id"] != fu["action_id"] for f in r4["suivi"])


def test_refused_decision_is_closed_without_execution(env):
    spec = ap.validate_objective(env["spec"], "obj-ca-15", BOSS)
    n3 = [a for a in _tick(env, spec, 11)["resultats"][0]["actions"] if a["niveau"] == "N3"][0]
    env["dc"].decide(n3["decision_id"], "valideur@sncf.fr", "refusee", "hors budget", may_validate=True)
    fu = _tick(env, spec, 12)["resultats"][0]["suivi"]
    assert fu[0]["statut"] == "refusee_par_humain" and not env["jobs"].runs


def test_on_track_objective_triggers_no_mission(env):
    easy = {**OBJ, "id": "obj-ca-0", "variation_cible_pct": -50}
    spec = ob.apply(env["spec"], ob.decompose(easy, env["spec"]))
    spec = ap.validate_objective(spec, "obj-ca-0", BOSS)
    res = next(r for r in _tick(env, spec, 11)["resultats"] if r["objectif"] == "obj-ca-0")
    assert res["statut"] == "sous_controle" and not res["actions"]
    assert [s["capacite"] for s in res["etapes"] if s["statut"] == "produit"] == ["monitoring"]


def test_technical_error_is_separated_from_business_gap(env):
    spec = ap.validate_objective(env["spec"], "obj-ca-15", BOSS)
    res = _tick(env, spec, 11, fetch=_data(fail=True))["resultats"][0]
    assert res["statut"] == "erreur_technique" and "warehouse" in res["erreur"] and not env["sent"]
    assert au.TickLedger(env["repo"]).state(res["cle"]) == "termine"           # pas de relance en boucle


def test_budget_guardrail_stops_extra_missions(env):
    spec = ap.validate_objective(env["spec"], "obj-ca-15", BOSS)
    other = {**OBJ, "id": "obj-ca-10", "variation_cible_pct": 10}
    spec = ap.validate_objective(ob.apply(spec, ob.decompose(other, spec)), "obj-ca-10", BOSS)
    env["policy"].limits["missions_par_tick"] = 1
    st = [r["statut"] for r in _tick(env, spec, 11)["resultats"]]
    assert st[0] == "ecart_traite" and st[1] == "arrete_par_garde_fou"
