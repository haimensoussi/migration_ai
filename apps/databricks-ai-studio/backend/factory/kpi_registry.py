"""V1.1 I5c (S64) — Registre des KPI d'un Workspace (table wf_kpi_registry, compte de service de l'App).

Les KPI candidats de l'organisation liée (déduits de la structure des sources par AG10) sont enregistrés au statut
« a_valider » lors de la liaison. Une nouvelle liaison met à jour la définition sans toucher au statut ni à la
validation déjà décidés. Aucun seuil n'est enregistré : un seuil n'existe qu'après validation métier.
"""
from __future__ import annotations

import datetime as dt
from typing import Callable

from backend.providers.errors import DataNotFound

TABLE = "wf_kpi_registry"
DEFINITION = ("org_ref", "label", "unit", "direction", "table_name", "formula", "sql_text", "grain", "previsible",
              "updated_at")


def _now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


class KpiRegistry:
    def __init__(self, data, table: Callable[[str], str]):
        self.data, self.t = data, table

    def register(self, workspace_id: str, org: dict, actor: str) -> int:
        """Enregistre (ou met à jour) les KPI candidats de l'organisation ; renvoie leur nombre."""
        now = _now()
        rows = [{"workspace_id": workspace_id, "kpi_id": k["id"], "org_ref": org["org_id"],
                 "label": k.get("label") or k["id"], "unit": k.get("unit") or "", "direction": k.get("direction") or "",
                 "table_name": k.get("table") or "", "formula": k.get("formula") or "", "sql_text": k.get("sql") or "",
                 "grain": k.get("grain") or "", "previsible": bool(k.get("previsible")), "status": "a_valider",
                 "created_by": actor, "created_at": now, "updated_at": now}
                for k in org.get("kpi_candidats") or [] if k.get("id")]
        if rows:
            self.data.upsert(self.t(TABLE), rows, keys=["workspace_id", "kpi_id"], update_columns=list(DEFINITION))
        return len(rows)

    def validate_principal(self, workspace_id: str, kpi: dict, actor: str) -> None:
        """C : KPI principal choisi et validé par un humain (statut « valide »), même table, mêmes colonnes."""
        now = _now()
        row = {"workspace_id": workspace_id, "kpi_id": kpi["id"], "org_ref": "", "label": kpi.get("label") or kpi["id"],
               "unit": kpi.get("unit") or "", "direction": kpi.get("direction") or "", "table_name": kpi.get("table") or "",
               "formula": kpi.get("formula") or "", "sql_text": "", "grain": "mois", "previsible": True,
               "status": "valide", "created_by": actor, "created_at": now, "updated_at": now}
        self.data.upsert(self.t(TABLE), [row], keys=["workspace_id", "kpi_id"],
                         update_columns=list(DEFINITION) + ["status"])

    def list(self, workspace_id: str) -> list[dict]:
        try:
            return self.data.query(f"SELECT kpi_id, label, unit, table_name, status, org_ref FROM {self.t(TABLE)} "
                                   f"WHERE workspace_id = :w ORDER BY kpi_id", {"w": workspace_id}).get("rows") or []
        except DataNotFound:
            return []
