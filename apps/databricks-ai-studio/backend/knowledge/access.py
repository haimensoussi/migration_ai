"""V1 L7b (FB38, FB40) — Accès documentaire d'un agent : collections attachées ∩ collections visibles de l'utilisateur.

Règle RK07 : un agent ne voit jamais plus que l'utilisateur qui l'appelle, et jamais hors des collections que son
auteur lui a attachées. Les extraits sont neutralisés (anti-injection) et balisés comme données.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Sequence

from backend.knowledge import guard as KG

KNOWLEDGE_TOOL = "kc_rechercher"
INSTRUCTIONS = ("Tu es un agent documentaire. Pour toute question, appelle kc_rechercher puis réponds uniquement à "
                "partir des extraits, en citant chaque information [document, page]. Sans extrait pertinent, dis que "
                "les documents ne permettent pas de répondre. " + KG.CONSIGNE)


@dataclass
class KnowledgeAccess:
    center: Any
    user: str
    workspace_keys: Sequence[str]
    admin: bool
    attached: Callable[[str], Sequence[str]]      # agent_id -> collections attachées

    def allowed_for(self, agent_id: str) -> list[str]:
        att = set(self.attached(agent_id) or [])
        vis = {c["collection_id"] for c in self.center.visible(self.user, self.workspace_keys, self.admin)}
        return sorted(att & vis)

    def search_for_agent(self, agent_id: str, question: str, k: int = 5) -> dict:
        allowed = self.allowed_for(agent_id)
        if not allowed:
            return {"resultats": [], "collections": [], "message": "Aucune collection attachée à cet agent n'est "
                    "accessible avec vos droits.", "consigne": KG.CONSIGNE}
        res = self.center.search(question, self.user, self.workspace_keys, self.admin, allowed, k=k)
        return balise(res)


def balise(res: dict) -> dict:
    """Résultat transmis au modèle : extraits balisés comme données (L7b)."""
    return {**res, "resultats": [{**r, "extrait": KG.wrap(r["extrait"])} for r in res.get("resultats", [])]}


def preset(name: str, collections: Sequence[str], model: str, handle: str = "") -> tuple[dict, dict]:
    """Knowledge Agent prêt à l'emploi : un seul outil (lecture), instructions de citation et d'anti-injection."""
    meta = {"name": name[:80], "description": f"Répond à partir des collections : {', '.join(collections)} (citations "
            "[document, page]).", "icon": "📚", "category": "Connaissances", "handle": handle, "persona":
            "l'agent documentaire", "tagline": "Je réponds à partir de vos documents, toujours avec la source.",
            "call_examples": ["Que disent les documents sur le budget ?"], "aliases": []}
    cfg = {"model_endpoint": model, "instructions": INSTRUCTIONS, "tool_ids": [KNOWLEDGE_TOOL],
           "knowledge_tables": [], "temperature": 0.0, "max_iterations": 4}
    return meta, cfg
