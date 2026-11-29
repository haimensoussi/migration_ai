"""V0.2 lot L0-B : OPT-01, OPT-02, OPT-07, OPT-08, OPT-10, OPT-18 (hors ligne)."""
import json

import pytest

from backend import hakim
from backend.agent_runtime import AgentConfig, AgentRuntime
from backend.providers.memory_llm import MockLLMProvider, call_tool, say
from backend.runtime import benchmark as B
from backend.runtime import context as C
from backend.runtime import tool_selection as TS
from backend.runtime.identity_audit import AUDIT, evaluate
from backend.runtime.metering import LEDGER, UsageLedger, TurnUsage, cost_usd
from backend.runtime.options import RuntimeOptions
from backend.tool_registry import ToolContext, ToolRegistry

SPECS = {s.tool_id: s for s in hakim.TOOLS}
CASES = [("Quelles équipes existent dans la plateforme ?", "lister_equipes"),
         ("Crée un graphique des fréquentations par gare", "creer_visuel"),
         ("Exporte ces résultats dans un fichier Excel", "exporter_excel"),
         ("Lance la découverte des données pour la transformation", "transformation_decouvrir"),
         ("Diagnostique l'échec de l'agent @ventes", "diagnostiquer_echec"),
         ("Quels KPI EIA pour le domaine Gares ?", "eia_kpi"),
         ("Prépare une mission pour l'équipe", "eia_preparer_mission"),
         ("Compare les versions de l'agent", "comparer_versions")]


def _cfg(ids=None, it=4):
    return AgentConfig("hakim", 1, "HAKIM", "mock-chat", "Tu es HAKIM.", list(ids or SPECS), max_iterations=it)


def _rt(script, specs=None):
    reg = ToolRegistry(B.stub_specs(specs or hakim.TOOLS))
    return AgentRuntime(MockLLMProvider(script), reg, ToolContext(user_email="u@sncf.fr"))


# --- OPT-01 ----------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("question,expected", CASES)
def test_tool_selection_keeps_the_relevant_tool(question, expected):
    ids = TS.select(SPECS, [{"role": "user", "content": question}], k=12)
    assert expected in ids and len(ids) <= 12


def test_tool_selection_never_reduces_small_agents_or_unknown_requests():
    small = dict(list(SPECS.items())[:5])
    assert TS.select(small, [{"role": "user", "content": "x"}], k=12) == list(small)
    assert TS.select(SPECS, [{"role": "user", "content": "zzz qqq"}], k=12) == list(SPECS)


def test_tool_selection_keeps_tools_used_earlier():
    msgs = [{"role": "user", "content": "équipes"}, call_tool("archiver"), {"role": "tool", "tool_call_id": "c", "content": "{}"},
            {"role": "user", "content": "Quelles équipes existent ?"}]
    assert "archiver" in TS.select(SPECS, msgs, k=6)


def test_runtime_offers_fewer_schemas_but_keeps_authorization():
    rt = _rt([call_tool("exporter_excel"), say("Fait.")])          # outil hors sélection : toujours autorisé
    r = rt.run(_cfg(), [{"role": "user", "content": "Quelles équipes existent ?"}])
    offered = rt.model.calls[0]["tools"]
    assert len(offered) <= 12 and "lister_equipes" in offered and "exporter_excel" not in offered
    ev = r.events[0]          # exécuté (arguments validés par le registre), jamais refusé pour « non autorisé »
    assert ev.tool_id == "exporter_excel" and "non autorisé" not in (ev.error or "") and r.final_text == "Fait."
    assert r.metrics["outils_disponibles"] == len(hakim.TOOLS) and r.metrics["outils_offerts"] <= 12


def test_runtime_options_off_is_strict_v01_behaviour():
    rt = _rt([say("ok")])
    rt.options = RuntimeOptions.off()
    rt.run(_cfg(), [{"role": "user", "content": "Quelles équipes existent ?"}])
    assert len(rt.model.calls[0]["tools"]) == len(hakim.TOOLS)


# --- OPT-02 ----------------------------------------------------------------------------------------------------------
def test_context_compaction_keeps_structure_and_recent_messages():
    big = json.dumps({"status": "succes", "result": "x" * 20000})
    msgs = [{"role": "system", "content": "S"}]
    for i in range(6):
        msgs += [call_tool("explorer_donnees", call_id=f"c{i}"), {"role": "tool", "tool_call_id": f"c{i}", "content": big}]
    msgs.append({"role": "user", "content": "suite"})
    out, rep = C.compact(msgs, budget_tokens=8000, keep_last=3)
    assert rep["apres"] < rep["avant"] and rep["compactes"] >= 1 and len(out) == len(msgs)
    assert [m["role"] for m in out] == [m["role"] for m in msgs]
    assert out[-2]["content"] == big and msgs[2]["content"] == big           # récents intacts, original intact
    assert json.loads(out[2]["content"])["compacte"] is True


def test_context_under_budget_is_untouched():
    msgs = [{"role": "user", "content": "bonjour"}]
    assert C.compact(msgs)[0] is msgs


# --- OPT-07 / OPT-08 -------------------------------------------------------------------------------------------------
def test_cost_is_never_invented(monkeypatch):
    assert cost_usd("m", 1000, 1000, {}) is None
    assert cost_usd("m", 1_000_000, 500_000, {"m": (3.0, 15.0)}) == 10.5
    monkeypatch.setenv("AI_STUDIO_MODEL_PRICES", '{"mock-chat": [1, 2]}')
    led = UsageLedger()
    led.add(TurnUsage("a", "mock-chat", prompt_tokens=1_000_000, completion_tokens=0, total_tokens=1_000_000))
    led.add(TurnUsage("a", "autre", total_tokens=10))
    s = led.summary()[0]
    assert s["cout_usd"] == 1.0 and s["cout_non_evalue"] == 1 and s["jetons"] == 1_000_010


def test_runtime_records_turn_usage():
    n = len(LEDGER.rows())
    _rt([call_tool("lister_equipes"), say("Voici.")]).run(_cfg(), [{"role": "user", "content": "Quelles équipes ?"}])
    row = LEDGER.rows()[-1]
    assert len(LEDGER.rows()) == n + 1 and row["agent_id"] == "hakim" and row["model_calls"] == 2
    assert row["tool_calls"] == 1 and row["total_tokens"] > 0 and row["tool_schema_tokens"] > 0


# --- OPT-18 ----------------------------------------------------------------------------------------------------------
def test_identity_audit_records_each_tool_call_and_flags_gaps():
    n = len(AUDIT.rows())
    _rt([call_tool("lister_equipes"), say("ok")]).run(_cfg(), [{"role": "user", "content": "équipes"}])
    rec = AUDIT.rows()[-1]
    assert len(AUDIT.rows()) == n + 1 and rec["acted_as"] == "u@sncf.fr" and rec["conforme"]
    spec = SPECS["creer_agent"]
    bad = evaluate(spec, ToolContext(user_email=""), "succes")
    assert not bad.conforme and "sans identité" in bad.motif
    import dataclasses
    w = evaluate(dataclasses.replace(spec, identity="app", read_only=False, requires_confirmation=False),
                 ToolContext(user_email="u"), "succes")
    assert not w.conforme and "sans validation" in w.motif


# --- OPT-10 ----------------------------------------------------------------------------------------------------------
def test_benchmark_offline_shows_schema_gain_without_quality_loss():
    scen = [B.Scenario(f"s{i}", _cfg(), [{"role": "user", "content": q}], expect_tools=[t]) for i, (q, t) in enumerate(CASES)]
    order = []
    for _, t in CASES:                                     # référence puis optimisé, même script
        order += [[call_tool(t), say("Réponse.")], [call_tool(t), say("Réponse.")]]
    scripts = iter(order)
    rep = B.run(scen, lambda: _rt(next(scripts)), repeat=1)
    assert rep["non_regression"] is True
    assert rep["gains"]["schema_tokens"] >= 0.6 and rep["gains"]["tools_offered"] >= 0.7
