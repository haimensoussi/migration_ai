"""EIA Factory L03 — Workforce Assessment : 14 dimensions mesurées et portes non compensatoires.

Chaque dimension est un ratio calculé sur la WorkforceSpec (et, si fournis, la découverte, les Skills et le
registre des livrables), avec sa preuve. Aucun score global n'est calculé : une bonne moyenne ne peut pas masquer
une porte en échec. Le verdict ne dépend que des portes :
* bloque : contrat, sécurité, gouvernance ou accès aux données en échec ;
* a_valider : portes bloquantes franchies mais Skills non validées par un humain ;
* pret_a_construire : toutes les portes franchies (la construction reste une décision humaine).
"""
from __future__ import annotations

from typing import Iterable

from backend.eia import workforce_spec as ws

DIMENSIONS = ("donnees", "couverture_run", "couverture_transform", "couverture_grow", "contrats", "tracabilite",
              "gouvernance", "securite", "skills", "reutilisation", "mutualisation", "preuves", "objectifs", "risques")
BLOCKING = ("contrat", "securite", "gouvernance", "donnees")


def _ratio(n: int, d: int) -> float | None:
    return round(100 * n / d, 1) if d else None


def _dim(key: str, n: int, d: int, preuve: str, note: str = "") -> dict:
    return {"dimension": key, "valeur_pct": _ratio(n, d), "numerateur": n, "denominateur": d, "preuve": preuve,
            "note": note or ("non applicable" if not d else "")}


def assess(spec: dict, known_tools: Iterable[str] | None = None, *, discovery: dict | None = None,
           skills: Iterable[dict] = (), skill_journal: Iterable[dict] = (), produced: Iterable[dict] = ()) -> dict:
    known = set(known_tools) if known_tools is not None else None
    errs = ws.validate(spec, known)
    emps, miss, livs = spec["employes"], spec["missions"], spec["livrables"]
    workers = [e for e in emps if e.get("role") != "manager"]
    skills = list(skills)
    journal = list(skill_journal)
    produced = [p for p in produced if p.get("preuve") in ("L1", "L2", "L3")]

    tables = (discovery or {}).get("tables") or []
    t_err = [t.get("table") for t in tables if t.get("erreur")]
    dims = [_dim("donnees", len(tables) - len(t_err), len(tables), "découverte (tables lues sans erreur)",
                 "découverte non fournie" if discovery is None else "")]
    for pillar in ("RUN", "TRANSFORM", "GROW"):
        cov = spec["couverture"].get(pillar) or {}
        tot = sum(len(cov.get(k) or []) for k in ("verifiable", "texte_seulement", "a_construire", "non_couvert"))
        dims.append(_dim(f"couverture_{pillar.lower()}", len(cov.get("verifiable") or []), tot,
                         "capacités à preuve ≥ L1 / capacités du pilier",
                         "texte seulement : " + ", ".join(cov.get("texte_seulement") or []) if cov.get("texte_seulement") else ""))
    dims.append(_dim("contrats", 0 if errs else 1, 1, "ws.validate", "; ".join(errs[:5])))
    objs = livs + emps + spec["objectifs"] + miss
    dims.append(_dim("tracabilite", sum(1 for o in objs if o.get("origine")), len(objs), "objets avec origine "
                     "(decouvert, deduit, hypothese, saisi)"))
    risky = [m for m in miss if m["autonomie"] in ("N2", "N3")]
    gov_ok = [m for m in risky if m.get("approbation") and m["approbation"].startswith(("validation", "décision"))]
    teams_ok = [t for t in spec["equipes"] if t.get("manager")]
    dims.append(_dim("gouvernance", len(gov_ok) + len(teams_ok), len(risky) + len(spec["equipes"]),
                     "missions N2/N3 avec validation humaine + équipes avec manager"))
    unknown = sorted({t for e in emps for t in e.get("outils") or [] if known is not None and t not in known})
    n3 = [m["id"] for m in miss if m["autonomie"] == "N3" and m not in gov_ok]
    dims.append(_dim("securite", 0 if unknown or n3 else 1, 1, "aucun outil inconnu, aucune action N3 sans validation",
                     "; ".join((["outils inconnus : " + ", ".join(unknown)] if unknown else []) +
                               (["N3 sans validation : " + ", ".join(n3)] if n3 else []))))
    valid = {f"{s['skill_id']}@{s['version']}" for s in skills if s.get("statut") == "valide"}
    refs = [r for e in workers for r in e.get("skills") or []]
    dims.append(_dim("skills", sum(1 for r in refs if r in valid), len(refs), "références de Skills validées par un humain",
                     "aucune Skill affectée" if not refs else ""))
    reused = [j for j in journal if j.get("decision") in ("reutilisee", "adaptee")]
    dims.append(_dim("reutilisation", len(reused), len(journal), "Skills réutilisées ou adaptées / Skills résolues"))
    multi = len((spec.get("domaine") or {}).get("domaines") or []) > 1
    dims.append(_dim("mutualisation", sum(1 for e in workers if e.get("mutualise")), len(workers) if multi else 0,
                     "employés partagés entre domaines", "" if multi else "un seul domaine"))
    done = {p.get("id") for p in produced}
    dims.append(_dim("preuves", sum(1 for d in livs if d["id"] in done), len(livs), "livrables produits avec preuve ≥ L1"))
    dims.append(_dim("objectifs", sum(1 for o in spec["objectifs"] if o.get("origine") == "saisi" and
                                      o.get("valeur_cible") is not None), len(spec["objectifs"]),
                     "objectifs saisis avec une cible (les autres sont des hypothèses)"))
    used = sorted({c for e in workers for c in e.get("capacites") or []})
    weak = [c for c in used if ws.capability(c)["statut"] != "disponible"]
    dims.append(_dim("risques", len(used) - len(weak), len(used), "capacités utilisées disponibles / utilisées",
                     "partielles ou à construire : " + ", ".join(weak) if weak else ""))
    assert tuple(d["dimension"] for d in dims) == DIMENSIONS

    gates = [
        {"porte": "contrat", "ok": not errs, "detail": "; ".join(errs[:5])},
        {"porte": "securite", "ok": not unknown and not n3, "detail": dims[7]["note"]},
        {"porte": "gouvernance", "ok": len(gov_ok) == len(risky) and len(teams_ok) == len(spec["equipes"]),
         "detail": "" if len(gov_ok) == len(risky) else "mission N2/N3 sans validation humaine"},
        {"porte": "donnees", "ok": discovery is not None and bool(tables) and not t_err,
         "detail": "découverte non fournie" if discovery is None else ", ".join(map(str, t_err)) or ("" if tables else "aucune table")},
        {"porte": "skills_validees", "ok": bool(refs) and all(r in valid for r in refs),
         "detail": "" if refs else "aucune Skill affectée"},
    ]
    blocked = [g["porte"] for g in gates if g["porte"] in BLOCKING and not g["ok"]]
    verdict = "bloque" if blocked else "a_valider" if not gates[4]["ok"] else "pret_a_construire"
    return {"verdict": verdict, "portes_bloquantes_en_echec": blocked, "portes": gates, "dimensions": dims,
            "score_global": None, "regle": "Verdict non compensatoire : aucune moyenne des dimensions.",
            "spec": f"{spec.get('plan_id')}@v{spec.get('version')}"}
