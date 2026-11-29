"""R7 — Centralisation des appels LLM : le Core (Runtime, Orchestrator, HAKIM, Designers) sur LLMProvider.

Tests avec un MockLLMProvider conforme au contrat, sans SDK Databricks.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from backend import llm_calls as L
from backend.agent_runtime import AgentConfig, AgentRuntime
from backend.providers import llm as P
from backend.providers.errors import CapabilityNotSupported, LLMError, LLMPermissionError, LLMRateLimited
from backend.tool_registry import ToolContext, ToolRegistry, ToolSpec

ROOT = Path(__file__).resolve().parents[1]
ECHO = ToolSpec(tool_id="echo", name="Echo", category="Test", description="renvoie le texte",
                input_schema={"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
                output_schema={"type": "object"}, executor="tools.testing:echo")


class MockLLMProvider:
    """LLMProvider simulé : réponses programmées, capacités déclarées, journal des appels, erreurs injectées."""

    def __init__(self, replies=(), caps: P.LLMCapabilities | None = None, error: Exception | None = None):
        self.replies, self.calls, self.error = list(replies), [], error
        self.caps = caps or P.LLMCapabilities(tool_calling=True, streaming=True, structured_output=True)

    def list_models(self):
        return [{"name": "mock-chat", "task": "chat"}]

    def capabilities(self, model):
        return self.caps

    def _answer(self, kind, model, messages, tools, temperature, max_tokens, response_format):
        self.calls.append({"kind": kind, "model": model, "tools": tools, "temperature": temperature,
                           "max_tokens": max_tokens, "response_format": response_format, "n": len(messages)})
        if self.error:
            raise self.error
        if tools and not self.caps.tool_calling:
            raise CapabilityNotSupported("tool_calling")
        if response_format and not self.caps.structured_output:
            raise CapabilityNotSupported("structured_output")
        r = self.replies.pop(0)
        return {"message": r.get("message", r), "usage": P.normalize_usage({"input_tokens": 4, "output_tokens": 6}),
                "finish_reason": r.get("finish_reason", "stop") if "message" in r else "stop"}

    def chat(self, model, messages, tools=None, temperature=None, max_tokens=P.DEFAULT_MAX_TOKENS,
             response_format=None):
        return self._answer("chat", model, messages, tools, temperature, max_tokens, response_format)

    def chat_stream(self, model, messages, tools=None, temperature=None, max_tokens=P.DEFAULT_MAX_TOKENS,
                    on_text=None, response_format=None):
        r = self._answer("stream", model, messages, tools, temperature, max_tokens, response_format)
        text = r["message"].get("content") or ""
        for i in range(0, len(text), 4):
            on_text and on_text(text[i:i + 4])
        return r


def call(i, name, args):
    return {"id": i, "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}


def cfg(**kw):
    base = dict(agent_id="a", version=1, name="t", model_endpoint="mock-chat", instructions="Test.",
                tool_ids=["echo"], max_iterations=4, temperature=0.3)
    base.update(kw)
    return AgentConfig(**base)


def runtime(llm):
    return AgentRuntime(llm, ToolRegistry([ECHO]), ToolContext())


TOOL_TURN = [{"role": "assistant", "content": "", "tool_calls": [call("c1", "echo", {"text": "bonjour"})]},
             {"role": "assistant", "content": "Résultat : bonjour"}]


# --- Contrat ---------------------------------------------------------------------------------------------------
def test_mock_satisfies_llm_contract():
    assert isinstance(MockLLMProvider(), P.LLMProvider)


# --- Runtime : chat, outils, jetons ----------------------------------------------------------------------------
def test_runtime_tool_calling_through_provider():
    llm = MockLLMProvider(TOOL_TURN)
    res = runtime(llm).run(cfg(), [{"role": "user", "content": "dis bonjour"}])
    assert res.final_text == "Résultat : bonjour" and [e.status for e in res.events] == ["succes"]
    assert [c["kind"] for c in llm.calls] == ["chat", "chat"]
    assert all(c["model"] == "mock-chat" and c["temperature"] == 0.3 for c in llm.calls)
    assert {t["function"]["name"] for t in llm.calls[0]["tools"]} == {"echo"}
    assert llm.calls[0]["max_tokens"] == P.DEFAULT_MAX_TOKENS          # défaut du fournisseur (inchangé)
    assert res.usage == {"prompt_tokens": 8, "completion_tokens": 12, "total_tokens": 20}


def test_runtime_streaming_through_provider():
    llm = MockLLMProvider([{"role": "assistant", "content": "Bonjour Paris"}])
    rt, seen = runtime(llm), []
    rt.on_text = seen.append
    res = rt.run(cfg(tool_ids=[]), [{"role": "user", "content": "salut"}])
    assert res.final_text == "Bonjour Paris" and llm.calls[0]["kind"] == "stream"
    assert seen[0] is None and "".join(x for x in seen if x) == "Bonjour Paris"
    assert llm.calls[0]["tools"] is None


def test_runtime_truncated_tool_call_is_not_executed():
    llm = MockLLMProvider([{"message": TOOL_TURN[0], "finish_reason": "length"},
                           {"role": "assistant", "content": "Découpé."}])
    res = runtime(llm).run(cfg(), [{"role": "user", "content": "x"}])
    assert [e.status for e in res.events] == ["erreur"] and res.final_text == "Découpé."


# --- Capacités et erreurs normalisées --------------------------------------------------------------------------
def test_capability_refusal_is_propagated_not_hidden():
    llm = MockLLMProvider(TOOL_TURN, caps=P.LLMCapabilities(tool_calling=False))
    with pytest.raises(CapabilityNotSupported):
        runtime(llm).run(cfg(), [{"role": "user", "content": "x"}])


@pytest.mark.parametrize("err", [LLMPermissionError("403"), LLMRateLimited("429"), LLMError("boom")])
def test_normalized_errors_reach_caller_with_their_type(err):
    with pytest.raises(type(err)):
        runtime(MockLLMProvider(error=err)).run(cfg(), [{"role": "user", "content": "x"}])


def test_call_model_requires_a_provider():
    with pytest.raises(LLMError):
        L.call_model(None, "m", [])


# --- Sortie structurée ------------------------------------------------------------------------------------------
def test_structured_output_when_supported():
    llm = MockLLMProvider([{"role": "assistant", "content": '{"score": 3}'}])
    usage = {}
    out = L.call_structured(llm, "mock-chat", [{"role": "user", "content": "note"}],
                            {"type": "object", "properties": {"score": {"type": "integer"}}}, usage=usage)
    assert out == {"score": 3} and llm.calls[0]["response_format"]["type"] == "json_schema"
    assert usage["total_tokens"] == 10


def test_structured_output_refused_without_capability_and_without_call():
    llm = MockLLMProvider([{"role": "assistant", "content": "{}"}], caps=P.LLMCapabilities(structured_output=False))
    with pytest.raises(CapabilityNotSupported):
        L.call_structured(llm, "m", [], {"type": "object"})
    assert llm.calls == []


def test_structured_output_invalid_json_is_an_llm_error():
    with pytest.raises(LLMError, match="JSON"):
        L.call_structured(MockLLMProvider([{"role": "assistant", "content": "pas du json"}]), "m", [], {})


# --- Databricks : même comportement via le fournisseur (non-régression) ----------------------------------------
class FakeModelClient:
    """Imite backend.model_client.ModelClient (même forme de réponse), sans SDK."""

    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def list_chat_endpoints(self):
        return [{"name": "databricks-claude", "task": "llm/v1/chat"}]

    def chat(self, endpoint, messages, tools=None, temperature=None, max_tokens=8192, response_format=None):
        self.calls.append((endpoint, tools is not None, temperature, max_tokens))
        return {"message": self.replies.pop(0), "usage": {"total_tokens": 10}, "finish_reason": "stop"}

    def chat_stream(self, endpoint, messages, tools=None, temperature=None, max_tokens=8192, on_text=None,
                    response_format=None):
        r = self.chat(endpoint, messages, tools, temperature, max_tokens)
        on_text and on_text(r["message"].get("content") or "")
        return r


def test_databricks_provider_in_runtime_matches_pre_r7_calls():
    from backend.providers.databricks_llm import DatabricksLLMProvider
    mc = FakeModelClient(TOOL_TURN)
    res = runtime(DatabricksLLMProvider(mc)).run(cfg(model_endpoint="databricks-claude"),
                                                [{"role": "user", "content": "dis bonjour"}])
    assert res.final_text == "Résultat : bonjour"
    assert mc.calls == [("databricks-claude", True, 0.3, 8192)] * 2      # mêmes paramètres qu'avant R7
    assert DatabricksLLMProvider(mc).list_models() == [{"name": "databricks-claude", "task": "chat"}]


def test_databricks_custom_endpoint_refuses_structured_output():
    from backend.providers.databricks_llm import DatabricksLLMProvider
    llm = DatabricksLLMProvider(FakeModelClient([]))
    assert L.supports(llm, "databricks-claude", "structured_output")
    with pytest.raises(CapabilityNotSupported):
        L.call_structured(llm, "mon-endpoint", [], {"type": "object"})


# --- Garde-fous statiques ---------------------------------------------------------------------------------------
def _py(*dirs):
    for d in dirs:
        for f in (ROOT / d).rglob("*.py"):
            rel = f.relative_to(ROOT).as_posix()
            if not rel.startswith(("backend/providers/", "backend/saas/")) and rel != "backend/model_client.py":
                yield rel, f.read_text(encoding="utf-8")


def test_model_client_only_in_provider_layer():
    bad = [p for p, t in _py("backend", "tools", "ui", "views") if re.search(r"\bModelClient\b|model_client", t)]
    assert bad == []


def test_core_calls_models_only_through_llm_calls():
    bad = [p for p, t in _py("backend", "tools") if p != "backend/llm_calls.py"
           and re.search(r"\.(chat|chat_stream)\(", t)]
    assert bad == []
    for p in ("backend/agent_runtime.py", "backend/agent_designer.py", "backend/tool_designer.py"):
        assert "call_model(" in (ROOT / p).read_text(encoding="utf-8")


def test_ui_builds_core_with_user_llm_provider():
    st = (ROOT / "ui/state.py").read_text(encoding="utf-8")
    assert st.count("user_llm()") >= 5 and "user_providers().llm" in st
    assert "state.user_llm()" in (ROOT / "views/hakim.py").read_text(encoding="utf-8")


def test_core_runs_without_databricks_sdk():
    code = r'''
import sys, importlib.abc
class Block(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name == "databricks" or name.startswith("databricks."):
            raise ImportError("SDK Databricks interdit : " + name)
sys.meta_path.insert(0, Block())
sys.path.insert(0, "tests")
import backend.orchestrator, backend.agent_designer, backend.tool_designer, backend.hakim
import test_llm_centralization as t
for n in ["test_mock_satisfies_llm_contract", "test_runtime_tool_calling_through_provider",
          "test_runtime_streaming_through_provider", "test_runtime_truncated_tool_call_is_not_executed",
          "test_capability_refusal_is_propagated_not_hidden", "test_structured_output_when_supported",
          "test_structured_output_refused_without_capability_and_without_call",
          "test_databricks_provider_in_runtime_matches_pre_r7_calls"]:
    getattr(t, n)()
assert not [m for m in sys.modules if m == "databricks" or m.startswith("databricks.")]
print("OK-SANS-SDK")
'''
    r = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120,
                       env={"PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"})
    assert r.returncode == 0 and "OK-SANS-SDK" in r.stdout, r.stderr[-2000:]
