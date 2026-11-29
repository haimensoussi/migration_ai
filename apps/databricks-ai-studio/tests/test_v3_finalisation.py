"""V0.3 finalisation : reprises réseau, modèles agent/équipe, RAG de bout en bout, harnais (hors ligne)."""
import io
import json
import urllib.error

import pytest

from backend.providers import factory as F
from backend.providers.errors import LLMError, LLMPermissionError, LLMRateLimited, ProviderConfigError
from backend.providers.memory_extra import HashEmbeddingProvider, InMemoryVectorStore, MemoryStorage
from backend.providers.memory_llm import MockLLMProvider, say
from backend.providers.openai_llm import OpenAILLMProvider
from backend.providers.profiles import WorkspaceProviderProfile
from backend.providers.resolver import resolve_agent_model
from backend.providers.retry import with_retry
from backend.providers.secrets import SecretRef
from backend.services.documents import DocumentService
from backend.services.observability import MetricsRecorder
from backend.services.power_automate_gateway import PowerAutomateGateway
from backend.services.rag import NO_ANSWER, RagService


class S:
    default_model = "databricks-claude-sonnet-4-6"
    llm_provider = "databricks"


def _openai(transport, monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test-retry-123")
    p = OpenAILLMProvider(SecretRef.parse("env:OPENAI_API_KEY"), enabled=True, transport=transport, models=("gpt-4.1",))
    p._sleep = lambda s: None
    return p


def _http(code, headers=None):
    return urllib.error.HTTPError("https://api.openai.com/v1/x", code, "x", headers or {}, io.BytesIO(b"{}"))


OK = json.dumps({"choices": [{"message": {"role": "assistant", "content": "ok"}, "finish_reason": "stop"}],
                 "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}).encode()


@pytest.mark.parametrize("first", [_http(429, {"Retry-After": "1"}), _http(503), urllib.error.URLError(OSError("refused"))])
def test_openai_retries_transient_errors(monkeypatch, first):
    calls = []
    def transport(req, timeout):
        calls.append(1)
        if len(calls) == 1:
            raise first
        return io.BytesIO(OK)
    p = _openai(transport, monkeypatch)
    assert p.chat("gpt-4.1", [{"role": "user", "content": "x"}])["message"]["content"] == "ok" and len(calls) == 2


@pytest.mark.parametrize("code,exc", [(401, LLMPermissionError), (400, LLMError)])
def test_openai_never_retries_permission_or_bad_request(monkeypatch, code, exc):
    calls = []
    def transport(req, timeout):
        calls.append(1)
        raise _http(code)
    with pytest.raises(exc):
        _openai(transport, monkeypatch).chat("gpt-4.1", [{"role": "user", "content": "x"}])
    assert len(calls) == 1


def test_openai_unreachable_message_names_host(monkeypatch):
    def transport(req, timeout):
        raise urllib.error.URLError(OSError("blocked"))
    with pytest.raises(LLMError, match="api.openai.com:443"):
        _openai(transport, monkeypatch).chat("gpt-4.1", [{"role": "user", "content": "x"}])


def test_retry_bounds_and_backoff():
    sleeps = []
    with pytest.raises(LLMRateLimited):
        with_retry(lambda: (_ for _ in ()).throw(LLMRateLimited("q")), attempts=3, sleep=sleeps.append)
    assert sleeps == [0.5, 1.0]


def test_gateway_retries_reads_only():
    n = {"c": 0}
    def flaky(p):
        n["c"] += 1
        if n["c"] == 1:
            raise RuntimeError("Flux Power Automate injoignable : timeout")
        return {"ok": True}
    gw = PowerAutomateGateway(post=flaky, check=lambda t: None, recorder=MetricsRecorder(), sleep=lambda s: None)
    assert gw.post({"sessionId": "s"}, kind="office_read") == {"ok": True} and n["c"] == 2
    n["c"] = 0
    with pytest.raises(RuntimeError):
        gw.post({"sessionId": "s"}, kind="office_send")
    assert n["c"] == 1                       # jamais de double envoi


def test_agent_team_workspace_model_priority(monkeypatch):
    prof = WorkspaceProviderProfile("ws", {}, {"llm": "databricks-qwen35-122b-a10b",
                                               "team:t1": "databricks-gemma-3-12b"}, {})
    assert resolve_agent_model(S, prof, "databricks-claude-opus-4-1", "t1").model == "databricks-claude-opus-4-1"
    r = resolve_agent_model(S, prof, "inherit", "t1")
    assert (r.model, r.source) == ("databricks-gemma-3-12b", "equipe")
    assert resolve_agent_model(S, prof, "", "autre").source == "workspace"
    assert resolve_agent_model(S, None, "inherit").source == "global"
    with pytest.raises(ProviderConfigError):
        resolve_agent_model(S, prof, "openai:gpt-4.1")          # OpenAI non validé : refus explicite
    monkeypatch.setattr(F, "_VALIDATED", set(F._VALIDATED) | {("llm", "openai")})
    assert resolve_agent_model(S, prof, "openai:gpt-4.1").provider == "openai"


def test_runtime_uses_model_resolver():
    from backend.agent_runtime import AgentConfig, AgentRuntime
    from backend.tool_registry import ToolContext, ToolRegistry
    llm = MockLLMProvider([say("réponse")], models=("databricks-gemma-3-12b",))
    rt = AgentRuntime(llm, ToolRegistry([]), ToolContext.__new__(ToolContext))
    rt.model_resolver = lambda cfg: "databricks-gemma-3-12b"
    res = rt.run(AgentConfig("a", 1, "A", "inherit", "Tu aides."), [{"role": "user", "content": "x"}])
    assert res.final_text == "réponse"


def _rag(llm):
    st = MemoryStorage()
    st.write("/Volumes/test/kb/drg.md", "La DRG AURA BFC compte 539 gares.\n\nArgenteuil est une gare de segment B.".encode())
    st.write("/Volumes/test/kb/ter.md", "La régularité TER Grand Est atteint 91 % en 2025.".encode())
    docs = DocumentService(storage=st, embedding=HashEmbeddingProvider(), vector_store=InMemoryVectorStore())
    for f in ("drg.md", "ter.md"):
        docs.ingest_file(f"/Volumes/test/kb/{f}", "kb")
    return RagService(docs, llm, "mock-chat", k=2)


def test_rag_end_to_end_cites_sources():
    llm = MockLLMProvider([say("La DRG AURA BFC compte 539 gares [1].")])
    seen = []
    chat = llm.chat
    llm.chat = lambda model, messages, **kw: seen.append(messages) or chat(model, messages, **kw)
    out = _rag(llm).answer("kb", "Combien de gares compte la DRG AURA BFC ?")
    assert out["used"] == [1] and out["sources"][0]["source"] == "/Volumes/test/kb/drg.md"
    assert "539 gares" in seen[0][1]["content"] and "[1] (source : /Volumes/test/kb/drg.md)" in seen[0][1]["content"]


def test_rag_without_hits_does_not_call_model():
    llm = MockLLMProvider([])
    rag = _rag(llm)
    rag.min_score = 10.0
    assert rag.answer("kb", "question hors corpus")["answer"] == NO_ANSWER


def test_databricks_embedding_and_vector_store_validated():
    from backend.services import provider_center as pc
    st = {(c["family"], c["name"]): c["status"] for c in F.catalogue()}
    assert st[("embedding", "databricks")] == st[("vector_store", "databricks")] == "validé"
    assert st[("embedding", "openai")] == st[("storage", "databricks")] == "disponible"     # inchangés
    assert pc.activable("embedding") == ["databricks"] and pc.activable("vector_store") == ["databricks"]
    assert pc.activable("storage") == []


def test_profile_empty_choice_is_labelled_global():
    from backend.providers.resolver import _global_provider
    assert _global_provider("embedding", S) == "databricks"
    src = open("views/providers.py", encoding="utf-8").read()
    assert 'format_func=_label(f)' in src and "configuration globale (" in src


def test_storage_root_must_be_a_volume():
    from backend.providers.databricks_factory import _roots
    from backend.providers.databricks_storage import DatabricksVolumeStorage

    class Files:
        def list_directory_contents(self, p):
            return []
    with pytest.raises(ProviderConfigError, match="Volume attendu"):
        DatabricksVolumeStorage(Files(), ("/Volumes/dataops_dev/ai_studio/",)).health()
    assert DatabricksVolumeStorage(Files(), ("/Volumes/dataops_dev/ai_studio/documents/",)).health() is True
    assert _roots(S) == ("/Volumes/dataops_dev/ai_studio/documents/",)
