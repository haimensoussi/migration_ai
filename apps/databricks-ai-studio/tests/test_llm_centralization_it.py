"""R7 — intégration RÉELLE : Runtime, Designers et sortie structurée sur DatabricksLLMProvider (Model Serving).

Ignorés par défaut. Lancement : DISCOVERY_IT=1 pytest tests/test_llm_centralization_it.py
Aucune écriture de données ; quelques appels de modèle sous l'identité courante.
"""
import os

import pytest

pytestmark = pytest.mark.skipif(os.environ.get("DISCOVERY_IT") != "1", reason="intégration Databricks désactivée")

MODEL = os.environ.get("AI_STUDIO_DEFAULT_MODEL", "databricks-claude-sonnet-4-6")   # = défaut de backend/config.py


@pytest.fixture(scope="module")
def llm():
    from databricks.sdk import WorkspaceClient
    from backend.model_client import ModelClient
    from backend.providers.databricks_llm import DatabricksLLMProvider
    return DatabricksLLMProvider(ModelClient(WorkspaceClient()))


def test_model_is_listed(llm):
    assert MODEL in {m["name"] for m in llm.list_models()}


def test_runtime_tool_loop_and_streaming_real(llm):
    from backend.agent_runtime import AgentConfig, AgentRuntime
    from backend.tool_registry import ToolContext, ToolRegistry, ToolSpec
    echo = ToolSpec(tool_id="echo", name="Echo", category="Test", description="Renvoie le texte fourni. À appeler.",
                    input_schema={"type": "object", "properties": {"text": {"type": "string"}}, "required": ["text"]},
                    output_schema={"type": "object"}, executor="tools.testing:echo")
    rt, seen = AgentRuntime(llm, ToolRegistry([echo]), ToolContext()), []
    rt.on_text = seen.append
    cfg = AgentConfig(agent_id="it", version=1, name="it", model_endpoint=MODEL, tool_ids=["echo"], max_iterations=4,
                      instructions="Appelle l'outil echo avec le texte 'rail', puis réponds uniquement par le résultat.")
    res = rt.run(cfg, [{"role": "user", "content": "Vas-y."}])
    assert [e.tool_id for e in res.events] == ["echo"] and res.events[0].status == "succes"
    assert "rail" in (res.final_text or "").lower() and any(seen) and seen[0] is None
    assert res.usage.get("total_tokens", 0) > 0


def test_structured_output_real(llm):
    from backend.llm_calls import call_structured
    out = call_structured(llm, MODEL, [{"role": "user", "content": "Combien font 2 + 3 ? Réponds au format demandé."}],
                          {"type": "object", "properties": {"resultat": {"type": "integer"}}, "required": ["resultat"],
                           "additionalProperties": False})
    assert out == {"resultat": 5}


def test_unknown_endpoint_is_normalized_error(llm):
    from backend.llm_calls import call_model
    from backend.providers.errors import LLMError
    with pytest.raises(LLMError):
        call_model(llm, "zz-endpoint-inexistant-r7", [{"role": "user", "content": "x"}])
