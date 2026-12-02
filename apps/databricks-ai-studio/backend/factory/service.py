"""V1.1 I3 — Point d'assemblage unique de la Workspace Factory (utilisé par HakimAI et, en I5, par les pages).

Persistance : DataProvider du compte de service de l'App (tables wf_* de dataops_dev.ai_studio).
LLM : aucun par défaut (Python First) ; HakimAI comprend la demande et renseigne les paramètres, la Factory
exécute de façon déterministe. Un LLM peut être fourni pour les rôles WF-AG01 / WF-AG02 (llm_calls.call_model).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

from backend.factory.engine import FactoryEngine, FactoryStore
from backend.factory.persistence import ManifestRepository, PersistentStore
from backend.factory.team import FactoryTeam
from backend.factory.workflows import WorkflowEngine


@dataclass
class FactoryService:
    team: FactoryTeam
    workflows: WorkflowEngine

    @property
    def engine(self) -> FactoryEngine:
        return self.team.engine

    def workspaces(self) -> list[dict]:
        return [{"workspace_id": m.workspace_id, "nom": m.name, "domaine": m.domain, "statut": m.status,
                 "revision": m.revision, "proprietaire": m.owner, "capacites": m.caps()}
                for m in sorted(self.engine.store.manifests.values(), key=lambda x: x.name)]

    def find(self, ref: str):
        """Workspace par identifiant ou par nom exact (insensible à la casse) ; None si absent ou ambigu."""
        ref = (ref or "").strip()
        st = self.engine.store.manifests
        if ref in st:
            return st[ref]
        hits = [m for m in st.values() if m.name.lower() == ref.lower()]
        return hits[0] if len(hits) == 1 else None


def build_service(data=None, full_name: Callable[[str], str] | None = None, llm=None,
                  model: str = "") -> FactoryService:
    """data=None : dépôt en mémoire (tests, démonstration) ; sinon persistance sur les tables wf_*."""
    store = PersistentStore(ManifestRepository(data, full_name)) if data is not None else FactoryStore()
    team = FactoryTeam(FactoryEngine(store=store), llm=llm, model=model)
    return FactoryService(team, WorkflowEngine(team))
