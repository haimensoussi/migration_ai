"""Couche 3 — abstraction technologique de DISCOVERY.

Le Core EIA dépend uniquement de ces contrats. Les implémentations (Databricks en V0.1 ; Azure SQL, OpenAI,
PostgreSQL en V0.2) vivent à côté et ne sont jamais importées par le Core.
Ce paquet n'importe aucun SDK : il doit rester importable sans Databricks, sans jeton et sans réseau.
Les adaptateurs (databricks_data, databricks_llm) ne sont PAS importés ici : seul le point d'assemblage (R3) les charge.
"""
from backend.providers.data import (ColumnInfo, DataCapabilities, DataProvider, QueryResult, TableInfo,
                                    check_identifier, check_query_result, split_full_name)
from backend.providers.errors import (CapabilityNotSupported, DataError, DataNotFound, DataPermissionError,
                                      DataTimeout, LLMError, LLMPermissionError, LLMRateLimited, LLMTimeout,
                                      ProviderConfigError, ProviderError)
from backend.providers.llm import (DEFAULT_MAX_TOKENS, ChatResult, LLMCapabilities, LLMProvider, ModelInfo,
                                   check_chat_result, normalize_usage)

__all__ = [
    "DataProvider", "DataCapabilities", "QueryResult", "TableInfo", "ColumnInfo",
    "check_identifier", "split_full_name", "check_query_result",
    "LLMProvider", "LLMCapabilities", "ChatResult", "ModelInfo", "DEFAULT_MAX_TOKENS",
    "normalize_usage", "check_chat_result",
    "ProviderError", "ProviderConfigError", "CapabilityNotSupported",
    "DataError", "DataTimeout", "DataPermissionError", "DataNotFound",
    "LLMError", "LLMTimeout", "LLMRateLimited", "LLMPermissionError",
]
