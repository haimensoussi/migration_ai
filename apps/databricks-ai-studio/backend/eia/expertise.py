"""MIG02 — Business Expertise Profile d'un AI Employee (aucun nouveau moteur, aucune ingestion).

Sources réutilisées : découverte (tables, colonnes, relations), Data Mesh (domaines, KPI), définitions KPI des
configurations d'équipe (eia_kpi : libellé, exclusions, unité), Knowledge Center (passages fournis), Skills
(méthodes et règles), Learning (enseignements), objectifs et contraintes saisis.
Chaque connaissance porte un statut : confirme (lu dans une source), hypothese (déduit ou proposé par le modèle),
valide_expert (décision humaine), rejete. Une hypothèse n'est jamais présentée comme un fait (context_block).
Les lacunes deviennent des questions aux experts, posées par HAKIM via le Decision Center.
"""
from __future__ import annotations

import datetime as dt
from typing import Any, Iterable

SECTIONS = ("donnees", "connaissances", "semantique", "regles", "processus", "experience", "objectifs",
            "contraintes")
STATUS = ("confirme", "hypothese", "valide_expert", "rejete")
REQUIRED = ("donnees", "semantique")          # sans elles, l'employé ne peut pas raisonner sur le métier


class ExpertiseError(ValueError):
    pass


def _item(section: str, cle: str, valeur: Any, statut: str, source: str) -> dict:
    return {"section": section, "cle": str(cle), "valeur": valeur, "statut": statut, "source": source,
            "historique": []}


def _short(name: str) -> str:
    return str(name or "").split(".")[-1].strip("`").lower()


def build_profile(employee: dict, *, discovery: dict | None = None, kpi_defs: dict | None = None,
                  knowledge: Iterable[dict] = (), skills: Iterable[dict] = (), lessons: Iterable[dict] = (),
                  objectives: Iterable[dict] = (), constraints: Iterable[str] = ()) -> dict:
    ctx = employee.get("contexte") or {}
    mine = {_short(t) for t in ctx.get("tables") or []}
    items: list[dict] = []
    for t in (discovery or {}).get("tables") or []:
        if mine and _short(t.get("table")) not in mine:
            continue
        cols = [c.get("nom") for c in t.get("colonnes") or [] if c.get("nom")]
        items.append(_item("donnees", t.get("table"), {"colonnes": cols[:80], "lignes": t.get("lignes")},
                           "confirme", "Data Discovery"))
    for r in (discovery or {}).get("relations") or []:
        a, b = _short(r.get("de") or r.get("source")), _short(r.get("vers") or r.get("cible"))
        if a in mine and b in mine:
            items.append(_item("donnees", f"{a}->{b}", {"cle": r.get("cle") or r.get("colonne")},
                               "confirme" if r.get("origine") != "hypothese" else "hypothese", "Data Discovery"))
    defs = kpi_defs or {}
    for k in employee.get("kpi") or []:
        d = defs.get(k)
        if d:
            items.append(_item("semantique", k, {"libelle": d.get("label"), "unite": d.get("unit", ""),
                                                 "grain": d.get("grain"), "exclusions": list(d.get("exclusions") or []),
                                                 "source": d.get("source") or d.get("table")},
                               "confirme", "définition KPI configurée"))
        else:
            items.append(_item("semantique", k, {"definition": ""}, "hypothese", "Data Mesh (définition à fournir)"))
    caps = set(employee.get("capacites") or [])
    for s in skills:
        if s.get("statut") == "retire" or (caps and s.get("capacite") not in caps):
            continue
        st = "valide_expert" if s.get("statut") == "valide" else "hypothese"
        items.append(_item("processus", s.get("skill_id") or s.get("nom"),
                           {"nom": s.get("nom"), "methodologie": s.get("methodologie")}, st, "Skill"))
        for i, rule in enumerate(s.get("regles") or [], 1):
            items.append(_item("regles", f"{s.get('skill_id')}#{i}", rule, st, "Skill"))
    for kdoc in knowledge:
        items.append(_item("connaissances", kdoc.get("titre") or kdoc.get("source"),
                           {"extrait": str(kdoc.get("extrait") or "")[:500], "source": kdoc.get("source")},
                           "valide_expert" if kdoc.get("valide") else "confirme", "Knowledge Center"))
    for les in lessons:
        items.append(_item("experience", les.get("id") or les.get("titre"), les.get("enseignement") or les,
                           "valide_expert" if les.get("statut") == "valide" else "hypothese", "Learning Center"))
    for o in objectives:
        if o.get("id") in (employee.get("objectifs") or []) or not employee.get("objectifs"):
            items.append(_item("objectifs", o["id"], {"description": o.get("description"), "kpi": o.get("kpi_ref"),
                                                      "cible": o.get("valeur_cible"), "echeance": o.get("echeance")},
                               "confirme" if o.get("origine") == "saisi" else "hypothese", "objectif"))
    for i, c in enumerate(constraints, 1):
        items.append(_item("contraintes", f"c{i}", c, "confirme", "saisi"))
    prof = {"employe": employee["id"], "items": items}
    return {**prof, **_stats(prof)}


def _stats(prof: dict) -> dict:
    live = [i for i in prof["items"] if i["statut"] != "rejete"]
    cov = {s: sum(1 for i in live if i["section"] == s) for s in SECTIONS}
    counts = {s: sum(1 for i in prof["items"] if i["statut"] == s) for s in STATUS}
    return {"couverture": cov, "statuts": counts, "lacunes": gaps({"items": live, "couverture": cov}),
            "maitrise": all(cov[s] for s in REQUIRED)
            and not any(i["section"] == "semantique" and i["statut"] == "hypothese" for i in live)}


def gaps(prof: dict) -> list[dict]:
    """Questions aux experts : sections obligatoires vides, définitions KPI et règles encore hypothétiques."""
    cov = prof.get("couverture") or {}
    out = [{"section": s, "cle": "", "question": f"Quelles sont les {s} de référence pour ce poste ?"}
           for s in REQUIRED if not cov.get(s)]
    for i in prof["items"]:
        if i["statut"] == "hypothese" and i["section"] in ("semantique", "regles"):
            out.append({"section": i["section"], "cle": i["cle"],
                        "question": f"Confirmez-vous la définition de « {i['cle']} » ({i['section']}) ?"})
    return out


def decide(prof: dict, section: str, cle: str, verdict: str, by: str, motif: str = "", valeur: Any = None) -> dict:
    """Décision d'un expert humain : valide_expert (avec valeur corrigée éventuelle) ou rejete (motif obligatoire)."""
    if verdict not in ("valide_expert", "rejete"):
        raise ExpertiseError("Verdict : valide_expert ou rejete.")
    if verdict == "rejete" and not motif.strip():
        raise ExpertiseError("Motif obligatoire pour un rejet.")
    hit = next((i for i in prof["items"] if i["section"] == section and i["cle"] == cle), None)
    if hit is None:
        hit = _item(section, cle, valeur, "hypothese", "expert")
        prof["items"].append(hit)
    hit["historique"].append({"de": hit["statut"], "vers": verdict, "par": by, "motif": motif,
                              "le": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")})
    hit["statut"] = verdict
    if valeur is not None:
        hit["valeur"] = valeur
    prof.update(_stats(prof))
    return prof


def ask_experts(prof: dict, decisions: Any, user: str, workspace_key: str = "", limit: int = 5) -> list[str]:
    """HAKIM pose les questions de lacune au Decision Center (M1, décision humaine) ; renvoie les identifiants."""
    ids = []
    for q in prof.get("lacunes", [])[:limit]:
        d = decisions.propose(title=f"Question métier : {q['question']}"[:300], write_class="M1", requested_by=user,
                              kind="QUESTION", tool_id="expertise:question",
                              args={"employe": prof["employe"], "section": q["section"], "cle": q["cle"]},
                              workspace_key=workspace_key, origin="HAKIM — Business Expertise")
        ids.append(d["decision_id"])
    return ids


def context_block(prof: dict, max_items: int = 40) -> str:
    """Contexte injecté au modèle (LLM First) : faits et hypothèses séparés, rejets exclus."""
    facts = [i for i in prof["items"] if i["statut"] in ("confirme", "valide_expert")][:max_items]
    hyps = [i for i in prof["items"] if i["statut"] == "hypothese"][:max_items]
    fmt = lambda i: f"- [{i['section']}] {i['cle']} : {i['valeur']}"  # noqa: E731
    return "\n".join(["Connaissances confirmées (sources de l'entreprise) :", *map(fmt, facts),
                      "Hypothèses à confirmer (ne pas présenter comme des faits) :", *map(fmt, hyps)])
