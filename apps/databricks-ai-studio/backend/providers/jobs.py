"""Couche 3 — R8 : capacité OPTIONNELLE de lecture des exécutions d'ordonnanceur (D1 : API Jobs facultative).

Les réponses gardent la forme d'une exécution (run_id, job_id, run_name, state{...}, start_time, end_time,
run_page_url). Aucun SDK importé ici.
"""
from __future__ import annotations

from typing import Protocol, runtime_checkable


@runtime_checkable
class JobsProvider(Protocol):
    def get_run(self, run_id: int) -> dict: ...

    def list_runs(self, job_id: int, limit: int = 5) -> list[dict]: ...
