"""EIA Factory L03 — Exécution d'une demande par la workforce minimale (sous supervision HAKIM).

Pour chaque vague du routage (workforce_routing.route), chaque employé traite la mission qui porte la capacité
demandée. Ordre de traitement, du moins coûteux au plus coûteux :
1. validation humaine requise (N2/N3 non approuvée) : rien n'est exécuté, la mission attend ;
2. livrable compatible déjà publié (DeliverableRegistry) : réutilisé, aucun calcul ;
3. même livrable déjà calculé dans cette exécution : dédoublonné ;
4. SkillCompute déterministe avec des entrées fournies : résultat L1, publié au registre ;
5. agent (runner injecté, ex. AgentRuntime) : réponse texte L0, jamais publiée comme livrable produit ;
6. sinon : non exécuté, avec la raison.
Aucune action réelle (L3) n'est déclenchée ici : elle reste du ressort de l'Action Center après validation.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
from typing import Any, Callable, Iterable

from backend.eia import deliverables as dl
from backend.eia import skills_engine as se
from backend.eia import workforce_routing as wr

Runner = Callable[[dict, dict, list[dict]], str]


def _plain(x: Any) -> Any:
    if dataclasses.is_dataclass(x) and not isinstance(x, type):
        return dataclasses.asdict(x)
    if isinstance(x, (list, tuple)):
        return [_plain(v) for v in x]
    if isinstance(x, dict):
        return {k: _plain(v) for k, v in x.items()}
    return x


def _mission_for(spec: dict, emp: str, caps: list[str], domain: str) -> tuple[dict, dict] | None:
    livs = {d["id"]: d for d in spec["livrables"]}
    mine = [m for m in spec["missions"] if m["employe"] == emp and (not domain or m.get("domaine") == domain)]
    for pick in (lambda d: d["capacite"] in caps, lambda d: True):
        for m in mine:
            d = livs.get(m["sortie"])
            if d and pick(d):
                return m, d
    return None


def execute(request: str, spec: dict, *, user: str, workspace_keys: Iterable[str] | None = None,
            registry: dl.DeliverableRegistry | None = None, compute_inputs: dict | None = None,
            runner: Runner | None = None, approvals: Iterable[str] = (), domain: str | None = None,
            workspace_key: str = "", now: dt.datetime | None = None) -> dict:
    """compute_inputs : {capacite: {"compute": id SkillCompute, "args": {...}}} fournis par l'appelant (données lues)."""
    plan = wr.route(request, spec, domain)
    inputs, approved = compute_inputs or {}, set(approvals)
    emps = {e["id"]: e for e in spec["employes"]}
    memo: dict[tuple, dict] = {}
    steps, results = [], {}
    counts = {"appels_modele": 0, "calculs": 0, "reutilisations": 0, "dedoublonnes": 0, "en_attente": 0,
              "non_executes": 0}
    for n, wave in enumerate(plan["vagues"], 1):
        for emp in wave:
            found = _mission_for(spec, emp, plan["capacites"], plan["domaine"])
            if not found:
                continue
            m, d = found
            step = {"vague": n, "employe": emp, "mission": m["id"], "livrable": d["id"], "capacite": d["capacite"]}
            upstream = [results[u] for u in m["entree"].get("livrables_amont") or [] if u in results]
            key = (d["capacite"], d.get("domaine"), tuple(sorted(d.get("sources") or [])))
            if m["autonomie"] in ("N2", "N3") and m["id"] not in approved:
                step.update(statut="en_attente_validation", raison=m.get("approbation") or "validation humaine requise")
                counts["en_attente"] += 1
            elif registry is not None and (hit := registry.find_compatible(d, user, workspace_keys, now)):
                registry.mark_reused(hit["ref"], user, m["id"], now)
                results[d["id"]] = hit
                step.update(statut="reutilise", ref=hit["ref"], preuve=hit["preuve"])
                counts["reutilisations"] += 1
            elif key in memo:
                results[d["id"]] = memo[key]
                step.update(statut="dedoublonne", preuve=memo[key]["preuve"])
                counts["dedoublonnes"] += 1
            elif d["capacite"] in inputs:
                spec_in = inputs[d["capacite"]]
                cid = spec_in["compute"]
                if cid not in se.COMPUTE_BY_CAPABILITY.get(d["capacite"], []):
                    step.update(statut="refuse", raison=f"SkillCompute {cid} non déclarée pour {d['capacite']}")
                    counts["non_executes"] += 1
                else:
                    try:
                        out = _plain(se.resolve_compute(cid)(**(spec_in.get("args") or {})))
                    except Exception as e:  # noqa: BLE001 - erreur technique, distincte d'une anomalie métier
                        step.update(statut="erreur_technique", raison=f"{type(e).__name__}: {e}")
                        counts["non_executes"] += 1
                    else:
                        rec = dl.make_record({**d, "dependances": [u["id"] for u in upstream if "id" in u]},
                                             out if isinstance(out, dict) else {"valeur": out}, proof="L1",
                                             producer=emp, assumptions=spec_in.get("hypotheses") or [], now=now,
                                             plan_id=spec.get("plan_id") or "")
                        if registry is not None:
                            rec["ref"] = registry.publish(rec, user, workspace_key,
                                                          "workspace" if workspace_key else "prive")["ref"]
                        memo[key] = results[d["id"]] = rec
                        step.update(statut="produit", preuve="L1", compute=cid, ref=rec.get("ref", ""))
                        counts["calculs"] += 1
            elif runner is not None and (text := runner(emps[emp], m, upstream)) is not None:
                counts["appels_modele"] += 1
                results[d["id"]] = {"id": d["id"], "preuve": "L0", "texte": text}
                step.update(statut="reponse_texte", preuve="L0", texte=text,
                            raison="réponse de l'agent : non publiée comme livrable produit")
            elif runner is not None:                 # le runner renvoie None : employé sans agent exécutable
                step.update(statut="non_execute", raison="aucun agent déployé et accessible pour cet employé")
                counts["non_executes"] += 1
            else:
                step.update(statut="non_execute", raison="aucune entrée de calcul fournie et aucun agent disponible")
                counts["non_executes"] += 1
            steps.append(step)
    produced = [s for s in steps if s.get("statut") in ("produit", "reutilise", "dedoublonne")]
    return {"demande": request, "routage": plan, "etapes": steps, "compteurs": counts,
            "livrables": {k: v for k, v in results.items() if v.get("preuve") != "L0"},
            "statut": "complet" if steps and len(produced) == len(steps) else "partiel" if produced else "aucun_livrable",
            "superviseur": "HAKIM", "actions_reelles": 0}
