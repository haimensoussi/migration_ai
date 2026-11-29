"""V0.3 — lot V3-05 : OpenAILLMProvider (hors ligne : transport simulé, aucun appel réseau)."""
import io
import json
import socket
import urllib.error
from types import SimpleNamespace

import pytest

from backend.providers import factory as F
from backend.providers.errors import (LLMError, LLMPermissionError, LLMRateLimited, LLMTimeout,
                                      ProviderConfigError)
from backend.providers.health import check
from backend.providers.llm import LLMProvider, check_chat_result
from backend.providers.openai_llm import OpenAILLMProvider, build_llm
from backend.providers.secrets import SecretRef

KEY = "sk-test-0123456789"


class FakeTransport:
    def __init__(self, *responses):
        self.responses, self.requests = list(responses), []

    def __call__(self, req, timeout):
        self.requests.append({"url": req.full_url, "method": req.get_method(), "timeout": timeout,
                              "headers": dict(req.header_items()),
                              "body": json.loads(req.data) if req.data else None})
        r = self.responses.pop(0)
        if isinstance(r, BaseException):
            raise r
        return r


def resp(obj):
    return io.BytesIO(json.dumps(obj).encode())


def sse(*events):
    lines = [f"data: {json.dumps(e)}\n".encode() for e in events] + [b"data: [DONE]\n"]
    return iter(lines)


def http_error(code, message="détail"):
    return urllib.error.HTTPError("https://api.openai.com/v1/x", code, "err", {},
                                  io.BytesIO(json.dumps({"error": {"message": message}}).encode()))


@pytest.fixture(autouse=True)
def key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", KEY)


def provider(*responses, enabled=True, models=("gpt-4.1-mini",)):
    t = FakeTransport(*responses)
    return OpenAILLMProvider(SecretRef.parse("env:OPENAI_API_KEY"), models=models, enabled=enabled,
                             transport=t), t


def test_registered_available_but_not_validated():
    assert F.status("llm", "openai") == "disponible"
    with pytest.raises(ProviderConfigError, match="non validé"):
        F.require_activable("llm", "openai")


def test_contract_and_factory_build(monkeypatch):
    monkeypatch.setenv("AI_STUDIO_OPENAI_MODELS", "gpt-4.1, gpt-4.1-mini")
    b = F.build(SimpleNamespace(llm_provider="openai"), SimpleNamespace(memory=None, sql=object(), workspace=None),
                "u@sncf.fr", data_kind="memory")
    assert b.llm_kind == "openai" and isinstance(b.llm, LLMProvider)
    assert [m["name"] for m in b.llm.list_models()] == ["gpt-4.1", "gpt-4.1-mini"]
    assert b.llm.enabled is False            # désactivé par défaut (accord sécurité)


def test_disabled_provider_refuses_every_call():
    p, t = provider(enabled=False)
    with pytest.raises(ProviderConfigError, match="accord sécurité"):
        p.chat("gpt-4.1-mini", [{"role": "user", "content": "x"}])
    assert t.requests == []
    assert check("llm", "openai", p).state == "ko"


def test_chat_with_tools_and_usage():
    p, t = provider(resp({"choices": [{"finish_reason": "tool_calls", "message": {
        "role": "assistant", "content": None, "tool_calls": [
            {"id": "c1", "type": "function", "function": {"name": "lister_gares", "arguments": "{\"drg\": \"GIF\"}"}}]}}],
        "usage": {"prompt_tokens": 12, "completion_tokens": 3, "total_tokens": 15}}))
    tools = [{"type": "function", "function": {"name": "lister_gares", "parameters": {"type": "object"}}}]
    r = check_chat_result(p.chat("gpt-4.1-mini", [{"role": "user", "content": "Gares GIF ?"}], tools=tools,
                                 temperature=0.1, max_tokens=500))
    assert r["message"]["content"] == "" and r["message"]["tool_calls"][0]["function"]["name"] == "lister_gares"
    assert r["usage"]["total_tokens"] == 15 and r["finish_reason"] == "tool_calls"
    sent = t.requests[0]
    assert sent["url"] == "https://api.openai.com/v1/chat/completions" and sent["method"] == "POST"
    assert sent["headers"]["Authorization"] == f"Bearer {KEY}"
    assert sent["body"]["max_completion_tokens"] == 500 and sent["body"]["tools"] == tools
    assert "u@sncf.fr" not in json.dumps(sent["body"])       # aucune identité transmise


def test_stream_text_and_tool_call_fragments():
    p, t = provider(sse({"choices": [{"delta": {"content": "Bon"}}]},
                        {"choices": [{"delta": {"content": "jour"}}]},
                        {"choices": [{"delta": {"tool_calls": [{"index": 0, "id": "c1",
                                                                "function": {"name": "aide", "arguments": "{\"q\":"}}]}}]},
                        {"choices": [{"delta": {"tool_calls": [{"index": 0, "function": {"arguments": " 1}"}}]},
                                      "finish_reason": "tool_calls"}]},
                        {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 4}}))
    seen = []
    r = check_chat_result(p.chat_stream("gpt-4.1-mini", [{"role": "user", "content": "x"}], on_text=seen.append))
    assert seen == ["Bon", "jour"] and r["message"]["content"] == "Bonjour"
    assert r["message"]["tool_calls"][0]["function"] == {"name": "aide", "arguments": "{\"q\": 1}"}
    assert r["usage"] == {"prompt_tokens": 5, "completion_tokens": 4, "total_tokens": 9}
    assert t.requests[0]["body"]["stream"] is True and t.requests[0]["body"]["stream_options"] == {"include_usage": True}


@pytest.mark.parametrize("error,expected", [(http_error(401), LLMPermissionError), (http_error(403), LLMPermissionError),
                                            (http_error(429), LLMRateLimited), (http_error(408), LLMTimeout),
                                            (http_error(500), LLMError), (socket.timeout(), LLMTimeout),
                                            (urllib.error.URLError(socket.timeout()), LLMTimeout),
                                            (urllib.error.URLError(ConnectionRefusedError()), LLMError)])
def test_errors_are_normalized(error, expected):
    p, _ = provider(error)
    p.retries = 1           # normalisation d'une tentative ; reprises testées dans test_v3_finalisation
    with pytest.raises(expected):
        p.chat("gpt-4.1-mini", [{"role": "user", "content": "x"}])


def test_key_never_leaks_in_errors():
    p, _ = provider(http_error(401, f"Incorrect API key provided: {KEY}"))
    with pytest.raises(LLMPermissionError) as e:
        p.chat("gpt-4.1-mini", [{"role": "user", "content": "x"}])
    assert KEY not in str(e.value) and "***" in str(e.value)
    assert KEY not in repr(p.key_ref)


def test_missing_key_and_bad_url_are_refused(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY")
    p, t = provider()
    with pytest.raises(ProviderConfigError, match="absent"):
        p.chat("gpt-4.1-mini", [{"role": "user", "content": "x"}])
    assert t.requests == [] and check("llm", "openai", p).state == "ko"
    with pytest.raises(ProviderConfigError, match="https"):
        OpenAILLMProvider(SecretRef.parse("env:OPENAI_API_KEY"), base_url="http://api.openai.com/v1")


def test_list_models_from_api_when_no_allowlist():
    p, t = provider(resp({"data": [{"id": "gpt-4.1"}, {"id": "text-embedding-3-small"}, {"id": "o3-mini"},
                                   {"id": "whisper-1"}]}), models=())
    assert [m["name"] for m in p.list_models()] == ["gpt-4.1", "o3-mini"]
    assert t.requests[0]["method"] == "GET" and t.requests[0]["url"].endswith("/models")


def test_health_ok_and_secret_reader_route():
    t = FakeTransport(resp({"data": []}))
    p = OpenAILLMProvider(SecretRef.parse("secret:ai-studio/openai-key"), enabled=True, transport=t,
                          secret_reader=lambda scope, k: KEY if (scope, k) == ("ai-studio", "openai-key") else None)
    st = check("llm", "openai", p)
    assert st.state == "ok" and t.requests[0]["timeout"] == 10.0


def test_build_llm_reads_environment(monkeypatch):
    monkeypatch.setenv("AI_STUDIO_OPENAI_ENABLED", "true")
    monkeypatch.setenv("AI_STUDIO_OPENAI_KEY_REF", "secret:ai-studio/openai-key")
    monkeypatch.setenv("AI_STUDIO_OPENAI_TIMEOUT_S", "30")
    p = build_llm(SimpleNamespace(), SimpleNamespace(), "u")
    assert p.enabled and str(p.key_ref) == "secret:ai-studio/openai-key" and p.timeout_s == 30.0
    monkeypatch.setenv("AI_STUDIO_OPENAI_KEY_REF", KEY)       # une valeur au lieu d'une référence
    with pytest.raises(ProviderConfigError, match="valeur de secret"):
        build_llm(SimpleNamespace(), SimpleNamespace(), "u")
