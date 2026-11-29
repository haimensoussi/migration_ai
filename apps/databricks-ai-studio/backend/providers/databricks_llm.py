"""Couche 4 — DatabricksLLMProvider : implémentation Databricks (endpoints Model Serving / Foundation Model APIs)
du contrat LLMProvider.

Réutilise tel quel backend.model_client.ModelClient (mêmes requêtes, même streaming SSE, même repli).

* Identité : reçoit le ModelClient de l'utilisateur courant ; n'en crée jamais (droits CAN_QUERY de l'utilisateur).
* E1 : le contrat nomme le modèle ``model`` ; il est transmis à ModelClient comme nom d'endpoint.
* E2 : capacités déclarées par modèle ; ``response_format`` refusé (CapabilityNotSupported) si non déclaré.
* Erreurs traduites en LLMError / LLMPermissionError / LLMRateLimited / LLMTimeout ; jetons normalisés.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Mapping, Sequence

from backend.providers.errors import (CapabilityNotSupported, LLMError, LLMPermissionError, LLMRateLimited,
                                      LLMTimeout)
from backend.providers.llm import (DEFAULT_MAX_TOKENS, ChatResult, LLMCapabilities, ModelInfo, check_chat_result,
                                   normalize_usage)

# Foundation Model APIs (endpoints « databricks-* ») : appels d'outils, streaming, sortie structurée (json_schema)
FOUNDATION = LLMCapabilities(tool_calling=True, streaming=True, structured_output=True, usage_reporting=True,
                             max_output_tokens=DEFAULT_MAX_TOKENS)
# Endpoint personnalisé : prudence, la sortie structurée doit être déclarée explicitement
CUSTOM = LLMCapabilities(tool_calling=True, streaming=True, structured_output=False, usage_reporting=True,
                         max_output_tokens=DEFAULT_MAX_TOKENS)
_PERM = re.compile(r"PERMISSION_DENIED|HTTP 403|\b403\b|not authorized|does not have .*permission|Unauthorized|"
                   r"\b401\b", re.I)
_RATE = re.compile(r"REQUEST_LIMIT_EXCEEDED|RATE_LIMIT|HTTP 429|\b429\b|Too Many Requests|quota", re.I)
_TIMEOUT = re.compile(r"timed? ?out|Timeout|HTTP 504|\b504\b", re.I)


def classify_error(e: BaseException) -> LLMError:
    if isinstance(e, (LLMPermissionError, LLMRateLimited, LLMTimeout, CapabilityNotSupported)):
        return e  # type: ignore[return-value]
    name, msg = type(e).__name__, str(e) or type(e).__name__
    if name in ("PermissionDenied", "Unauthenticated") or _PERM.search(msg):
        return LLMPermissionError(msg)
    if name == "TooManyRequests" or _RATE.search(msg):
        return LLMRateLimited(msg)
    if "timeout" in name.lower() or _TIMEOUT.search(msg):
        return LLMTimeout(msg)
    return e if type(e) is LLMError else LLMError(msg)


def _reraise(e: BaseException):
    ne = classify_error(e)
    if ne is e:
        raise e
    raise ne from e


class DatabricksLLMProvider:
    """LLMProvider sur endpoints Databricks ; ``client`` = ModelClient de l'utilisateur courant."""

    def __init__(self, client: Any, overrides: Mapping[str, LLMCapabilities] | None = None):
        if client is None:
            raise LLMError("DatabricksLLMProvider : client de modèles absent.")
        self._client, self._overrides = client, dict(overrides or {})

    def list_models(self) -> list[ModelInfo]:
        try:
            eps = self._client.list_chat_endpoints()
        except Exception as e:  # noqa: BLE001
            _reraise(e)
        return [{"name": e["name"], "task": "chat"} for e in eps]

    def capabilities(self, model: str) -> LLMCapabilities:
        if model in self._overrides:
            return self._overrides[model]
        return FOUNDATION if (model or "").startswith("databricks-") else CUSTOM

    def chat(self, model: str, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None = None,
             temperature: float | None = None, max_tokens: int = DEFAULT_MAX_TOKENS,
             response_format: Mapping[str, Any] | None = None) -> ChatResult:
        kw = self._prepare(model, tools, max_tokens, response_format)
        try:
            r = self._client.chat(model, list(messages), tools=kw["tools"], temperature=temperature,
                                  max_tokens=kw["max_tokens"], **kw["extra"])
        except Exception as e:  # noqa: BLE001
            _reraise(e)
        return self._finish(r)

    def chat_stream(self, model: str, messages: Sequence[Mapping[str, Any]],
                    tools: Sequence[Mapping[str, Any]] | None = None, temperature: float | None = None,
                    max_tokens: int = DEFAULT_MAX_TOKENS, on_text: Callable[[str], None] | None = None,
                    response_format: Mapping[str, Any] | None = None) -> ChatResult:
        kw = self._prepare(model, tools, max_tokens, response_format)
        if not self.capabilities(model).streaming:
            r = self.chat(model, messages, tools, temperature, max_tokens, response_format)
            if on_text and r["message"].get("content"):
                on_text(r["message"]["content"])
            return r
        try:
            r = self._client.chat_stream(model, list(messages), tools=kw["tools"], temperature=temperature,
                                         max_tokens=kw["max_tokens"], on_text=on_text, **kw["extra"])
        except Exception as e:  # noqa: BLE001
            _reraise(e)
        return self._finish(r)

    # --- Interne ------------------------------------------------------------------------------------------------
    def _prepare(self, model, tools, max_tokens, response_format) -> dict:
        if not model:
            raise LLMError("Aucun modèle indiqué.")
        caps = self.capabilities(model)
        if tools and not caps.tool_calling:
            raise CapabilityNotSupported(f"Le modèle {model} ne gère pas les appels d'outils.")
        if response_format and not caps.structured_output:
            raise CapabilityNotSupported(f"Le modèle {model} ne gère pas la sortie structurée.")
        mt = min(int(max_tokens), caps.max_output_tokens) if caps.max_output_tokens else int(max_tokens)
        return {"tools": list(tools) if tools else None, "max_tokens": mt,
                "extra": {"response_format": dict(response_format)} if response_format else {}}

    @staticmethod
    def _finish(r: dict) -> ChatResult:
        out = {"message": r.get("message") or {}, "usage": normalize_usage(r.get("usage")),
               "finish_reason": r.get("finish_reason")}
        return check_chat_result(out)
