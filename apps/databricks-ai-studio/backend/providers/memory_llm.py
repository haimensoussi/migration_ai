"""Couche 4 — MockLLMProvider (R10) : implémentation de test du contrat LLMProvider, réponses SCRIPTÉES.

Aucun SDK, aucun réseau, aucun credential. Chargé uniquement par la Provider Factory (``AI_STUDIO_LLM_PROVIDER=mock``).
Un script est soit une liste d'étapes (consommées dans l'ordre), soit un dictionnaire {clé: liste d'étapes} routé par
le prompt système (multi-agents : la première clé contenue dans le message système, sinon « * »).
Étape = message assistant (dict), texte (str), fonction (messages, tools) -> message, ou exception à lever.
Script épuisé = LLMError explicite (jamais de réponse inventée). Chaque appel est journalisé dans ``calls``.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Mapping, Sequence

from backend.providers.errors import CapabilityNotSupported, LLMError
from backend.providers.llm import DEFAULT_MAX_TOKENS, ChatResult, LLMCapabilities, ModelInfo, check_chat_result, normalize_usage


def say(text: str) -> dict:
    return {"role": "assistant", "content": text}


def call_tool(name: str, call_id: str | None = None, text: str = "", **arguments) -> dict:
    """Message assistant demandant un appel d'outil (arguments sérialisés en JSON, comme un vrai modèle)."""
    return {"role": "assistant", "content": text, "tool_calls": [
        {"id": call_id or f"call_{name}", "type": "function",
         "function": {"name": name, "arguments": json.dumps(arguments, ensure_ascii=False)}}]}


class MockLLMProvider:
    def __init__(self, script: Any = None, models: Sequence[str] = ("mock-chat",),
                 capabilities: LLMCapabilities | None = None, identity: str | None = None):
        self.models, self.identity = list(models), identity
        self._caps = capabilities or LLMCapabilities(tool_calling=True, streaming=True, structured_output=False,
                                                     usage_reporting=True, max_output_tokens=DEFAULT_MAX_TOKENS)
        self.calls: list[dict[str, Any]] = []
        self._routed = isinstance(script, Mapping)
        self._script = {k: list(v) for k, v in script.items()} if self._routed else {"*": list(script or [])}

    def list_models(self) -> list[ModelInfo]:
        return [{"name": m, "task": "chat"} for m in self.models]

    def capabilities(self, model: str) -> LLMCapabilities:
        return self._caps

    def _key(self, messages: Sequence[Mapping[str, Any]]) -> str:
        if not self._routed:
            return "*"
        system = next((m.get("content") or "" for m in messages if m.get("role") == "system"), "")
        return next((k for k in self._script if k != "*" and k in system), "*")

    def chat(self, model: str, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None = None,
             temperature: float | None = None, max_tokens: int = DEFAULT_MAX_TOKENS,
             response_format: Mapping[str, Any] | None = None) -> ChatResult:
        if model not in self.models:
            raise LLMError(f"Modèle inconnu du fournisseur simulé : {model!r}")
        if response_format is not None and not self._caps.structured_output:
            raise CapabilityNotSupported("Sortie structurée non disponible pour ce modèle simulé.")
        if not isinstance(messages, (list, tuple)) or not all(isinstance(m, Mapping) and m.get("role") for m in messages):
            raise LLMError("messages : liste de messages {role, content} attendue.")
        offered = [t.get("function", {}).get("name") for t in (tools or [])]
        key = self._key(messages)
        queue = self._script.get(key)
        self.calls.append({"model": model, "route": key, "tools": offered, "messages": len(messages),
                           "last": (messages[-1].get("content") or "")[:200] if messages else ""})
        if not queue:
            raise LLMError(f"Script du modèle simulé épuisé (route {key!r}).")
        step = queue.pop(0)
        if isinstance(step, BaseException):
            raise step
        msg = step(messages, tools) if callable(step) else say(step) if isinstance(step, str) else dict(step)
        msg = {"role": "assistant", "content": msg.get("content") or "",
               **({"tool_calls": msg["tool_calls"]} if msg.get("tool_calls") else {})}
        prompt = sum(len(str(m.get("content") or "")) for m in messages) // 4
        out = {"message": msg, "usage": normalize_usage({"prompt_tokens": prompt,
                                                         "completion_tokens": len(msg["content"]) // 4 + 1}),
               "finish_reason": "tool_calls" if msg.get("tool_calls") else "stop"}
        return check_chat_result(out)

    def chat_stream(self, model: str, messages: Sequence[Mapping[str, Any]],
                    tools: Sequence[Mapping[str, Any]] | None = None, temperature: float | None = None,
                    max_tokens: int = DEFAULT_MAX_TOKENS, on_text: Callable[[str], None] | None = None,
                    response_format: Mapping[str, Any] | None = None) -> ChatResult:
        r = self.chat(model, messages, tools, temperature, max_tokens, response_format)
        text = r["message"]["content"]
        if on_text and text:
            words = text.split(" ")
            for i, w in enumerate(words):
                on_text(w + (" " if i < len(words) - 1 else ""))
        return r


def build_llm(settings: Any, host: Any, identity: str) -> MockLLMProvider:
    """Script fourni par l'hôte de test (host.llm_script) ; sinon script vide (tout appel lève LLMError)."""
    models = getattr(host, "llm_models", None) or (getattr(settings, "default_model", None) or "mock-chat",)
    return MockLLMProvider(getattr(host, "llm_script", None), models=models, identity=identity)
