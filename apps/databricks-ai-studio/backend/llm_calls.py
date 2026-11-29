"""R7 — Point unique d'appel des modèles pour le Core EIA (Runtime, Orchestrator, HAKIM, Designers).

Le Core ne connaît que le contrat backend.providers.llm.LLMProvider : aucun SDK, aucun endpoint, aucun format
propre à un fournisseur. Ce module centralise :
* chat et streaming (choix selon on_text et la présence de chat_stream) ;
* appels d'outils (tools au format OpenAI, validés par le fournisseur selon ses capacités) ;
* sortie structurée (response_format), soumise à la capacité structured_output du modèle ;
* cumul des jetons (usage normalisé par le fournisseur).
Les erreurs restent celles du contrat (LLMError, LLMPermissionError, LLMRateLimited, LLMTimeout,
CapabilityNotSupported) : elles sont propagées telles quelles, comme avant R7.
"""
from __future__ import annotations

import json
from typing import Any, Callable, Mapping, Sequence

from backend.providers.errors import CapabilityNotSupported, LLMError


def call_model(llm: Any, model: str, messages: Sequence[Mapping[str, Any]], *,
               tools: Sequence[Mapping[str, Any]] | None = None, temperature: float | None = None,
               max_tokens: int | None = None, on_text: Callable[[str], None] | None = None,
               response_format: Mapping[str, Any] | None = None, usage: dict | None = None) -> dict:
    """Un tour de modèle. ``max_tokens=None`` = valeur par défaut du fournisseur (comportement d'avant R7).

    ``usage`` (facultatif) : dictionnaire cumulant les jetons de tous les appels du tour.
    """
    if llm is None:
        raise LLMError("Aucun fournisseur de modèles configuré.")
    kw: dict[str, Any] = {"tools": list(tools) if tools else None, "temperature": temperature}
    if max_tokens is not None:
        kw["max_tokens"] = int(max_tokens)
    if response_format is not None:
        kw["response_format"] = dict(response_format)
    from backend.services.observability import RECORDER      # V3-11 : latence, jetons, erreurs (sans prompt)
    stream = on_text is not None and hasattr(llm, "chat_stream")
    provider = getattr(llm, "default_name", None) or type(llm).__name__
    with RECORDER.track("llm", provider, "chat_stream" if stream else "chat", model) as info:
        if stream:
            resp = llm.chat_stream(model, list(messages), on_text=on_text, **kw)
        else:
            resp = llm.chat(model, list(messages), **kw)
        info["tokens"] = int((resp.get("usage") or {}).get("total_tokens") or 0)
    if usage is not None:
        add_usage(usage, resp)
    return resp


def add_usage(total: dict, resp: Mapping[str, Any]) -> dict:
    for k, v in (resp.get("usage") or {}).items():
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            total[k] = total.get(k, 0) + v
    return total


def supports(llm: Any, model: str, capability: str) -> bool:
    """Capacité déclarée par le fournisseur pour ce modèle ; faux si le fournisseur ne déclare rien."""
    caps = getattr(llm, "capabilities", None)
    if caps is None:
        return False
    try:
        return bool(getattr(caps(model), capability, False))
    except Exception:  # noqa: BLE001  capacité inconnue = non garantie
        return False


def call_structured(llm: Any, model: str, messages: Sequence[Mapping[str, Any]], schema: Mapping[str, Any], *,
                    name: str = "reponse", temperature: float | None = 0.0, max_tokens: int | None = None,
                    usage: dict | None = None) -> dict:
    """Sortie structurée JSON. Refus explicite (CapabilityNotSupported) si le modèle ne la déclare pas :
    aucun repli silencieux sur du texte libre. Le JSON renvoyé est décodé ; un JSON invalide lève LLMError."""
    if not supports(llm, model, "structured_output"):
        raise CapabilityNotSupported(f"Le modèle {model} ne déclare pas la sortie structurée.")
    fmt = {"type": "json_schema", "json_schema": {"name": name, "schema": dict(schema), "strict": True}}
    resp = call_model(llm, model, messages, temperature=temperature, max_tokens=max_tokens, response_format=fmt,
                      usage=usage)
    text = (resp.get("message") or {}).get("content") or ""
    try:
        return json.loads(text)
    except (TypeError, ValueError) as e:
        raise LLMError("Sortie structurée invalide (JSON illisible).") from e
