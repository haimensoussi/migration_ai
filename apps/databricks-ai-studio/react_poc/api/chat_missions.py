"""Chat interactif (Interactive Chat Experience) : missions d'un agent, déterministes et génériques.

Le Chat, WORK et le Mission Center partagent le MÊME catalogue (workspace_missions.catalogue sur la WorkforceSpec
active) et le MÊME registre de livrables : ce module ne fait que restreindre et présenter ce catalogue pour l'agent
de la conversation. Aucun titre, statut, bouton ni identifiant n'est produit par le modèle.

Périmètre (règle unique, valable pour tout Workspace) :
  * agent superviseur (AI Manager, chef d'équipe) : missions de ses membres délégués et les siennes ;
  * AI Employee : ses propres missions ;
  * sans agent (HAKIM, page du Workspace) : toutes les missions du Workspace.
"""
from __future__ import annotations

import time
import uuid

# Ordre du cycle opérationnel (étapes de la WorkforceSpec) : sert au tri et aux « prochaines missions ».
ETAPES = ("COORDONNER", "CAPTER", "COMPRENDRE", "PRÉDIRE", "ARBITRER", "EXÉCUTER", "APPRENDRE")
MAX_SUIVANTES = 3


def _rank(m: dict) -> int:
    e = str(m.get("etape") or "").upper()
    return ETAPES.index(e) if e in ETAPES else len(ETAPES)


def title(m: dict) -> str:
    """Titre métier d'une mission : nom du livrable attendu, sinon objectif, sinon identifiant."""
    return str((m.get("livrable") or {}).get("nom") or m.get("objectif") or m.get("id") or "").strip()


def status(m: dict) -> str:
    """Statut déterministe : non_executable, a_lancer, ou validation du dernier livrable (a_valider, valide, rejete)."""
    ex = m.get("executions") or []
    if ex:
        return str(ex[0].get("validation") or "a_valider")
    return "a_lancer" if m.get("executable") else "non_executable"


def scope(cat: dict, agent_id: str | None, sub_ids=()) -> dict | None:
    """Employés et missions visibles pour l'agent de la conversation ; None si l'agent n'est pas dans ce Workspace."""
    emps = list((cat or {}).get("employes") or [])
    subs = {s for s in (sub_ids or []) if s}
    if not agent_id:
        kept, perimetre = emps, "workspace"
    else:
        team = [e for e in emps if e.get("agent") and (e.get("agent") == agent_id or e.get("agent") in subs)]
        mine = [e for e in emps if e.get("agent") == agent_id]
        if subs and team:
            kept, perimetre = team, "equipe"
        elif mine:
            kept, perimetre = mine, "employe"
        else:
            return None
    missions = []
    for e in kept:
        for m in e.get("missions") or []:
            missions.append({**m, "titre": title(m), "statut": status(m), "employe": {
                "id": e.get("id"), "nom": e.get("nom"), "agent": e.get("agent"), "role": e.get("role") or "",
                "statut_agent": e.get("statut_agent")}})
    missions.sort(key=lambda m: (_rank(m), str(m["employe"]["nom"] or ""), m["titre"]))
    return {"perimetre": perimetre, "missions": missions, "principales": principales(missions),
            "compteurs": {"definies": len(missions), "executables": sum(1 for m in missions if m.get("executable")),
                          "executees": sum(1 for m in missions if m.get("executions"))},
            "version_active": bool((cat or {}).get("version_active"))}


def principales(missions: list[dict]) -> list[str]:
    """Affichage compact : une mission par AI Employee (la première exécutable dans l'ordre du cycle)."""
    out, seen = [], set()
    for m in sorted(missions, key=lambda m: (not m.get("executable"), _rank(m))):
        k = m["employe"]["id"]
        if k not in seen:
            seen.add(k)
            out.append(m["id"])
    order = {m["id"]: i for i, m in enumerate(missions)}
    return sorted(out, key=lambda i: order[i])


def suivantes(missions: list[dict], mission_id: str) -> list[str]:
    """Prochaines missions proposées après `mission_id` : étapes suivantes du cycle, exécutables (registre seul)."""
    cur = next((m for m in missions if m["id"] == mission_id), None)
    if cur is None:
        return []
    r = _rank(cur)
    nxt = [m for m in missions if m["id"] != mission_id and m.get("executable") and _rank(m) > r]
    return [m["id"] for m in sorted(nxt, key=_rank)[:MAX_SUIVANTES]]


def seed_followup(sess, agent_id: str, prompt: str, text: str) -> None:
    """Poursuite de la discussion : la conversation Chat avec l'AI Employee repart de la mission exécutée (sa consigne
    et sa réponse), via la route de chat existante (/api/maker/agents/{id}/chat, nouvelle = false)."""
    s = {"conv": uuid.uuid4().hex, "history": [{"role": "user", "content": prompt},
                                               {"role": "assistant", "content": text or ""}],
         "logged": 0, "pending": None}
    sess.values[f"chat:{agent_id}"] = (time.monotonic(), s)
