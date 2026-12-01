"""V1 L8 (FB60) — Agent Builder : Workspace de rattachement, collections du Knowledge Center, classes d'écriture.

Le rattachement est stocké à part (agent_extensions) : la table des agents et son versionnement ne changent pas.
Les collections attachées sont contrôlées contre les droits de l'auteur (KC5) ; leur usage en exécution par les
agents relève du lot L7b (FB40).
"""
from __future__ import annotations

import json
from typing import Any, Callable, Sequence

from backend import write_classes as WC

CLASS_LABEL = {"L": "Lecture", "T": "Technique", "M1": "Modification simple (tracée)",
               "M2": "Modification gouvernée (tracée)", "M3": "Action engageante (Centre de décisions)"}


def classes(tool_ids: Sequence[str], specs: dict) -> list[dict]:
    """Classe d'écriture de chaque outil de l'agent (écran Agent Builder)."""
    out = []
    for t in tool_ids:
        s = specs.get(t)
        c = WC.classify(s)[0] if s is not None else ("L" if t.startswith("agent:") else "M3")
        out.append({"outil": t, "nom": getattr(s, "name", t), "classe": c, "libelle": CLASS_LABEL.get(c, c)})
    return out


def summary(rows: list[dict]) -> dict:
    worst = max((r["classe"] for r in rows), key=lambda c: ["L", "T", "M1", "M2", "M3"].index(c), default="L")
    return {"classe_max": worst, "libelle": CLASS_LABEL[worst],
            "validation_humaine": worst == "M3", "par_classe": {c: sum(1 for r in rows if r["classe"] == c)
                                                                 for c in CLASS_LABEL if any(r["classe"] == c for r in rows)}}


class AgentExtensions:
    def __init__(self, data: Any, table: Callable[[str], str]):
        self.data, self.t = data, table

    def get(self, agent_id: str) -> dict:
        rows = self.data.query(f"SELECT agent_id, workspace_key, collections, updated_by, updated_at FROM "
                               f"{self.t('agent_extensions')} WHERE agent_id = :a ORDER BY updated_at DESC LIMIT 1",
                               {"a": agent_id})["rows"]
        if not rows:
            return {"agent_id": agent_id, "workspace_key": "", "collections": []}
        r = rows[0]
        try:
            cols = json.loads(r.get("collections") or "[]")
        except ValueError:
            cols = []
        return {"agent_id": agent_id, "workspace_key": r.get("workspace_key") or "", "collections": cols}

    def all(self) -> dict:
        out = {}
        for r in self.data.query(f"SELECT agent_id, workspace_key, collections, updated_at FROM "
                                 f"{self.t('agent_extensions')} ORDER BY updated_at")["rows"]:
            try:
                cols = json.loads(r.get("collections") or "[]")
            except ValueError:
                cols = []
            out[r["agent_id"]] = {"workspace_key": r.get("workspace_key") or "", "collections": cols}
        return out

    def save(self, agent_id: str, workspace_key: str, collections: Sequence[str], user: str,
             visible_collections: Sequence[str], user_workspaces: Sequence[str], agent_owner: str = "",
             admin: bool = False) -> dict:
        if agent_owner and agent_owner.lower() != (user or "").lower() and not admin:
            raise PermissionError("Seul le propriétaire de l'agent (ou un administrateur) modifie ses collections.")
        if workspace_key and workspace_key not in set(user_workspaces):
            raise PermissionError("Rattachement refusé : vous n'êtes pas membre de ce Workspace.")
        bad = [c for c in collections if c not in set(visible_collections)]
        if bad:
            raise PermissionError(f"Collections non accessibles : {', '.join(bad)}")
        cols = sorted(set(collections))
        self.data.execute(f"DELETE FROM {self.t('agent_extensions')} WHERE agent_id = :a", {"a": agent_id})
        self.data.execute(f"INSERT INTO {self.t('agent_extensions')} (agent_id, workspace_key, collections, updated_by, "
                          "updated_at) VALUES (:a, :w, :c, :u, current_timestamp())",
                          {"a": agent_id, "w": workspace_key or "", "c": json.dumps(cols), "u": user})
        return {"agent_id": agent_id, "workspace_key": workspace_key or "", "collections": cols}
