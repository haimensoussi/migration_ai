"""V1.1 L11 — Persistance des manifestes via DataProvider (même contrat que les autres dépôts V1).

Écriture append-only : chaque révision est conservée (snapshot), l'état courant est un pointeur. Un rollback
repositionne le pointeur sur une révision existante ; il ne détruit aucune ligne.
"""
from __future__ import annotations

import datetime as dt
import json
import uuid
from typing import Callable

from backend.factory import manifest as M
from backend.factory.engine import FactoryStore
from backend.providers.errors import DataNotFound

TABLES = ("wf_manifests", "wf_workspaces", "wf_journal")


def manifest_from_dict(d: dict) -> M.WorkspaceManifest:
    d = dict(d)
    for k in ("objectives", "sources", "components", "assets"):
        d[k] = tuple(d.get(k) or ())
    for k in ("capabilities", "config"):
        d[k] = tuple(tuple(x) for x in (d.get(k) or ()))
    return M.WorkspaceManifest(**d)


def _now():
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0, tzinfo=None)


class ManifestRepository:
    def __init__(self, data, table: Callable[[str], str]):
        self.data, self.t = data, table

    def write(self, m: M.WorkspaceManifest, action: str, detail: str = "", actor: str = "") -> None:
        now = _now()
        self.data.upsert(self.t("wf_manifests"), [{
            "workspace_id": m.workspace_id, "revision": m.revision, "fingerprint": m.fingerprint(),
            "manifest_json": json.dumps(m.to_dict(), ensure_ascii=False), "created_by": actor or m.owner,
            "created_at": now}], keys=["workspace_id", "revision"], update_columns=["manifest_json", "fingerprint"])
        self.pointer(m, action, detail)

    def pointer(self, m: M.WorkspaceManifest, action: str, detail: str = "") -> None:
        now = _now()
        self.data.upsert(self.t("wf_workspaces"), [{
            "workspace_id": m.workspace_id, "name": m.name, "domain": m.domain, "current_revision": m.revision,
            "status": m.status, "updated_at": now}], keys=["workspace_id"])
        self.data.upsert(self.t("wf_journal"), [{
            "event_id": uuid.uuid4().hex, "workspace_id": m.workspace_id, "revision": m.revision,
            "action": action, "detail": detail[:2000], "at": now}], keys=["event_id"])

    def _rows(self, sql: str, params: dict) -> list[dict]:
        try:
            return self.data.query(sql, params).get("rows") or []
        except DataNotFound:
            return []

    def revisions(self, workspace_id: str) -> list[M.WorkspaceManifest]:
        rows = self._rows(f"SELECT manifest_json FROM {self.t('wf_manifests')} WHERE workspace_id = :w "
                          f"ORDER BY revision", {"w": workspace_id})
        return [manifest_from_dict(json.loads(r["manifest_json"])) for r in rows]

    def current(self, workspace_id: str) -> M.WorkspaceManifest | None:
        rows = self._rows(f"SELECT current_revision FROM {self.t('wf_workspaces')} WHERE workspace_id = :w",
                          {"w": workspace_id})
        if not rows:
            return None
        rev = int(rows[0]["current_revision"])
        return next((m for m in self.revisions(workspace_id) if m.revision == rev), None)

    def workspace_ids(self) -> list[str]:
        return [r["workspace_id"] for r in self._rows(
            f"SELECT workspace_id FROM {self.t('wf_workspaces')} ORDER BY workspace_id", {})]

    def journal(self, workspace_id: str) -> list[dict]:
        return self._rows(f"SELECT revision, action, detail FROM {self.t('wf_journal')} WHERE workspace_id = :w "
                          f"ORDER BY at, revision", {"w": workspace_id})


class PersistentStore(FactoryStore):
    """FactoryStore à écriture directe : mémoire (rapide) + DataProvider (source de vérité au redémarrage)."""

    def __init__(self, repo: ManifestRepository):
        super().__init__()
        self.repo = repo
        for wid in repo.workspace_ids():
            revs = repo.revisions(wid)
            cur = repo.current(wid)
            if cur is not None:
                self.manifests[wid] = cur
                self.history[wid] = [m for m in revs if m.revision < cur.revision]

    def save(self, m, action, detail=""):
        super().save(m, action, detail)
        self.repo.write(m, action, detail)
        return m

    def restore(self, m, reason=""):
        super().restore(m, reason)
        self.repo.pointer(m, "rollback", reason)
        return m
