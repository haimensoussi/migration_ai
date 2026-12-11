"""MIG01-MIG03 : WorkforceSpec 2.0 versionnée et réversible, Business Expertise Profile, Business Autonomy (N4 sur
liste fermée, N5 désactivé, budget, idempotence des déclenchements)."""
import datetime as dt
import importlib.util
import pathlib

import pytest

from backend import action_center as AC
from backend.decisions import DecisionCenter
from backend.eia import autonomy as au
from backend.eia import contracts as c
from backend.eia import expertise as ex
from backend.eia import mesh_architect as ma
from backend.eia import workforce_spec as ws
from backend.eia import workforce_versions as wv
from backend.eia.store import EiaRepository, MemoryEiaStore
from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.providers.memory_data import InMemoryDataProvider, MemoryDatabase
from tools.catalog import BUILTIN_TOOLS

ROOT = pathlib.Path(__file__).resolve().parents[1]
KNOWN = {t.tool_id for t in BUILTIN_TOOLS}
T = lambda n: f"dataops_dev.ai_studio.{n}"  # noqa: E731
_s = importlib.util.spec_from_file_location("t_mesh_mig", pathlib.Path(__file__).with_name("test_eia_mesh.py"))
t_mesh = importlib.util.module_from_spec(_s)
_s.loader.exec_module(t_mesh)


def _spec(objectives=()):
    d, cands = t_mesh.sales()
    m = ma.propose_mesh(d, cands, "Horizon")
    a = ma.design_eia(m)
    return d, ws.build(plan_id="p1", discovery=d, mesh=m, eia=a, objectives=objectives)


def _v1(spec):
    old = {**spec, "spec_version": "1.0"}
    old["employes"] = [{k: v for k, v in e.items() if k not in ("fiche_poste", "expertise", "autonomie_profil")}
                       for e in spec["employes"]]
    return old


# ---- MIG01 ---------------------------------------------------------------------------------------------------
def test_triggers_are_unified():
    assert ws.TRIGGERS is c.TRIGGERS and {"objectif", "delegation", "planifie"} <= set(c.TRIGGERS)


def test_spec_v2_has_job_descriptions_and_is_valid():
    _, s = _spec()
    assert s["spec_version"] == "2.0" and ws.validate(s, KNOWN) == []
    mgr = [e for e in s["employes"] if e.get("role") == "manager"]
    assert mgr and all(e["fiche_poste"]["role"] == "AI Manager" for e in mgr)
    assert all(e["fiche_poste"]["template"] == e["template"] for e in s["employes"])


def test_n4_mission_requires_preauthorised_scope_and_n5_is_not_a_level():
    _, s = _spec()
    s["missions"][0]["autonomie"] = "N4"
    assert any("N4 sans périmètre" in e for e in ws.validate(s, KNOWN))
    s["missions"][0]["approbation"] = "préautorisé (liste N4)"
    assert ws.validate(s, KNOWN) == []
    s["missions"][0]["autonomie"] = "N5"
    assert any("hors contrat" in e for e in ws.validate(s, KNOWN))


def test_migration_v1_to_v2_is_lossless_and_reversible():
    _, s = _spec()
    old = _v1(s)
    w, migrated = wv.migrate({"spec": old, "skills": [{"skill_id": "k"}]}, "admin@sncf.fr")
    assert migrated and w["spec"]["spec_version"] == "2.0" and w["skills"] == [{"skill_id": "k"}]
    assert [e["id"] for e in w["spec"]["employes"]] == [e["id"] for e in old["employes"]]
    assert [m["id"] for m in w["spec"]["missions"]] == [m["id"] for m in old["missions"]]
    assert wv.migrate(w, "admin@sncf.fr") == (w, False)                     # idempotente
    back = wv.rollback(w, "admin@sncf.fr")
    assert back["spec"]["spec_version"] == "1.0" and "fiche_poste" not in back["spec"]["employes"][0]


def test_deployed_plan_is_enriched_through_a_prepared_version():
    _, s1 = _spec()
    w = wv.stage(None, s1, "a@sncf.fr")
    assert w["spec"]["statut"] == "active" and w["preparation"] is None
    _, s2 = _spec([{"description": "CA +15 %", "kpi_ref": "ca", "valeur_cible": 115}])
    w = wv.stage(w, s2, "a@sncf.fr")
    assert w["spec"]["fingerprint"] == s1["fingerprint"] and w["preparation"]["statut"] == "preparation"
    bad = {**w, "preparation": {**w["preparation"], "employes": []}}
    with pytest.raises(wv.VersionError, match="non conforme"):
        wv.activate(bad, "a@sncf.fr", KNOWN)
    w = wv.activate(w, "a@sncf.fr", KNOWN)
    assert w["spec"]["fingerprint"] == s2["fingerprint"] and w["historique"][0]["fingerprint"] == s1["fingerprint"]
    assert wv.rollback(w, "a@sncf.fr")["spec"]["fingerprint"] == s1["fingerprint"]


# ---- MIG02 ---------------------------------------------------------------------------------------------------
def test_expertise_separates_facts_hypotheses_and_expert_validation():
    d, s = _spec()
    emp = next(e for e in s["employes"] if e["kpi"] and e["contexte"]["tables"])
    k0 = emp["kpi"][0]
    prof = ex.build_profile(emp, discovery=d, kpi_defs={k0: {"label": "CA HT", "exclusions": ["annulées"]}},
                            knowledge=[{"titre": "Procédure remises", "extrait": "Remise max 10 %", "source": "doc"}],
                            constraints=["Aucune remise > 10 %"])
    assert prof["couverture"]["donnees"] and prof["couverture"]["semantique"] and prof["couverture"]["contraintes"]
    sem = {i["cle"]: i["statut"] for i in prof["items"] if i["section"] == "semantique"}
    assert sem[k0] == "confirme"
    others = [k for k, st in sem.items() if st == "hypothese"]
    assert prof["maitrise"] is (not others)
    if others:
        assert any(q["cle"] == others[0] for q in prof["lacunes"])
        prof = ex.decide(prof, "semantique", others[0], "valide_expert", "expert@sncf.fr", valeur={"definition": "x"})
    for k in others[1:]:
        prof = ex.decide(prof, "semantique", k, "valide_expert", "expert@sncf.fr")
    assert prof["maitrise"] and not [q for q in prof["lacunes"] if q["section"] == "semantique"]
    block = ex.context_block(prof)
    assert block.index("confirmées") < block.index("Remise max") < block.index("Hypothèses")
    with pytest.raises(ex.ExpertiseError, match="Motif"):
        ex.decide(prof, "semantique", k0, "rejete", "expert@sncf.fr")


def test_expertise_gaps_become_decision_center_questions():
    class DC:
        calls = []

        def propose(self, **kw):
            self.calls.append(kw)
            return {"decision_id": f"D{len(self.calls)}"}
    prof = ex.build_profile({"id": "e1", "contexte": {"tables": []}, "kpi": ["marge"], "capacites": []})
    ids = ex.ask_experts(prof, DC(), "hakim@sncf.fr")
    assert ids and all(k["write_class"] == "M1" and k["kind"] == "QUESTION" for k in DC.calls)


# ---- MIG03 ---------------------------------------------------------------------------------------------------
def test_policy_n4_closed_list_n5_disabled_and_irreversible_refused():
    with pytest.raises(au.AutonomyError, match="réversibles"):
        au.Policy.from_config({"n4": ["job:*"]})
    p = au.Policy.from_config({"n4": [{"type": "notification", "action": "alerte_ecart"}]})
    assert p.authorize("N4", "notification", "alerte_ecart")["execute"]
    with pytest.raises(au.AutonomyError, match="hors de la liste"):
        p.authorize("N4", "notification", "autre")
    with pytest.raises(au.AutonomyError, match="interdite en N4"):
        p.authorize("N4", "job", "x")
    with pytest.raises(au.AutonomyError, match="N5"):
        p.authorize("N5", "tache")
    assert p.level_for("N4", "job") == "N3" and p.level_for("N4", "notification", "alerte_ecart") == "N4"


def test_budget_and_delegation_limits_stop_runaway_work():
    b = au.Budget({"missions_par_tick": 2, "profondeur_delegation": 1})
    b.consume("missions")
    b.consume("missions")
    with pytest.raises(au.AutonomyError, match="missions_par_tick"):
        b.consume("missions")
    with pytest.raises(au.AutonomyError, match="Délégation"):
        b.check_delegation(2)


def test_autonomy_profile_has_no_invented_threshold():
    _, s = _spec()
    e = s["employes"][0]
    prof = au.profile(e, s, au.Policy())
    assert prof["seuils"] == [] and prof["n5"] == "désactivé" and set(prof["niveaux"].values()) <= set(ws.AUTONOMY)


def test_tick_ledger_is_idempotent_exclusive_and_recovers_stale_locks():
    clock = {"t": "2026-12-11 08:00:00"}
    repo = EiaRepository(MemoryEiaStore(), clock=lambda: clock["t"])
    led = au.TickLedger(repo, stale_minutes=60)
    now = dt.datetime(2026, 12, 11, 8, 5)
    key = "autopilot:p1:obj-1:" + led.slot(now)
    assert led.claim(key, "job", now) and not led.claim(key, "job", now)          # exécution concurrente refusée
    later = dt.datetime(2026, 12, 11, 9, 30)
    clock["t"] = "2026-12-11 09:30:00"
    assert led.state(key, later) == "perime" and led.claim(key, "job", later)      # reprise après crash
    led.done(key, "job", {"statut": "ok"})
    assert led.state(key, later) == "termine" and not led.claim(key, "job", later)  # une seule exécution par créneau


@pytest.fixture
def ac_env():
    db = MemoryDatabase()
    for f in ("decision_schema.sql", "action_center_schema.sql"):
        p = ROOT / "database" / f
        if p.exists():
            db.load_script(p.read_text(encoding="utf-8"))
    db.grant("app", "dataops_dev.ai_studio.*")
    data = InMemoryDataProvider(db, "app")
    dc = DecisionCenter(data, T)
    sent = []
    ex_ = {"tache": AC.internal_executor, "notification": lambda a, u: sent.append(a["title"]) or {"envoye": True},
           "job": AC.job_executor(None, {7})}
    return data, dc, ex_, sent


def test_action_center_without_policy_keeps_n4_closed(ac_env):
    data, dc, ex_, _ = ac_env
    ac = AC.ActionCenter(data, T, dc, ex_)
    with pytest.raises(ProviderConfigError, match="N4"):
        ac.propose(title="x", kind="notification", level="N4", user="a@sncf.fr")
    with pytest.raises(ProviderConfigError, match="N5"):
        ac.propose(title="x", kind="notification", level="N5", user="a@sncf.fr")


def test_action_center_executes_allowed_n4_and_blocks_forbidden_actions(ac_env):
    data, dc, ex_, sent = ac_env
    pol = au.Policy.from_config({"n4": [{"type": "notification", "action": "alerte_ecart"}]})
    ac = AC.ActionCenter(data, T, dc, ex_, n4_policy=pol)
    a = ac.propose(title="Écart CA", kind="notification", level="N4", user="a@sncf.fr",
                   payload={"action": "alerte_ecart"})
    assert a["status"] == "executee" and sent == ["Écart CA"]
    assert [t["etape"] for t in a["trace"]] == ["preautorisee_n4", "executee"]
    assert dc.get(a["decision_id"])["status"] == "executee"                     # tracé dans la boîte unique
    for kind, action in (("job", "x"), ("notification", "autre")):
        with pytest.raises(DataPermissionError):
            ac.propose(title="interdit", kind=kind, level="N4", user="a@sncf.fr", payload={"action": action, "job_id": 7})
    assert sent == ["Écart CA"]                                                  # rien d'autre n'est parti
