"""V1 L9 : Action Center (N0-N3, décision obligatoire, exécution après validation et tracée), Automation (flux, job
en liste blanche, échec réseau tracé), mission issue d'une décision, Cockpit KPI (tendance, prévision, alertes),
cache OPT-05."""
import datetime as dt
from pathlib import Path
from types import SimpleNamespace

import pytest

from backend import action_center as AC
from backend import cockpit as CP
from backend.decisions import DecisionCenter
from backend.eia.alerting import KpiData
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase

ROOT = Path(__file__).resolve().parents[1]
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731


class Jobs:
    def __init__(self):
        self.calls = []

    def run_now(self, job_id, parameters=None):
        self.calls.append((job_id, parameters))
        return {"run_id": 42, "job_id": job_id}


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

    def flux(fid, args, user):
        if fid == "flux_bloque":
            raise ConnectionError("logic.azure.com : DNS non résolu")
        sent.append((fid, args, user))
        return {"demande_id": "x" * 32}
    ac = AC.ActionCenter(data, T, dc, {"tache": AC.internal_executor, "notification": AC.internal_executor,
                                       "flux": AC.flux_executor(flux), "job": AC.job_executor(jobs, {7})})
    return ac, dc, jobs, sent


def _validate(dc, a, who="valideur@sncf.fr"):
    dc.decide(a["decision_id"], who, "validee", may_validate=True)


def test_levels_and_decision_link(env):
    ac, dc, _, _ = env
    n0 = ac.propose(title="Info", kind="notification", level="N0", user="a@sncf.fr")
    assert n0["status"] == "information" and not n0["decision_id"]
    with pytest.raises(ProviderConfigError, match="N4"):
        ac.propose(title="x", kind="tache", level="N4", user="a@sncf.fr")
    with pytest.raises(ProviderConfigError, match="rattachée à une décision"):
        ac.propose(title="x", kind="tache", level="N2", user="a@sncf.fr")
    with pytest.raises(ProviderConfigError):
        ac.execute(n0["action_id"], "a@sncf.fr")
    n3 = ac.propose(title="Lancer le flux", kind="flux", level="N3", user="a@sncf.fr",
                    payload={"flux_id": "flux_ok", "arguments": {"k": 1}})
    d = dc.get(n3["decision_id"])
    assert n3["status"] == "en_attente_validation" and d["write_class"] == "M3" and d["second_regard"]


def test_flux_only_after_validation_and_traced(env):
    ac, dc, _, sent = env
    a = ac.propose(title="Flux", kind="flux", level="N3", user="a@sncf.fr", payload={"flux_id": "flux_ok"})
    with pytest.raises(DataPermissionError, match="non validée"):
        ac.execute(a["action_id"], "a@sncf.fr")
    assert sent == []
    with pytest.raises(DataPermissionError, match="Second regard"):
        dc.decide(a["decision_id"], "a@sncf.fr", "validee", may_validate=True)
    _validate(dc, a)
    with pytest.raises(DataPermissionError, match="identité du demandeur"):
        ac.execute(a["action_id"], "b@sncf.fr")
    r = ac.execute(a["action_id"], "a@sncf.fr")
    assert r["status"] == "executee" and sent == [("flux_ok", {}, "a@sncf.fr")]
    assert [s["etape"] for s in r["trace"]] == ["proposee", "validee", "executee"]
    assert dc.get(a["decision_id"])["status"] == "executee"
    with pytest.raises(DataPermissionError):
        ac.execute(a["action_id"], "a@sncf.fr")                   # pas de double exécution


def test_network_failure_and_refusal_traced(env):
    ac, dc, _, _ = env
    a = ac.propose(title="Flux", kind="flux", level="N3", user="a@sncf.fr", payload={"flux_id": "flux_bloque"})
    _validate(dc, a)
    r = ac.execute(a["action_id"], "a@sncf.fr")
    assert r["status"] == "echec" and "DNS" in r["error"] and r["trace"][-1]["etape"] == "echec"
    b = ac.propose(title="Flux 2", kind="flux", level="N3", user="a@sncf.fr", payload={"flux_id": "autre"})
    dc.decide(b["decision_id"], "v@sncf.fr", "refusee", "hors périmètre", may_validate=True)
    assert ac.sync(b["action_id"])["status"] == "annulee"


def test_job_allowlist(env):
    ac, dc, jobs, _ = env
    ok = ac.propose(title="Job", kind="job", level="N3", user="a@sncf.fr", payload={"job_id": 7, "parameters": {"d": 1}})
    ko = ac.propose(title="Job interdit", kind="job", level="N3", user="a@sncf.fr", payload={"job_id": 8})
    for a in (ok, ko):
        _validate(dc, a)
    assert ac.execute(ok["action_id"], "a@sncf.fr")["status"] == "executee" and jobs.calls == [(7, {"d": 1})]
    r = ac.execute(ko["action_id"], "a@sncf.fr")
    assert r["status"] == "echec" and "liste blanche" in r["error"] and len(jobs.calls) == 1


def test_mission_from_decision_and_promote(env):
    ac, dc, _, _ = env
    d = dc.propose(title="Renforcer le suivi", write_class="M1", requested_by="a@sncf.fr")
    with pytest.raises(ProviderConfigError, match="validée"):
        ac.mission_from_decision(d["decision_id"], "a@sncf.fr", "M")
    dc.decide(d["decision_id"], "a@sncf.fr", "validee")
    m = ac.mission_from_decision(d["decision_id"], "a@sncf.fr", "Mission suivi", "obj", ["Tâche 1", "", "Tâche 2"])
    assert len(m["actions"]) == 2 and ac.missions("a@sncf.fr")[0]["decision_id"] == d["decision_id"]
    t = ac.get(m["actions"][0])
    assert t["level"] == "N2" and t["status"] == "preparee" and t["mission_id"] == m["mission_id"]
    with pytest.raises(DataPermissionError):
        ac.promote(t["action_id"], "b@sncf.fr")
    p = ac.promote(t["action_id"], "a@sncf.fr")
    assert p["level"] == "N3" and p["decision_id"] != d["decision_id"]
    dc.decide(p["decision_id"], "a@sncf.fr", "validee")          # M1 : le demandeur peut valider
    assert ac.execute(p["action_id"], "a@sncf.fr")["status"] == "executee"
    assert len(ac.list("a@sncf.fr", mission_id=m["mission_id"])) == 2 and ac.list("z@sncf.fr") == []
    with pytest.raises(ProviderConfigError, match="Motif"):
        ac.cancel(m["actions"][1], "a@sncf.fr", " ")
    assert ac.cancel(m["actions"][1], "a@sncf.fr", "inutile")["status"] == "annulee"


class Src:
    def __init__(self, pts):
        self.pts = pts

    def fetch(self, cfg, kpi_id, today):
        return KpiData(cfg.kpi(kpi_id), self.pts, SimpleNamespace(source="t.kpi"), {})


def _cfg(rules=()):
    k = {"id": "k1", "label": "Ponctualité", "unit": "%", "grain": "mois", "direction": "hausse"}
    return SimpleNamespace(team_id="T", name="Équipe", kpis=[k], rules=list(rules), forecast={},
                           kpi=lambda i: k if i == "k1" else (_ for _ in ()).throw(KeyError(i)))


def test_cockpit_card_trend_forecast():
    months = [f"2025-{m:02d}" for m in range(1, 13)] + [f"2026-{m:02d}" for m in range(1, 11)]
    pts = [{"period": p, "dimension": "", "value": 90 + i * 0.3} for i, p in enumerate(months)]
    cp = CP.cockpit(_cfg(), Src(pts), dt.date(2026, 11, 15), 3)
    c = cp["kpis"][0]
    assert c["periode"] == "2026-10" and c["tendance"] == "hausse" and len(c["serie"]) == 22
    assert "methode" in c["prevision"] and len(c["prevision"]["points"]) == 3 and c["erreurs"] == []
    assert cp["statut_seuils"] == "validés" and cp["alertes"] == 0
    bad = CP.cockpit(_cfg(), SimpleNamespace(fetch=lambda *a: (_ for _ in ()).throw(RuntimeError("droits"))))
    assert "droits" in bad["kpis"][0]["erreurs"][0]
    assert CP.trend({"a": 1.0}) == "indéterminée" and CP.trend({"a": 100, "b": 100.5}) == "stable"


def test_result_cache_opt05():
    calls = []
    cli = SimpleNamespace(query=lambda s, p=None, row_limit=None: calls.append(s) or {"rows": [len(calls)]})
    now = [0.0]
    c = CP.ResultCache(cli, "a@sncf.fr", ttl=60, clock=lambda: now[0])
    assert c.query("SELECT 1") == c.query("SELECT 1") and len(calls) == 1 and c.hits == 1
    CP.ResultCache(cli, "b@sncf.fr", store=c.store, clock=lambda: now[0]).query("SELECT 1")
    assert len(calls) == 2                                      # jamais partagé entre utilisateurs
    now[0] = 61
    c.query("SELECT 1")
    assert len(calls) == 3


def test_jobs_provider_run_now():
    from backend.providers.databricks_jobs import DatabricksJobsProvider
    seen = []
    api = SimpleNamespace(do=lambda m, p, query=None, body=None: seen.append((m, p, body)) or {"run_id": 9})
    assert DatabricksJobsProvider(api).run_now(5, {"x": 1}) == {"run_id": 9, "job_id": 5}
    assert seen == [("POST", "/api/2.1/jobs/run-now", {"job_id": 5, "job_parameters": {"x": "1"}})]


def test_ui_wiring_l9():
    n = (ROOT / "ui/navigation.py").read_text(encoding="utf-8")
    assert "views/cockpit.py" in n and "views/action_center.py" in n
    s = (ROOT / "ui/state.py").read_text(encoding="utf-8")
    assert "AI_STUDIO_JOB_ALLOWLIST" in s and "def sql_result_cache" in s
