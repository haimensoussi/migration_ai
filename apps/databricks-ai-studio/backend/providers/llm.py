"""Contrat LLMProvider : appels de modèles, indépendant de toute technologie.

Format d'échange = messages de type « chat completions » (rôles system/user/assistant/tool), déjà utilisé par
backend.model_client.ModelClient et par HAKIM. Aucun type de SDK n'apparaît ici.

Conventions :
* ``model`` = nom logique du modèle (nom d'endpoint Databricks aujourd'hui, nom de déploiement demain) ;
* résultat ChatResult identique à ModelClient.chat : {message, usage, finish_reason} ;
* ``usage`` normalisé par normalize_usage (prompt_tokens, completion_tokens, total_tokens + extras numériques) ;
* les écarts entre fournisseurs sont déclarés dans LLMCapabilities, jamais testés par nom de technologie ;
* toute erreur est levée sous forme de backend.providers.errors.LLMError (ou sous-classe).
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Callable, Mapping, Protocol, Sequence, TypedDict, runtime_checkable

from backend.providers.errors import LLMError

DEFAULT_MAX_TOKENS = 8192


class ToolCall(TypedDict):
    id: str
    type: str                         # "function"
    function: dict[str, str]          # {"name": ..., "arguments": "<json>"}


class AssistantMessage(TypedDict, total=False):
    role: str                         # "assistant"
    content: str
    tool_calls: list[ToolCall]


class ChatResult(TypedDict):
    message: AssistantMessage
    usage: dict[str, int | float]
    finish_reason: str | None


class ModelInfo(TypedDict, total=False):
    name: str
    task: str                         # ex. "chat"


@dataclass(frozen=True)
class LLMCapabilities:
    """Capacités d'un modèle chez un fournisseur."""
    tool_calling: bool = True
    streaming: bool = True
    structured_output: bool = False   # response_format JSON schema
    usage_reporting: bool = True      # comptage de jetons renvoyé
    max_output_tokens: int | None = None


@runtime_checkable
class LLMProvider(Protocol):
    """Appels de modèles avec l'identité courante ; capacités déclarées par modèle."""

    def list_models(self) -> list[ModelInfo]:
        """Modèles de conversation prêts et visibles par l'identité courante."""
        ...

    def capabilities(self, model: str) -> LLMCapabilities: ...

    def chat(self, model: str, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None = None,
             temperature: float | None = None, max_tokens: int = DEFAULT_MAX_TOKENS,
             response_format: Mapping[str, Any] | None = None) -> ChatResult:
        """Un tour de conversation, avec appel d'outils éventuel.

        ``response_format`` : sortie structurée ; lève CapabilityNotSupported si le modèle ne la gère pas.
        """
        ...

    def chat_stream(self, model: str, messages: Sequence[Mapping[str, Any]],
                    tools: Sequence[Mapping[str, Any]] | None = None, temperature: float | None = None,
                    max_tokens: int = DEFAULT_MAX_TOKENS, on_text: Callable[[str], None] | None = None,
                    response_format: Mapping[str, Any] | None = None) -> ChatResult:
        """Même résultat que chat ; le texte est transmis au fil de l'eau à ``on_text``.

        Un fournisseur sans streaming appelle chat puis transmet le texte complet en une fois.
        """
        ...


# --- Aides pures --------------------------------------------------------------------------------------------------
_USAGE_ALIASES = {"input_tokens": "prompt_tokens", "output_tokens": "completion_tokens"}


def normalize_usage(usage: Mapping[str, Any] | None) -> dict[str, int | float]:
    """Garde les compteurs numériques, harmonise les noms et complète total_tokens."""
    out: dict[str, int | float] = {}
    for k, v in (usage or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            out[_USAGE_ALIASES.get(k, k)] = v
    if "total_tokens" not in out and ("prompt_tokens" in out or "completion_tokens" in out):
        out["total_tokens"] = out.get("prompt_tokens", 0) + out.get("completion_tokens", 0)
    return out


def check_chat_result(result: Any) -> ChatResult:
    """Vérifie la forme ChatResult (utilisé par les tests de contrat)."""
    if not isinstance(result, dict) or {"message", "usage", "finish_reason"} - set(result):
        raise LLMError("ChatResult doit contenir message, usage et finish_reason.")
    msg = result["message"]
    if not isinstance(msg, dict) or msg.get("role") != "assistant" or not isinstance(msg.get("content"), str):
        raise LLMError("message doit être un message assistant avec un contenu texte.")
    for c in msg.get("tool_calls") or []:
        fn = c.get("function") if isinstance(c, dict) else None
        if not isinstance(fn, dict) or not fn.get("name") or not isinstance(c.get("id"), str):
            raise LLMError("Appel d'outil incomplet (id, function.name).")
        try:
            json.loads(fn.get("arguments") or "{}")
        except ValueError as e:
            raise LLMError(f"Arguments d'outil non JSON : {fn.get('name')}") from e
    if not isinstance(result["usage"], dict):
        raise LLMError("usage doit être un dictionnaire.")
    return result  # type: ignore[return-value]
