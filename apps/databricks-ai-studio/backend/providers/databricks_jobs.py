"""Couche 4 — R8 : JobsProvider Databricks (API Jobs 2.1) avec le client de l'identité courante.

Mêmes appels qu'avant R8 (tools/job_tools) : GET /api/2.1/jobs/runs/get et /api/2.1/jobs/runs/list.
Aucun client ni jeton créé ici : ``api`` = api_client du WorkspaceClient de l'utilisateur.
"""
from __future__ import annotations

from typing import Any


class DatabricksJobsProvider:
    def __init__(self, api: Any):
        if api is None:
            raise ValueError("DatabricksJobsProvider : client d'API absent.")
        self._api = api

    def get_run(self, run_id: int) -> dict:
        return self._api.do("GET", "/api/2.1/jobs/runs/get", query={"run_id": int(run_id)})

    def list_runs(self, job_id: int, limit: int = 5) -> list[dict]:
        resp = self._api.do("GET", "/api/2.1/jobs/runs/list", query={"job_id": int(job_id), "limit": int(limit)})
        return list(resp.get("runs", []) or [])

    def run_now(self, job_id: int, parameters: dict | None = None) -> dict:
        """V1 L9 (FB62) : déclenchement après validation (liste blanche contrôlée par l'Action Center)."""
        body = {"job_id": int(job_id)}
        if parameters:
            body["job_parameters"] = {str(k): str(v) for k, v in parameters.items()}
        r = self._api.do("POST", "/api/2.1/jobs/run-now", body=body)
        return {"run_id": r.get("run_id"), "job_id": int(job_id)}
