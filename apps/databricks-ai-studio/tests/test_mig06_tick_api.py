"""MIG06 : API des versions, des objectifs et route tick unique (FastAPI, Core réel, fournisseurs en mémoire)."""
import importlib.util
import pathlib
from types import SimpleNamespace as NS

import pytest

pytest.importorskip("fastapi")
from backend import action_center as AC  # noqa: E402
from backend.decisions import DecisionCenter  # noqa: E402
from backend.eia import autonomy as au  # noqa: E402
from backend.eia import autopilot_service as aps  # noqa: E402
from backend.eia.store import EiaRepository, MemoryEiaStore  # noqa: E402
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase  # noqa: E402

_here = pathlib.Path(__file__)
ROOT = _here.resolve().parents[1]


def _load(name, file):
    s = importlib.util.spec_from_file_location(name, _here.with_name(file))
    mod = importlib.util.module_from_spec(s)
    s.loader.exec_module(mod)
    return mod


t_l04 = _load("t_l04_mig06", "test_l04_workforce_api.py")
t_ap = _load("t_ap_mig06", "test_mig05_06_autopilot.py")
world, ready = t_l04.world, t_l04.ready
OBJ = {k: v for k, v in t_ap.OBJ.items()}


class Runs:
    def __init__(self):
        self.runs, self.state = {}, "RUNNING"

    def run_now(self, job_id, parameters=None):
        self.runs[len(self.runs) + 1] = job_id
        return {"run_id": len(self.runs), "job_id": job_id}

    def get_run(self, run_id):
        life = self.state if self.state == "RUNNING" else "TERMINATED"
        return {"state": {"life_cycle_state": life, "result_state": None if life == "RUNNING" else self.state},
                "run_page_url": f"https://x/run/{run_id}"}


@pytest.fixture
def live(ready, monkeypatch):
    c, sess, svc, repo, a = ready
    ev = EiaRepository(MemoryEiaStore())
    repo.log, repo.events = ev.log, ev.events                     # journal eia_events (verrou de créneau, actions)
    db = MemoryDatabase()
    for f in ("decision_schema.sql", "action_center_schema.sql"):
        db.load_script((ROOT / "database" / f).read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    data = InMemoryDataProvider(db, "app")
    T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
    dc, runs = DecisionCenter(data, T), Runs()
    monkeypatch.setenv("AI_STUDIO_JOB_ALLOWLIST", "7")
    monkeypatch.setenv("AI_STUDIO_N4_POLICY", '{"n4": [{"type": "notification", "action": "alerte_ecart"}]}')
    ac = AC.ActionCenter(data, T, dc, {"notification": AC.internal_executor, "job": AC.job_executor(runs, {7})},
                         n4_policy=aps.policy_from_env())
    sess.action_center = lambda: ac
    sess.tool_context = lambda **kw: NS(jobs=runs)
    monkeypatch.setattr(aps, "kpi_fetcher", lambda ctx, team: t_ap._data())
    return c, repo, dc, runs


def test_versions_objectives_validation_and_tick(live):
    c, repo, dc, runs = live
    assert c.post("/api/tc/autopilot/tick", json={"plan_ids": ["P1"]}).status_code == 400   # pas de spec
    assert c.post("/api/tc/plans/P1/workforce", json={"objectifs": []}).status_code == 200
    assert c.post("/api/tc/plans/P1/workforce/migrate").json()["migree"] is False           # déjà 2.0
    v = c.post("/api/tc/plans/P1/workforce/activate").json()
    assert v["active"]["spec_version"] == "2.0" and repo.arch["workforce"]["spec"]["statut"] == "active"
    r = c.post("/api/tc/plans/P1/workforce/objectives", json={"objectif": {**OBJ, "variation_cible_pct": None}})
    assert r.status_code == 400                                                              # cible jamais déduite
    r = c.post("/api/tc/plans/P1/workforce/objectives", json={"objectif": OBJ}).json()
    assert r["missions"] and r["preparation"] and r["active"]["version"] < r["preparation"]["version"]
    assert c.post("/api/tc/plans/P1/workforce/objectives/nope/validate").status_code == 404
    assert c.post(f"/api/tc/plans/P1/workforce/objectives/{OBJ['id']}/validate").status_code == 200
    v = c.post("/api/tc/plans/P1/workforce/activate").json()
    assert v["preparation"] is None and len(v["historique"]) == 1
    # rebuild pendant le pilotage : la nouvelle conception passe en préparation, l'active reste pilotée
    active_fp = repo.arch["workforce"]["spec"]["fingerprint"]
    c.post("/api/tc/plans/P1/workforce", json={"objectifs": [{"description": "autre"}]})
    assert repo.arch["workforce"]["spec"]["fingerprint"] == active_fp
    # tick : job hors liste blanche refusé, puis exécution réelle du cycle
    assert c.post("/api/tc/autopilot/tick", json={"plan_ids": ["P1"], "job_id": 9}).status_code == 403
    t = c.post("/api/tc/autopilot/tick", json={"plan_ids": ["P1"], "job_id": 7})
    assert t.status_code == 200
    [res] = t.json()["resultats"]
    assert res["statut"] == "ecart_traite" and len(res["collaborateurs"]) >= 4
    assert {a["niveau"] for a in res["actions"]} == {"N4", "N3"} and not runs.runs
    n3 = next(a for a in res["actions"] if a["niveau"] == "N3")
    assert c.post("/api/tc/autopilot/tick", json={"plan_ids": ["P1"]}).json()["resultats"][0]["statut"] == "deja_traite"
    # retour arrière : la version précédente (sans l'objectif) redevient active
    rb = c.post("/api/tc/plans/P1/workforce/rollback").json()
    assert not any(o["id"] == OBJ["id"] for o in repo.arch["workforce"]["spec"]["objectifs"]) and rb["active"]
    assert dc.get(n3["decision_id"])["status"] not in ("validee", "executee")          # toujours en attente humaine
    # fiche AI Employee (MIG07) : fiche de poste, expertise et autonomie calculées par le Core
    eid = repo.arch["workforce"]["spec"]["employes"][0]["id"]
    card = c.get(f"/api/tc/plans/P1/workforce/employees/{eid}").json()
    assert card["fiche_poste"]["intitule"] and set(card["expertise"]["couverture"]) and card["autonomie"]["n5"]
    assert card["autonomie"]["permissions"]["n4"]                                        # politique lue dans l'environnement
    assert c.get("/api/tc/plans/P1/workforce/employees/inconnu").status_code == 404


env = t_ap.env


def test_running_job_is_verified_on_a_later_slot_before_l3(env):
    import datetime as dt
    from backend.eia import autopilot as ap
    runs = Runs()
    env["ac"].executors["job"] = AC.job_executor(runs, {7})
    spec = ap.validate_objective(env["spec"], "obj-ca-15", t_ap.BOSS)

    def tick(day):
        env["clock"]["t"] = f"2026-12-{day:02d} 06:00:00"
        return ap.tick([spec], fetch_for=lambda s: t_ap._data(), user=t_ap.USER, ledger=au.TickLedger(env["repo"]),
                       policy=env["policy"], registry=env["reg"], action_center=env["ac"], job_action={"job_id": 7},
                       now=dt.datetime(2026, 12, day, 6), verifier=aps.job_verifier(runs))["resultats"][0]
    n3 = next(a for a in tick(11)["actions"] if a["niveau"] == "N3")
    env["dc"].decide(n3["decision_id"], "valideur@sncf.fr", "validee", may_validate=True)
    r2 = tick(12)
    assert r2["suivi"][0]["preuve"] == "en_verification" and len(runs.runs) == 1          # lancé, pas encore prouvé
    assert not any(s["capacite"] == "automation" for s in r2["etapes"])
    runs.state = "SUCCESS"
    r3 = tick(13)
    assert r3["suivi"][0]["preuve"] == "L3" and len(runs.runs) == 1                     # vérifié, jamais relancé
    assert {s["capacite"]: s["preuve"] for s in r3["etapes"]}["automation"] == "L3"


def test_scheduled_principal_can_tick_without_owning_the_plan(live, monkeypatch):
    c, repo, dc, runs = live
    c.post("/api/tc/plans/P1/workforce", json={"objectifs": []})
    c.post("/api/tc/plans/P1/workforce/objectives", json={"objectif": OBJ})
    c.post(f"/api/tc/plans/P1/workforce/objectives/{OBJ['id']}/validate")
    assert c.post("/api/tc/plans/P1/workforce/activate").status_code == 200
    import react_poc.api.host as H
    H.transformation_service().plan["owner"] = "autre@sncf.fr"
    assert c.post("/api/tc/autopilot/tick", json={"plan_ids": ["P1"]}).status_code == 403   # ni propriétaire ni robot
    monkeypatch.setenv("AI_STUDIO_AUTOPILOT_PRINCIPALS", t_l04.USER)
    r = c.post("/api/tc/autopilot/tick", json={"plan_ids": ["P1"]})
    assert r.status_code == 200 and r.json()["resultats"][0]["statut"] == "ecart_traite"
    assert c.post("/api/tc/plans/P1/workforce/rollback").status_code == 403         # le robot ne modifie pas la spec


def test_target_scenario_effort_is_rounded_up():
    from backend.eia import autopilot as ap
    scen, info = ap._scenarios({}, [{"periode": "2026-12", "valeur": 3.0}], {"ecart": -1.0})
    assert info["effort_necessaire_pct"] == 33.34 and 3.0 * info["effort_necessaire_pct"] / 100 >= 1.0


def test_job_verifier_waits_for_final_state():
    r = Runs()
    chk = aps.job_verifier(r)
    assert chk({"run_id": 1})["en_cours"] is True
    r.state = "SUCCESS"
    assert chk({"run_id": 1})["ok"] is True
    r.state = "FAILED"
    assert chk({"run_id": 1})["ok"] is False and chk({})["etat"] == "aucun run vérifiable"


def test_policy_from_env_rejects_irreversible_n4():
    assert aps.policy_from_env({}) is None
    with pytest.raises(au.AutonomyError):
        aps.policy_from_env({"AI_STUDIO_N4_POLICY": '{"n4": ["job:*"]}'})
    with pytest.raises(au.AutonomyError, match="invalide"):
        aps.policy_from_env({"AI_STUDIO_N4_POLICY": "{"})
