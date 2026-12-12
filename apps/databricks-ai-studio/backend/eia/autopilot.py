"""MIG05/MIG06 — HAKIM Enterprise Autopilot : pilotage proactif des objectifs par l'AI Workforce.

Aucun nouveau moteur ni runtime : réutilise objectives (mesure, décomposition), forecast, simulation, deliverables
(registre versionné), Action Center (N3 après validation, N4 sur liste fermée) et autonomy (budget, verrou de créneau).
Cycle appliqué à chaque objectif VALIDÉ par un humain, sans question de l'utilisateur :
CAPTER (mesure) -> COMPRENDRE (diagnostic par dimension) -> PRÉDIRE (projection) -> ARBITRER (scénarios, leviers)
-> DÉCIDER (plan d'action, décision humaine) -> EXÉCUTER (action validée, vérifiée : L3) -> APPRENDRE (bilan).
Chaque étape est portée par l'AI Employee qui détient la capacité (objectives.decompose) ; l'AI Manager de l'équipe
consolide pour HAKIM. Un texte de modèle n'est jamais une preuve : les livrables sont des calculs (L1), des
préparations (L2) ou des actions réellement exécutées et vérifiées (L3). Erreur technique et écart métier sont
distincts : une erreur clôt le créneau en échec tracé, un écart déclenche la mission.
"""
from __future__ import annotations

import copy
import datetime as dt
import math
from typing import Any, Callable, Iterable

from backend.eia import autonomy as au
from backend.eia import deliverables as dl
from backend.eia import forecast as F
from backend.eia import objectives as ob
from backend.eia import simulation as sim
from backend.eia.kpi import month_add

Fetch = Callable[[str], dict]            # kpi_id -> {dimension: {AAAA-MM: valeur}} ("" = global), données réelles
Verifier = Callable[[dict], dict]         # résultat d'exécution -> {"ok": bool, "etat": ..., ...}
N4_ALERT = "alerte_ecart"


class AutopilotError(RuntimeError):
    pass


def actions_key(plan_id: str, oid: str) -> str:
    return f"autopilot:{plan_id}:{oid}:actions"


def validate_objective(spec: dict, oid: str, by: str, now: str = "") -> dict:
    """Décision humaine : seul un objectif validé est piloté par l'autopilote (copie de la spec)."""
    s = copy.deepcopy(spec)
    o = next((x for x in s["objectifs"] if x["id"] == oid), None)
    if o is None:
        raise AutopilotError(f"Objectif inconnu : {oid}")
    if o.get("origine") != "saisi":
        raise AutopilotError("Seul un objectif saisi par un humain peut être validé (aucune cible déduite).")
    o.update(statut="valide", valide_par=by, valide_le=now or dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"))
    return s


class _Run:
    """Production des livrables d'une exécution, chacun par l'employé porteur de la capacité."""

    def __init__(self, plan: dict, registry: Any, user: str, wk: str, now: dt.datetime, budget: au.Budget,
                 plan_id: str = ""):
        self.by_cap = {m["capacite"]: (m, d) for m, d in zip(plan["missions"], plan["livrables"])}
        self.plan, self.registry, self.user, self.wk, self.now, self.budget = plan, registry, user, wk, now, budget
        self.plan_id = plan_id                              # A1 : livrables rattachés au plan (Workspace)
        self.steps: list[dict] = []
        self.out: dict[str, dict] = {}

    def produce(self, cap: str, result: dict, proof: str = "L1", hypotheses: Iterable[str] = (),
                sources: Iterable[str] = ()) -> dict | None:
        found = self.by_cap.get(cap)
        if not found:
            self.steps.append({"capacite": cap, "statut": "non_couvert", "raison": "aucun AI Employee porteur"})
            return None
        m, c = found
        deps = [self.out[x]["id"] for x in self.out]
        rec = dl.make_record({**c, "sources": list(sources) or list(c.get("sources") or []), "dependances": deps},
                             result, proof=proof, producer=m["employe"], assumptions=hypotheses, now=self.now,
                             plan_id=self.plan_id)
        if self.registry is not None:
            rec = self.registry.publish_version(rec, self.user, self.wk, "workspace" if self.wk else "prive",
                                                workspace_keys=[self.wk] if self.wk else None)
        self.out[cap] = rec
        self.steps.append({"etape": m["etape"], "capacite": cap, "employe": m["employe"], "mission": m["id"],
                           "livrable": c["id"], "version": rec.get("version"), "preuve": proof,
                           "ref": rec.get("ref", ""), "statut": "produit"})
        return rec


def _split(o: dict, series: dict[str, float]) -> tuple[str, int]:
    """Dernier mois réel et nombre de mois à prévoir jusqu'à la fin de la période cible."""
    last = max(series)
    n, p = 0, last
    while p < o["cible_fin"]:
        p = month_add(p, 1)
        n += 1
    return last, n


def _forecast(series: dict[str, float], horizon: int, metric: str):
    periods = sorted(series)
    return F.forecast(periods, [series[p] for p in periods], horizon, metric=metric)


def _diagnostic(o: dict, dims: dict[str, dict[str, float]], last: str) -> list[dict]:
    """Contribution de chaque segment : période cible écoulée vs mêmes mois un an plus tôt (données réelles)."""
    months, p = [], o["cible_debut"]
    while p <= min(last, o["cible_fin"]):
        months.append(p)
        p = month_add(p, 1)
    out = []
    for d, s in dims.items():
        if not d:
            continue
        cur = sum(s.get(m, 0.0) for m in months)
        prev = sum(s.get(month_add(m, -12), 0.0) for m in months)
        out.append({"segment": d, "actuel": round(cur, 2), "an_precedent": round(prev, 2),
                    "variation": round(cur - prev, 2), "variation_pct": round((cur - prev) / prev * 100, 2) if prev else None})
    return sorted(out, key=lambda x: x["variation"])


def _scenarios(o: dict, fc_points: list[dict], m: dict) -> tuple[dict | None, dict]:
    """Scénarios d'effort sur les mois restants ; l'effort nécessaire est CALCULÉ depuis l'écart (pas une hypothèse métier)."""
    fc_total = sum(p["valeur"] for p in fc_points)
    if not fc_points or fc_total <= 0 or m["ecart"] is None:
        return None, {"raison": "aucun mois restant à simuler"}
    # arrondi SUPÉRIEUR au centième : un effort arrondi vers le bas laisserait la cible manquée de quelques unités
    need = math.ceil(max(0.0, -m["ecart"]) / fc_total * 100 * 100 - 1e-9) / 100
    start = fc_points[0]["periode"]
    lib = "Effort sur les mois restants, calculé à partir de l'écart (à valider par le métier)"
    scen = [{"nom": "Tendance actuelle", "hypotheses": [{"libelle": "Aucun effort supplémentaire", "variation_pct": 0,
                                                          "a_partir_de": start}]},
            {"nom": "Mi-parcours", "hypotheses": [{"libelle": lib, "variation_pct": round(min(need / 2, 1000), 2),
                                                    "a_partir_de": start}]},
            {"nom": "Atteinte de la cible", "hypotheses": [{"libelle": lib, "variation_pct": round(min(need, 1000), 2),
                                                             "a_partir_de": start}]}]
    return scen, {"effort_necessaire_pct": round(need, 2), "atteignable_par_effort_borne": need <= 1000}


def run_objective(spec: dict, objective: dict, *, fetch: Fetch, user: str, now: dt.datetime, ledger: au.TickLedger,
                  policy: au.Policy, budget: au.Budget, registry: Any = None, action_center: Any = None,
                  job_action: dict | None = None, workspace_key: str = "", slot_every: str = "jour",
                  verifier: Verifier | None = None) -> dict:
    o = ob.normalize(objective)
    key = f"autopilot:{spec['plan_id']}:{o['id']}:{ledger.slot(now, slot_every)}"
    if o["statut"] != "valide":
        return {"objectif": o["id"], "statut": "ignore", "raison": "objectif non validé par un humain"}
    budget.consume("missions")                          # une mission d'objectif par créneau, bornée par la politique
    if not ledger.claim(key, user, now):
        return {"objectif": o["id"], "statut": "deja_traite", "cle": key, "etat": ledger.state(key, now)}
    plan = ob.decompose(o, spec)
    run = _Run(plan, registry, user, workspace_key, now, budget, plan_id=spec.get("plan_id") or "")
    res: dict = {"objectif": o["id"], "cle": key, "declencheur": "planifie", "manager": plan["manager"],
                 "non_couvert": plan["non_couvert"], "actions": [], "appels_modele": 0}
    try:
        res["suivi"] = follow_up(spec, o, fetch=fetch, user=user, now=now, ledger=ledger, run=run,
                                 action_center=action_center, policy=policy, verifier=verifier)
        data = fetch(o["kpi_ref"])
        series = data.get("") or {}
        if not series:
            raise AutopilotError(f"Aucune donnée réelle pour le KPI {o['kpi_ref']}")
        last, horizon = _split(o, series)
        fr = _forecast(series, min(horizon, 12), o["kpi_ref"]) if horizon > 0 else None
        fc_points = [{"periode": p.period, "valeur": p.value} for p in fr.forecast.points
                     if p.period <= o["cible_fin"]] if fr else []
        m = ob.measure(o, series, fc_points, last_complete=last)                                # CAPTER
        run.produce("monitoring", m, sources=[o["kpi_ref"]])
        res["mesure"] = m
        if not m["ecart_detecte"]:
            res["statut"] = "sous_controle" if m["statut"] != "projection_incomplete" else "projection_incomplete"
            return _close(res, run, ledger, key, user, plan, registry, workspace_key, now)
        dims = {}                                                                                # COMPRENDRE
        for kd in o["kpi_dimensions"]:
            dims.update({f"{kd}:{d}": s for d, s in fetch(kd).items() if d})
        diag = _diagnostic(o, dims, last)
        run.produce("analytics", {"ecart": m["ecart"], "segments_en_recul": [d for d in diag if d["variation"] < 0][:5],
                                  "segments_en_progression": [d for d in diag if d["variation"] > 0][-5:],
                                  "methode": "période cible écoulée vs mêmes mois N-1 (données réelles)"},
                    sources=o["kpi_dimensions"])
        if fr:                                                                                   # PRÉDIRE
            f = fr.forecast
            run.produce("prediction", {"methode": f.method, "fiable": f.reliable, "erreur_test_pct": f.backtest_error_pct,
                                       "note": f.reliability_note, "points": fc_points, "projection": m["projection"]},
                        hypotheses=list(f.assumptions))
        scen, info = _scenarios(o, fc_points, m)                                                 # ARBITRER
        chosen = None
        if scen:
            s = sim.simulate(sorted(series), [series[p] for p in sorted(series)], len(fc_points), scen,
                             metric=o["kpi_ref"])
            for x in s["scenarios"]:
                for h in x["hypotheses"]:
                    h["origine"] = "deduit" if h["variation_pct"] else "saisi"
                x["projection_objectif"] = round(m["reel"]["valeur"] + x["total"], 2)
                x["atteint"] = x["projection_objectif"] >= m["cible"] - 0.01
            chosen = next((x["nom"] for x in s["scenarios"] if x["atteint"]), None)
            run.produce("simulation", {**info, "scenarios": [{k: x[k] for k in ("nom", "hypotheses", "total",
                                                                                 "projection_objectif", "atteint")}
                                                            for x in s["scenarios"]],
                                       "scenario_minimal_atteignant": chosen,
                                       "nature": "Comparaison de scénarios (pas un solveur) ; " + sim.NATURE},
                        hypotheses=[s["reference"]["note"] or ""])
        levers = [d for d in diag if d["variation"] > 0][-3:][::-1]
        recover = [d for d in diag if d["variation"] < 0][:3]
        run.produce("growth", {"leviers_a_amplifier": levers, "segments_a_reconquerir": recover,
                               "base": "segments réels classés par variation", "limite": "aucun lien causal démontré"},
                    sources=o["kpi_dimensions"])
        owner = (run.by_cap.get("action") or ({"employe": plan["manager"]}, None))[0]["employe"]   # DÉCIDER
        actions = ([{"action": f"Reconquête du segment {d['segment']}", "porteur": owner, "niveau": "N3",
                     "statut": "a_decider", "base": d} for d in recover]
                   + [{"action": f"Amplifier le segment {d['segment']}", "porteur": owner, "niveau": "N3",
                       "statut": "a_decider", "base": d} for d in levers])
        if info.get("effort_necessaire_pct") is not None:
            actions.insert(0, {"action": f"Effort de +{info['effort_necessaire_pct']} % sur les mois restants",
                               "porteur": owner, "niveau": "N3", "statut": "a_decider", "base": chosen})
        run.produce("action", {"plan": actions, "validation": "décision humaine requise (Decision Center)"}, proof="L2")
        if any(f.get("statut") == "executee" for f in res["suivi"]):
            res["actions_differees"] = "action exécutée ce créneau : effet à mesurer avant toute nouvelle décision"
        elif action_center is not None:
            res["actions"] += _act(action_center, policy, budget, ledger, spec, o, m, user, workspace_key, job_action)
        res["statut"] = "ecart_traite"
        return _close(res, run, ledger, key, user, plan, registry, workspace_key, now)
    except au.AutonomyError as e:                       # garde-fou atteint : arrêt tracé, pas une erreur technique
        res.update(statut="arrete_par_garde_fou", raison=str(e))
        return _close(res, run, ledger, key, user, plan, registry, workspace_key, now)
    except Exception as e:  # noqa: BLE001 - erreur technique, distincte d'un écart métier
        ledger.fail(key, user, f"{type(e).__name__}: {e}")
        return {**res, "statut": "erreur_technique", "erreur": f"{type(e).__name__}: {e}", "etapes": run.steps}


def _act(ac: Any, policy: au.Policy, budget: au.Budget, ledger: au.TickLedger, spec: dict, o: dict, m: dict,
         user: str, wk: str, job_action: dict | None) -> list[dict]:
    out = []
    evs = ledger.repo.events(actions_key(spec["plan_id"], o["id"]))
    closed = {_pl(e).get("action_id") for e in evs if e.get("event_type") == "action_close"}
    still_open = [_pl(e).get("action_id") for e in evs if e.get("event_type") == "action_proposee"
                  and _pl(e).get("action_id") not in closed]
    if still_open:                    # une décision est déjà en attente : pas de nouvelle alerte ni de doublon de décision
        return [{"action_id": a, "niveau": "N3", "statut": "deja_proposee"} for a in still_open]
    title = f"Écart sur l'objectif {o['description'] or o['id']} : {m['ecart']} ({m['ecart_pct']} %)"
    if policy.level_for("N4", "notification", N4_ALERT) == "N4":       # N4 : alerte interne préautorisée
        budget.consume("actions_n4")
        a = ac.propose(title=title, kind="notification", level="N4", user=user, workspace_key=wk,
                       payload={"action": N4_ALERT, "objectif": o["id"], "ecart": m["ecart"]})
        out.append({"action_id": a["action_id"], "niveau": "N4", "statut": a["status"]})
    if job_action:                                                        # N3 : job autorisé après validation
        a = ac.propose(title=f"Exécuter {job_action.get('nom') or 'le job'} pour l'objectif {o['id']}", kind="job",
                       level="N3", user=user, workspace_key=wk,
                       payload={"job_id": job_action["job_id"], "parameters": job_action.get("parameters") or {},
                                "objectif": o["id"]})
        ledger.repo.log("autopilot", actions_key(spec["plan_id"], o["id"]), "action_proposee", user,
                        {"action_id": a["action_id"], "mesure_avant": {k: m[k] for k in ("ecart", "cible")}
                         | {"projection": m["projection"]["valeur"], "reel": m["reel"]["valeur"]}})
        out.append({"action_id": a["action_id"], "niveau": "N3", "statut": a["status"],
                    "decision_id": a.get("decision_id")})
    return out


def follow_up(spec: dict, o: dict, *, fetch: Fetch, user: str, now: dt.datetime, ledger: au.TickLedger, run: _Run,
              action_center: Any, policy: au.Policy, verifier: Verifier | None = None) -> list[dict]:
    """EXÉCUTER puis APPRENDRE : actions N3 proposées lors d'un créneau précédent ; exécutées une fois validées."""
    if action_center is None:
        return []
    ak = actions_key(spec["plan_id"], o["id"])
    evs = ledger.repo.events(ak)
    closed = {_pl(e).get("action_id") for e in evs if e.get("event_type") == "action_close"}
    waiting = {_pl(e).get("action_id"): _pl(e) for e in evs if e.get("event_type") == "action_a_verifier"}
    out = []
    for e in evs:
        if e.get("event_type") != "action_proposee":
            continue
        p = _pl(e)
        aid = p.get("action_id")
        if not aid or aid in closed:
            continue
        if aid in waiting:                              # déjà exécutée : vérification de l'état final seulement
            status, result = "executee", waiting[aid].get("resultat") or {}
        else:
            a = action_center.sync(aid, user)
            if a["status"] == "annulee":
                ledger.repo.log("autopilot", ak, "action_close", user, {"action_id": aid, "statut": "refusee"})
                out.append({"action_id": aid, "statut": "refusee_par_humain"})
                continue
            if a["status"] != "validee":
                out.append({"action_id": aid, "statut": a["status"]})
                continue
            a = action_center.execute(aid, a["requested_by"])
            status, result = a["status"], _load(a.get("result_json"))
            if status != "executee":
                result = {**result, "erreur": a.get("error")}
        check = (verifier or _verifier)(result) if status == "executee" else {"ok": False, "etat": result.get("erreur")}
        if check.get("en_cours"):                       # job lancé, état final pas encore connu : revérifié au créneau suivant
            if aid not in waiting:
                ledger.repo.log("autopilot", ak, "action_a_verifier", user, {"action_id": aid, "resultat": result})
            out.append({"action_id": aid, "statut": "executee", "preuve": "en_verification", "verification": check})
            continue
        proof = "L3" if check.get("ok") else "L2"
        run.produce("automation", {"action_id": aid, "statut": status, "resultat": result, "verification": check},
                    proof=proof)
        after = {}
        try:
            series = (fetch(o["kpi_ref"]) or {}).get("") or {}
            if series:
                last, _h = _split(o, series)
                mm = ob.measure(o, series, [], last_complete=last)
                after = {"reel": mm["reel"]["valeur"], "cible": mm["cible"]}
        except (ob.ObjectiveError, ValueError):
            after = {}
        run.produce("evaluation", {"action_id": aid, "avant": p.get("mesure_avant"), "apres": after,
                                   "preuve_execution": proof, "verification": check,
                                   "enseignement": {"texte": "Effet de l'action à mesurer sur les périodes suivantes ; "
                                                             "aucun effet causal attribué automatiquement.",
                                                    "statut": "a_valider"}})
        ledger.repo.log("autopilot", ak, "action_close", user, {"action_id": aid, "statut": status, "preuve": proof})
        out.append({"action_id": aid, "statut": status, "preuve": proof, "verification": check})
    return out


def _pl(e: dict) -> dict:
    v = e.get("payload")
    return v if isinstance(v, dict) else _load(v)


def _load(v: Any) -> dict:
    import json
    if isinstance(v, dict):
        return v
    try:
        return json.loads(v) if v else {}
    except ValueError:
        return {}


def _verifier(result: dict) -> dict:
    """Vérification par défaut : une exécution sans identifiant vérifiable n'est pas une preuve L3."""
    if result.get("result_state") == "SUCCESS" or result.get("verifie") is True:
        return {"ok": True, "etat": result.get("result_state") or "verifie"}
    return {"ok": False, "etat": "non vérifié (aucun état final fourni)", "resultat": result}


def _close(res: dict, run: _Run, ledger: au.TickLedger, key: str, user: str, plan: dict, registry: Any, wk: str,
           now: dt.datetime) -> dict:
    """Consolidation HAKIM / AI Manager : synthèse publiée (L1) puis clôture du créneau."""
    res["etapes"] = run.steps
    res["collaborateurs"] = sorted({s["employe"] for s in run.steps if s.get("employe")})
    res["livrables"] = [s["ref"] or s["livrable"] for s in run.steps if s.get("statut") == "produit"]
    res["decisions_en_attente"] = [a for a in res["actions"] if a["niveau"] == "N3"]
    res["preuves"] = sorted({s["preuve"] for s in run.steps if s.get("preuve")})
    synth = {"id": f"synthese-{res['objectif']}", "nom": f"Synthèse HAKIM — {res['objectif']}", "capacite": "reporting",
             "producteur": plan["manager"] or "HAKIM", "mission": key, "objectif": res["objectif"], "sources": []}
    body = {k: res.get(k) for k in ("statut", "collaborateurs", "livrables", "decisions_en_attente", "preuves",
                                    "non_couvert", "raison")}
    body["mesure"] = {k: (res.get("mesure") or {}).get(k) for k in ("cible", "ecart", "ecart_pct", "statut")}
    rec = dl.make_record(synth, body, proof="L1", producer=synth["producteur"], now=now, plan_id=run.plan_id)
    if registry is not None:
        rec = registry.publish_version(rec, user, wk, "workspace" if wk else "prive", workspace_keys=[wk] if wk else None)
    res["synthese"] = rec.get("ref") or rec["id"]
    ledger.done(key, user, {k: res.get(k) for k in ("statut", "livrables", "actions", "preuves")})
    return res


def tick(specs: Iterable[dict], *, fetch_for: Callable[[dict], Fetch], user: str, ledger: au.TickLedger,
         policy: au.Policy, registry: Any = None, action_center: Any = None, job_action: dict | None = None,
         now: dt.datetime | None = None, workspace_key: str = "", verifier: Verifier | None = None) -> dict:
    """Point d'entrée unique (route tick et job planifié) : tous les objectifs validés des Workforces actives."""
    t = now or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None, microsecond=0)
    budget = au.Budget(policy.limits)
    out = []
    for spec in specs:
        if not spec or spec.get("statut") not in (None, "active"):
            continue
        fetch = fetch_for(spec)
        for o in spec.get("objectifs") or []:
            if o.get("origine") != "saisi":
                continue
            try:
                out.append(run_objective(spec, o, fetch=fetch, user=user, now=t, ledger=ledger, policy=policy,
                                         budget=budget, registry=registry, action_center=action_center,
                                         job_action=job_action, workspace_key=workspace_key, verifier=verifier))
            except au.AutonomyError as e:
                out.append({"objectif": o.get("id"), "statut": "arrete_par_garde_fou", "raison": str(e)})
    return {"declenche_le": t.isoformat(), "par": user, "resultats": out, "budget": budget.used,
            "declenchement_utilisateur": False}
