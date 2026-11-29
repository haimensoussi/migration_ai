"""Routage dynamique des modèles (V0.3, lot V3-06).

RoutingLLMProvider respecte le contrat LLMProvider et choisit le Provider d'après la référence de modèle :
* « databricks-claude-sonnet-4-6 » (sans préfixe) : Provider par défaut, comportement V0.1 inchangé ;
* « openai:gpt-4.1 » : Provider « openai », seulement s'il est validé (require_activable), construit à la demande
  pour la même identité ; sinon refus explicite, sans repli silencieux.
Chaque appel est mesuré par le service d'observabilité (latence, jetons, erreurs), sans prompt ni secret.
"""
from __future__ import annotations

from typing import Any, Callable, Mapping, Sequence

from backend.providers import factory as F
from backend.providers.llm import DEFAULT_MAX_TOKENS, ChatResult, LLMCapabilities, ModelInfo
from backend.providers.resolver import parse_model_ref


class RoutingLLMProvider:
    def __init__(self, default_name: str, default: Any, builder: Callable[[str], Any], recorder: Any = None):
        self.default_name, self.default, self._builder = default_name, default, builder
        self._cache: dict[str, Any] = {default_name: default}
        self.recorder = recorder

    def __getattr__(self, name: str) -> Any:        # attributs propres au Provider par défaut (ex. calls du mock)
        if name.startswith("_") or name in ("default", "default_name", "recorder"):
            raise AttributeError(name)
        return getattr(self.default, name)

    def route(self, model: str) -> tuple[str, Any, str]:
        provider, name = parse_model_ref(model, self.default_name)
        if provider == self.default_name:
            return provider, self.default, name
        F.require_activable("llm", provider, source="modèle")
        if provider not in self._cache:
            self._cache[provider] = self._builder(provider)
        return provider, self._cache[provider], name

    def list_models(self) -> list[ModelInfo]:
        return self.default.list_models()

    def capabilities(self, model: str) -> LLMCapabilities:
        _, p, name = self.route(model)
        return p.capabilities(name)

    def chat(self, model: str, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None = None,
             temperature: float | None = None, max_tokens: int = DEFAULT_MAX_TOKENS,
             response_format: Mapping[str, Any] | None = None) -> ChatResult:
        prov, p, name = self.route(model)
        return self._measure(prov, "chat", name, lambda: p.chat(name, messages, tools=tools, temperature=temperature,
                                                                 max_tokens=max_tokens, response_format=response_format))

    def chat_stream(self, model: str, messages: Sequence[Mapping[str, Any]],
                    tools: Sequence[Mapping[str, Any]] | None = None, temperature: float | None = None,
                    max_tokens: int = DEFAULT_MAX_TOKENS, on_text: Callable[[str], None] | None = None,
                    response_format: Mapping[str, Any] | None = None) -> ChatResult:
        prov, p, name = self.route(model)
        if not hasattr(p, "chat_stream"):
            r = self.chat(model, messages, tools, temperature, max_tokens, response_format)
            if on_text and r["message"].get("content"):
                on_text(r["message"]["content"])
            return r
        return self._measure(prov, "chat_stream", name, lambda: p.chat_stream(
            name, messages, tools=tools, temperature=temperature, max_tokens=max_tokens, on_text=on_text,
            response_format=response_format))

    def health(self) -> Any:
        probe = getattr(self.default, "health", None)
        return probe() if callable(probe) else True

    def _measure(self, provider: str, op: str, model: str, fn: Callable[[], ChatResult]) -> ChatResult:
        if self.recorder is None:
            return fn()
        with self.recorder.track("llm", provider, op, model) as info:
            r = fn()
            info["tokens"] = int((r.get("usage") or {}).get("total_tokens") or 0)
            return r
