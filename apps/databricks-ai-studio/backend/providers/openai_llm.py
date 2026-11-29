"""OpenAILLMProvider (V0.3, lot V3-05) : modèles OpenAI derrière le contrat LLMProvider.

* API Chat Completions (même format de messages et d'outils que le Core) ; aucun SDK : urllib de la bibliothèque
  standard, transport injectable pour les tests hors ligne ;
* clé lue au moment de l'appel depuis une référence de secret (env:NOM ou secret:scope/clé), jamais stockée ni
  journalisée ; l'App démarre même sans clé ;
* activation explicite (AI_STUDIO_OPENAI_ENABLED=true) : tant que l'accord sécurité sur l'envoi de données à
  OpenAI n'est pas donné, tout appel est refusé ;
* aucune donnée d'identité (e-mail) n'est transmise à OpenAI ;
* erreurs traduites en LLMError, LLMPermissionError, LLMRateLimited, LLMTimeout, sans fuite de la clé.
"""
from __future__ import annotations

import json
import os
import socket
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable, Mapping, Sequence

from backend.providers.errors import (LLMError, LLMPermissionError, LLMRateLimited, LLMTimeout,
                                      ProviderConfigError)
from backend.providers.llm import DEFAULT_MAX_TOKENS, ChatResult, LLMCapabilities, ModelInfo, normalize_usage
from backend.providers.secrets import SecretRef, redact

DEFAULT_BASE_URL = "https://api.openai.com/v1"
DEFAULT_KEY_REF = "env:OPENAI_API_KEY"
_CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")
Transport = Callable[[urllib.request.Request, float], Any]


def _urlopen(req: urllib.request.Request, timeout: float) -> Any:
    return urllib.request.urlopen(req, timeout=timeout)    # noqa: S310 (URL https vérifiée à la construction)


def _flag(v: Any) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "oui")


class OpenAILLMProvider:
    def __init__(self, key_ref: SecretRef, *, base_url: str = DEFAULT_BASE_URL, models: Sequence[str] = (),
                 enabled: bool = False, timeout_s: float = 120.0, transport: Transport | None = None,
                 secret_reader: Callable[[str, str], str | None] | None = None):
        u = urllib.parse.urlparse(base_url or "")
        if u.scheme != "https" or not u.netloc:
            raise ProviderConfigError("L'URL OpenAI doit être une URL https.")
        self.key_ref, self.base_url = key_ref, base_url.rstrip("/")
        self.models = tuple(m for m in models if m)
        self.retries = max(1, int(os.environ.get("AI_STUDIO_OPENAI_RETRIES", "3")))
        self._sleep = __import__("time").sleep
        self.enabled, self.timeout_s = enabled, float(timeout_s)
        self._transport = transport or _urlopen
        self._reader = secret_reader

    # --- Contrat LLMProvider ---------------------------------------------------------------------------------
    def list_models(self) -> list[ModelInfo]:
        if self.models:
            return [{"name": m, "task": "chat"} for m in self.models]
        data = self._call("GET", "/models", None)
        ids = sorted(m.get("id", "") for m in data.get("data") or [] if isinstance(m, dict))
        return [{"name": i, "task": "chat"} for i in ids if i.startswith(_CHAT_PREFIXES)]

    def capabilities(self, model: str) -> LLMCapabilities:
        return LLMCapabilities(tool_calling=True, streaming=True, structured_output=True, usage_reporting=True)

    def chat(self, model: str, messages: Sequence[Mapping[str, Any]], tools: Sequence[Mapping[str, Any]] | None = None,
             temperature: float | None = None, max_tokens: int = DEFAULT_MAX_TOKENS,
             response_format: Mapping[str, Any] | None = None) -> ChatResult:
        data = self._call("POST", "/chat/completions",
                          self._payload(model, messages, tools, temperature, max_tokens, response_format, False))
        choices = data.get("choices") or []
        if not choices:
            raise LLMError("Réponse OpenAI vide.")
        msg = choices[0].get("message") or {}
        out: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
        if msg.get("tool_calls"):
            out["tool_calls"] = [{"id": c.get("id", ""), "type": "function",
                                  "function": {"name": (c.get("function") or {}).get("name", ""),
                                               "arguments": (c.get("function") or {}).get("arguments") or "{}"}}
                                 for c in msg["tool_calls"]]
        return {"message": out, "usage": normalize_usage(data.get("usage")),
                "finish_reason": choices[0].get("finish_reason")}

    def chat_stream(self, model: str, messages: Sequence[Mapping[str, Any]],
                    tools: Sequence[Mapping[str, Any]] | None = None, temperature: float | None = None,
                    max_tokens: int = DEFAULT_MAX_TOKENS, on_text: Callable[[str], None] | None = None,
                    response_format: Mapping[str, Any] | None = None) -> ChatResult:
        payload = self._payload(model, messages, tools, temperature, max_tokens, response_format, True)
        resp = self._open("POST", "/chat/completions", payload)
        text: list[str] = []
        calls: dict[int, dict[str, Any]] = {}
        usage: Mapping[str, Any] | None = None
        finish = None
        try:
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip() if isinstance(raw, bytes) else str(raw).strip()
                if not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    ev = json.loads(body)
                except ValueError:
                    raise LLMError("Flux OpenAI illisible.") from None
                if ev.get("usage"):
                    usage = ev["usage"]
                for ch in ev.get("choices") or []:
                    delta = ch.get("delta") or {}
                    if delta.get("content"):
                        text.append(delta["content"])
                        if on_text:
                            on_text(delta["content"])
                    for tc in delta.get("tool_calls") or []:
                        cur = calls.setdefault(int(tc.get("index", 0)), {"id": "", "name": "", "arguments": ""})
                        cur["id"] = tc.get("id") or cur["id"]
                        fn = tc.get("function") or {}
                        cur["name"] = fn.get("name") or cur["name"]
                        cur["arguments"] += fn.get("arguments") or ""
                    finish = ch.get("finish_reason") or finish
        except (socket.timeout, TimeoutError):
            raise LLMTimeout("Délai dépassé pendant le flux OpenAI.") from None
        finally:
            close = getattr(resp, "close", None)
            if callable(close):
                close()
        msg: dict[str, Any] = {"role": "assistant", "content": "".join(text)}
        if calls:
            msg["tool_calls"] = [{"id": c["id"], "type": "function",
                                  "function": {"name": c["name"], "arguments": c["arguments"] or "{}"}}
                                 for _, c in sorted(calls.items())]
        return {"message": msg, "usage": normalize_usage(usage), "finish_reason": finish}

    # --- Santé -----------------------------------------------------------------------------------------------
    def health(self) -> dict:
        if not self.enabled:
            return {"ok": False, "detail": "OpenAI désactivé (AI_STUDIO_OPENAI_ENABLED)."}
        if not self.key_ref.is_configured(self._reader):
            return {"ok": False, "detail": f"Secret {self.key_ref} non configuré."}
        self._call("GET", "/models", None, timeout=10.0)
        return {"ok": True, "detail": "API OpenAI joignable."}

    # --- Interne ---------------------------------------------------------------------------------------------
    @staticmethod
    def _payload(model, messages, tools, temperature, max_tokens, response_format, stream) -> dict:
        if not model:
            raise ProviderConfigError("Aucun modèle OpenAI indiqué.")
        p: dict[str, Any] = {"model": model, "messages": [dict(m) for m in messages],
                             "max_completion_tokens": int(max_tokens)}
        if tools:
            p["tools"] = [dict(t) for t in tools]
        if temperature is not None:
            p["temperature"] = float(temperature)
        if response_format:
            p["response_format"] = dict(response_format)
        if stream:
            p["stream"] = True
            p["stream_options"] = {"include_usage": True}
        return p

    def _open(self, method: str, path: str, payload: Mapping[str, Any] | None, timeout: float | None = None) -> Any:
        """Appel HTTP avec reprises bornées (429, délai, 5xx, hôte injoignable) ; jamais sur 401/403/4xx."""
        from backend.providers.retry import with_retry
        return with_retry(lambda: self._open_once(method, path, payload, timeout), attempts=self.retries,
                          sleep=self._sleep)

    def _open_once(self, method: str, path: str, payload: Mapping[str, Any] | None, timeout: float | None = None) -> Any:
        if not self.enabled:
            raise ProviderConfigError("OpenAI est désactivé : activation soumise à l'accord sécurité "
                                      "(AI_STUDIO_OPENAI_ENABLED=true).")
        key = self.key_ref.resolve(self._reader)
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        req = urllib.request.Request(self.base_url + path, data=body, method=method,
                                     headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"})
        try:
            return self._transport(req, timeout or self.timeout_s)
        except urllib.error.HTTPError as e:
            detail = ""
            try:
                detail = str((json.loads(e.read() or b"{}").get("error") or {}).get("message") or "")[:300]
            except Exception:
                pass
            detail = redact(detail, key)
            if e.code in (401, 403):
                raise LLMPermissionError(f"OpenAI refuse l'accès ({e.code}). {detail}".strip()) from None
            if e.code == 429:
                err = LLMRateLimited(f"Quota OpenAI atteint (429). {detail}".strip())
                try:
                    err.retry_after = float((e.headers or {}).get("Retry-After") or 0) or None
                except (TypeError, ValueError):
                    err.retry_after = None
                raise err from None
            if e.code == 408:
                raise LLMTimeout("Délai dépassé côté OpenAI (408).") from None
            err = LLMError(f"Erreur OpenAI {e.code}. {detail}".strip())
            err.transient = e.code >= 500
            raise err from None
        except (socket.timeout, TimeoutError):
            raise LLMTimeout("Délai dépassé lors de l'appel OpenAI.") from None
        except urllib.error.URLError as e:
            if isinstance(e.reason, (socket.timeout, TimeoutError)):
                raise LLMTimeout("Délai dépassé lors de l'appel OpenAI.") from None
            err = LLMError(f"API OpenAI injoignable ({type(e.reason).__name__}) : vérifier l'ouverture réseau "
                           f"vers {urllib.parse.urlparse(self.base_url).hostname}:443.")
            err.transient = True
            raise err from None

    def _call(self, method: str, path: str, payload: Mapping[str, Any] | None, timeout: float | None = None) -> dict:
        resp = self._open(method, path, payload, timeout)
        try:
            data = json.loads(resp.read() or b"{}")
        except ValueError:
            raise LLMError("Réponse OpenAI illisible.") from None
        finally:
            close = getattr(resp, "close", None)
            if callable(close):
                close()
        if not isinstance(data, dict):
            raise LLMError("Réponse OpenAI inattendue.")
        return data


def build_llm(settings: Any, host: Any, identity: str) -> OpenAILLMProvider:
    """Configuration : attributs de settings, sinon variables d'environnement AI_STUDIO_OPENAI_*."""
    def cfg(attr: str, env: str, default: str = "") -> str:
        v = getattr(settings, attr, None)
        return str(v) if v not in (None, "") else os.environ.get(env, default)
    models = tuple(m.strip() for m in cfg("openai_models", "AI_STUDIO_OPENAI_MODELS").split(",") if m.strip())
    p = OpenAILLMProvider(
        SecretRef.parse(cfg("openai_api_key_ref", "AI_STUDIO_OPENAI_KEY_REF", DEFAULT_KEY_REF)),
        base_url=cfg("openai_base_url", "AI_STUDIO_OPENAI_BASE_URL", DEFAULT_BASE_URL),
        models=models, enabled=_flag(cfg("openai_enabled", "AI_STUDIO_OPENAI_ENABLED", "false")),
        timeout_s=float(cfg("openai_timeout_s", "AI_STUDIO_OPENAI_TIMEOUT_S", "120")),
        transport=getattr(host, "openai_transport", None), secret_reader=getattr(host, "secret_reader", None))
    p.retries = max(1, int(cfg("openai_retries", "AI_STUDIO_OPENAI_RETRIES", "3")))   # référentiel des connexions
    return p
