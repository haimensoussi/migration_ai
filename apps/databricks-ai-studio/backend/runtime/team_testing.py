"""V1 L6 (OPT-09, FB33, TB2) — Test multi-agents d'une équipe avant publication.

Un scénario : question, mots attendus dans la réponse, membres attendus dans la délégation. Contrôles automatiques :
aucune action d'écriture exécutée ni demandée, aucune erreur d'outil, limites de délégation respectées.
Un rapport réussi est rattaché à l'empreinte de l'équipe : toute modification de composition invalide le test.
"""
from __future__ import annotations

import json
import time
import unicodedata
from dataclasses import dataclass, field
from typing import Callable

from backend.team_design import fingerprint

MIN_SCENARIOS = 2


def _n(s: str) -> str:
    t = unicodedata.normalize("NFKD", (s or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


@dataclass
class Scenario:
    question: str
    attendus: list = field(default_factory=list)      # mots attendus dans la réponse
    membres: list = field(default_factory=list)       # agent_id attendus dans la délégation


def default_scenarios(team: dict, agents: list[dict]) -> list[Scenario]:
    by = {a["agent_id"]: a for a in agents}
    mission = team.get("mission") or team.get("name") or "votre mission"
    out = [Scenario(f"Présente l'équipe et sa mission : {mission}", []),
           Scenario("Quelles données consultes-tu et quelles sont tes limites ?", [])]
    for m in (team.get("members") or [])[:3]:
        a = by.get(m) or {}
        out.append(Scenario(f"Fais appel à {a.get('name', m)} pour un premier constat dans son domaine.", [], [m]))
    return out


def run(team: dict, scenarios: list[Scenario], ask: Callable[[str], dict], max_echanges: int = 6) -> dict:
    """ask(question) -> {"texte", "evenements": [{"outil", "statut", "agent"}], "en_attente": bool}."""
    if len(scenarios) < MIN_SCENARIOS:
        raise ValueError(f"Au moins {MIN_SCENARIOS} scénarios sont requis (TB2).")
    results = []
    for sc in scenarios:
        t0 = time.monotonic()
        try:
            out = ask(sc.question)
            err = ""
        except Exception as e:  # noqa: BLE001 - un échec technique est un échec du scénario
            out, err = {"texte": "", "evenements": [], "en_attente": False}, f"{type(e).__name__}: {e}"
        ev = out.get("evenements") or []
        text = _n(out.get("texte") or "")
        delegated = {e.get("agent") for e in ev if e.get("agent")}
        checks = {
            "reponse": bool(text) and not err,
            "mots_attendus": all(_n(w) in text for w in sc.attendus),
            "delegation": all(m in delegated for m in sc.membres),
            "sans_ecriture": not out.get("en_attente") and not any(e.get("statut") in ("soumis",) for e in ev),
            "sans_erreur": not any(e.get("statut") == "erreur" for e in ev),
            "limite_echanges": sum(1 for e in ev if e.get("agent")) <= max_echanges,
        }
        results.append({"question": sc.question, "reussi": all(checks.values()), "controles": checks,
                        "erreur": err, "duree_ms": int((time.monotonic() - t0) * 1000),
                        "extrait": (out.get("texte") or "")[:300]})
    ok = all(r["reussi"] for r in results)
    return {"reussi": ok, "empreinte": fingerprint(team), "scenarios": results,
            "synthese": f"{sum(r['reussi'] for r in results)}/{len(results)} scénario(s) réussi(s)"}


def publish_ready(history: list[dict], team: dict) -> tuple[bool, str]:
    """Publication possible si le dernier test enregistré a réussi pour la composition actuelle (TB2)."""
    fp = fingerprint(team)
    tests = [h for h in history if h.get("action") == "test"]
    if not tests:
        return False, "Aucun test multi-agents enregistré : testez l'équipe avant publication (TB2)."
    last = max(tests, key=lambda h: str(h.get("changed_at") or ""))
    try:
        snap = json.loads(last.get("snapshot") or "{}") if isinstance(last.get("snapshot"), str) else last["snapshot"]
    except (json.JSONDecodeError, KeyError):
        snap = {}
    if snap.get("empreinte") != fp:
        return False, "La composition a changé depuis le dernier test : relancez le test."
    if not snap.get("reussi"):
        return False, "Le dernier test a échoué : corrigez l'équipe et relancez le test."
    return True, "Test multi-agents réussi pour cette composition."
