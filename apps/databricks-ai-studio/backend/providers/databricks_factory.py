"""Couche 4 — constructeurs Databricks appelés par la Provider Factory.

``host`` = session déjà authentifiée fournie par l'hébergement Databricks Apps (ui/state) :
* ``host.sql``       : SqlClient de l'identité (jeton utilisateur, ou compte de service pour la configuration) ;
* ``host.workspace`` : WorkspaceClient de la même identité (nécessaire au client de modèles).
Aucun client ni jeton n'est créé ici : on réutilise exactement les objets de la session, donc la même identité et
les mêmes permissions Unity Catalog / CAN_QUERY qu'avant R3.
"""
from __future__ import annotations

from typing import Any

from backend.providers.databricks_data import DatabricksDataProvider
from backend.providers.databricks_llm import DatabricksLLMProvider
from backend.providers.errors import ProviderConfigError


def build_data(settings: Any, host: Any, identity: str) -> DatabricksDataProvider:
    sql = getattr(host, "sql", None)
    if sql is None:
        raise ProviderConfigError("Session Databricks sans client SQL : fournisseur de données non construit.")
    # current_user() est toujours lu auprès du warehouse (source de vérité Unity Catalog), jamais déduit d'un en-tête.
    return DatabricksDataProvider(sql)


def build_llm(settings: Any, host: Any, identity: str) -> DatabricksLLMProvider:
    ws = getattr(host, "workspace", None)
    if ws is None:
        raise ProviderConfigError("Session Databricks sans client d'espace de travail : fournisseur de modèles non construit.")
    from backend.model_client import ModelClient   # import tardif : couche 4 uniquement
    return DatabricksLLMProvider(ModelClient(ws))


def build_catalog(settings: Any, host: Any, identity: str):
    """V3-02 : CatalogOps de l'identité (même client SQL que les données)."""
    return build_data(settings, host, identity).catalog


def build_identity(settings: Any, host: Any, identity: str):
    from backend.providers.databricks_identity import DatabricksIdentityProvider
    return DatabricksIdentityProvider(build_data(settings, host, identity), getattr(host, "workspace", None), identity)


def build_storage(settings: Any, host: Any, identity: str):
    from backend.providers.databricks_storage import DatabricksVolumeStorage
    ws = getattr(host, "workspace", None)
    if ws is None:
        raise ProviderConfigError("Session Databricks sans client d'espace de travail : stockage non construit.")
    return DatabricksVolumeStorage(ws.files, roots=_roots(settings))


def build_embedding(settings: Any, host: Any, identity: str):
    from backend.providers.databricks_embedding import DatabricksEmbeddingProvider
    ws = getattr(host, "workspace", None)
    if ws is None:
        raise ProviderConfigError("Session Databricks sans client d'espace de travail : embeddings non construits.")
    return DatabricksEmbeddingProvider(ws.serving_endpoints)


def build_vector_store(settings: Any, host: Any, identity: str):
    from backend.providers.databricks_vector import DatabricksVectorStore
    ws = getattr(host, "workspace", None)
    if ws is None:
        raise ProviderConfigError("Session Databricks sans client d'espace de travail : Vector Search non construit.")
    import os
    raw = getattr(settings, "vector_columns", None) or os.environ.get("AI_STUDIO_VECTOR_COLUMNS", "")
    cols = [c.strip() for c in str(raw).split(",") if c.strip()] or None   # id, texte, puis métadonnées
    return DatabricksVectorStore(ws.vector_search_indexes, columns=cols)


def _roots(settings: Any) -> tuple[str, ...]:
    import os
    raw = getattr(settings, "storage_roots", None) or os.environ.get("AI_STUDIO_STORAGE_ROOTS", "")
    return tuple(r.strip() for r in str(raw).split(",") if r.strip()) or ("/Volumes/dataops_dev/ai_studio/documents/",)


def build_jobs(settings: Any, host: Any, identity: str):
    """R8 : JobsProvider sur le client de l'identité (None si la session n'expose pas d'API : capacité absente)."""
    api = getattr(getattr(host, "workspace", None), "api_client", None)
    if api is None:
        return None
    from backend.providers.databricks_jobs import DatabricksJobsProvider
    return DatabricksJobsProvider(api)
