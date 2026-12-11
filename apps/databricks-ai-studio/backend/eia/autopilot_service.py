"""MIG06 — Adaptateurs de l'autopilote vers l'existant (aucune logique métier ici).

* kpi_fetcher : valeurs réelles d'un KPI par la requête de la configuration d'équipe (tools.eia_kpi_tools.fetch_kpi :
  lecture seule, tables autorisées, identité de l'appelant, mois incomplets exclus) ; le modèle ne fournit aucun SQL.
* job_verifier : état final d'un run de job (API Jobs 2.1 via JobsProvider) ; un run non terminé reste à vérifier,
  seul un run SUCCESS vaut preuve L3.
* policy_from_env : politique d'autonomie lue dans AI_STUDIO_N4_POLICY (JSON) ; absente = N4 fermé.
"""
from __future__ import annotations

import json
import os
from typing import Any, Callable

from backend.eia import autonomy as au
from backend.eia import kpi as K

RUNNING = ("PENDING", "QUEUED", "RUNNING", "TERMINATING", "BLOCKED", "WAITING_FOR_RETRY")


def kpi_fetcher(ctx: Any, team_id: str) -> Callable[[str], dict]:
    from tools.eia_kpi_tools import _team, fetch_kpi
    cfg = _team(team_id)

    def fetch(kpi_id: str) -> dict:
        _kdef, points, _ev, _notes = fetch_kpi(ctx, cfg, kpi_id, "autopilot")
        return K.by_dimension(points)
    return fetch


def job_verifier(jobs: Any) -> Callable[[dict], dict]:
    def check(result: dict) -> dict:
        rid = (result or {}).get("run_id")
        if not rid or jobs is None or not hasattr(jobs, "get_run"):
            return {"ok": False, "etat": "aucun run vérifiable"}
        r = jobs.get_run(int(rid)) or {}
        st = r.get("state") or {}
        life, res = st.get("life_cycle_state"), st.get("result_state")
        if life in RUNNING:
            return {"ok": False, "en_cours": True, "etat": life, "run_id": rid}
        return {"ok": res == "SUCCESS", "etat": res or life or "inconnu", "run_id": rid,
                "run_page_url": r.get("run_page_url", "")}
    return check


def policy_from_env(env: dict | None = None) -> au.Policy | None:
    raw = (env if env is not None else os.environ).get("AI_STUDIO_N4_POLICY", "").strip()
    if not raw:
        return None
    try:
        cfg = json.loads(raw)
    except ValueError as e:
        raise au.AutonomyError(f"AI_STUDIO_N4_POLICY invalide : {e}") from e
    return au.Policy.from_config(cfg)


def autopilot_principals(env: dict | None = None) -> set[str]:
    """Principaux techniques (service principal du job planifié) autorisés à appeler la route tick sans être
    propriétaires du plan. Vide par défaut : seul le propriétaire déclenche. Le tick ne modifie jamais la spec."""
    raw = (env if env is not None else os.environ).get("AI_STUDIO_AUTOPILOT_PRINCIPALS", "")
    return {x.strip().lower() for x in raw.replace(";", ",").split(",") if x.strip()}


def job_allowlist(env: dict | None = None) -> set[int]:
    raw = (env if env is not None else os.environ).get("AI_STUDIO_JOB_ALLOWLIST", "")
    return {int(x) for x in raw.replace(";", ",").split(",") if x.strip().isdigit()}
