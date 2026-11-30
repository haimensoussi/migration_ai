"""V1 L5 (FB05, FB06) — Business Skills (vue métier) et Find Skills interne.

Skills SK01-SK09 : propositions de 06_Business_Skills (statut « à valider »), aucune n'est une exigence SNCF Réseau.
Vue métier : Skills visibles, outils masqués. Find Skills : recherche interne (Skills, agents, équipes publiées),
évaluation pertinence / compatibilité / sécurité / coût, proposition argumentée réutiliser / adapter / créer, toujours
soumise à validation (@gouvernance + humain).
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import asdict, dataclass

from backend import provenance
from backend import write_classes as WC


@dataclass(frozen=True)
class Skill:
    skill_id: str
    name: str
    kind: str
    domain: str
    inputs: str
    outputs: str
    origin: str
    declared: str                 # existant | partiel | manquant (fiche)
    tools: tuple[str, ...] = ()


SKILLS: tuple[Skill, ...] = (
    Skill("SK01", "Profiler un référentiel", "Analyse", "Transverse", "Table", "Profil, clés, qualité",
          "AG01, explorer_donnees", "existant", ("list_tables", "describe_table", "get_table_profile")),
    Skill("SK02", "Analyser la fréquentation d'une gare", "Analyse", "Gares", "data_frequentation_gares",
          "Volumes, rang, segment", "execute_sql + KPI", "partiel", ("execute_sql", "eia_kpi")),
    Skill("SK03", "Cartographier un réseau de gares", "Visualisation", "Gares", "data_gares_de_voyageurs", "Carte",
          "render_map", "existant", ("render_map",)),
    Skill("SK04", "Prévoir la fréquentation", "Prédiction", "Gares", "Historique", "Prévision + plage d'erreur",
          "forecast naïf saisonnier", "partiel", ("eia_forecast",)),
    Skill("SK05", "Construire le jumeau d'une gare", "Modélisation", "Jumeau physique", "Référentiel + hypothèses",
          "Modèle paramétré", "À créer", "manquant"),
    Skill("SK06", "Simuler un incident de circulation", "Simulation", "Jumeau physique", "Modèle + scénario",
          "Flux, attente, saturation", "À créer", "manquant"),
    Skill("SK07", "Comparer des scénarios", "Décision", "Transverse", "Résultats", "Tableau comparatif, recommandation",
          "À créer", "manquant"),
    Skill("SK08", "Alerter sur un KPI", "Alerte", "Transverse", "KPI + règle", "Alerte", "alerting", "existant",
          ("eia_kpi", "render_kpi")),
    Skill("SK09", "Contrôler la qualité des données", "Gouvernance", "Transverse", "Règles DQ", "Résultats, anomalies",
          "Chaîne DQ v3", "partiel", ("execute_sql",)),
)
STATUS = {"existant": "Existant", "partiel": "Partiel", "manquant": "Manquant"}


def status(skill: Skill, available_tools: set[str]) -> str:
    """Statut effectif : un outil absent rétrograde la Skill (existant -> partiel -> manquant)."""
    if not skill.tools:
        return "manquant"
    have = sum(t in available_tools for t in skill.tools)
    if have == 0:
        return "manquant"
    if have < len(skill.tools):
        return "partiel"
    return skill.declared


def business_view(available_tools: set[str], profile: str = "metier") -> list[dict]:
    out = []
    for s in SKILLS:
        row = {"id": s.skill_id, "skill": s.name, "type": s.kind, "domaine": s.domain, "entrees": s.inputs,
               "sorties": s.outputs, "statut": STATUS[status(s, available_tools)], "validation": "à valider"}
        if profile != "metier":
            row["outils"] = ", ".join(s.tools) or "—"                    # FB05 : outils masqués en vue métier
        out.append(row)
    return out


def _tok(text: str) -> set[str]:
    t = unicodedata.normalize("NFKD", (text or "").lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    stop = {"de", "des", "du", "la", "le", "les", "un", "une", "et", "a", "au", "aux", "d", "l", "en", "pour", "sur"}
    return {w[:6] for w in re.findall(r"[a-z0-9]+", t) if len(w) > 2 and w not in stop}


def _score(need: set[str], text: str) -> float:
    cand = _tok(text)
    return round(len(need & cand) / max(1, len(need)), 2) if need else 0.0


def _security(tool_ids, specs_by_id: dict) -> str:
    order = ["L", "T", "M1", "M2", "M3"]
    classes = [WC.classify(specs_by_id[t])[0] for t in tool_ids if t in specs_by_id] or ["L"]
    return max(classes, key=order.index)


def find_skills(need: str, available_specs=(), agents=(), teams=(), limit: int = 5) -> dict:
    """Recherche interne et proposition argumentée (réutiliser / adapter / créer), à valider."""
    n = _tok(need)
    by_id = {s.tool_id: s for s in available_specs}
    avail = set(by_id)
    cands = []
    for s in SKILLS:
        sc = _score(n, f"{s.name} {s.kind} {s.domain} {s.inputs} {s.outputs}")
        if sc:
            st = status(s, avail)
            missing = [t for t in s.tools if t not in avail]
            cands.append({"source": "Skill", "id": s.skill_id, "nom": s.name, "pertinence": sc, "statut": st,
                          "compatibilite": round(1 - len(missing) / max(1, len(s.tools)), 2) if s.tools else 0.0,
                          "securite": _security(s.tools, by_id), "cout": len(missing) + (2 if st == "manquant" else 0)})
    for a in agents:
        sc = _score(n, f"{a.get('name', '')} {a.get('description', '')}")
        if sc and a.get("status") == "publie":
            tl = list(a.get("tool_ids") or [])
            cands.append({"source": "Agent", "id": a.get("agent_id"), "nom": a.get("name"), "pertinence": sc,
                          "statut": "existant", "compatibilite": 1.0, "securite": _security(tl, by_id), "cout": 0})
    for t in teams:
        sc = _score(n, f"{t.get('name', '')} {t.get('description', '')}")
        if sc and t.get("status") == "publie":
            cands.append({"source": "Équipe", "id": t.get("team_id"), "nom": t.get("name"), "pertinence": sc,
                          "statut": "existant", "compatibilite": 1.0, "securite": "L", "cout": 0})
    cands.sort(key=lambda c: (-c["pertinence"], c["cout"]))
    best = cands[0] if cands else None
    if best and best["pertinence"] >= 0.5 and best["statut"] == "existant":
        decision, why = "reutiliser", f"{best['source']} « {best['nom']} » couvre le besoin (pertinence {best['pertinence']})."
    elif best and best["pertinence"] >= 0.25 and best["statut"] != "manquant":
        decision, why = "adapter", (f"{best['source']} « {best['nom']} » couvre partiellement le besoin "
                                    f"(pertinence {best['pertinence']}, statut {best['statut']}) : à compléter.")
    else:
        decision, why = "creer", "Aucun existant suffisamment proche : nouvelle Skill à concevoir avec @builder."
    if best and best["securite"] == "M3":
        why += " Action sensible (M3) : second regard requis avant usage."
    return {"besoin": need, "decision_proposee": decision, "argument": why, "candidats": cands[:limit],
            "validation": "à valider par @gouvernance et le responsable métier (VR04)",
            "provenance": provenance.label([f"catalogue interne ({len(cands)} candidat(s))"],
                                           ["Score lexical : la pertinence réelle est à confirmer par un humain"])}


def skill_dict(s: Skill) -> dict:
    return asdict(s)
