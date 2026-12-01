"""V1 L11 : OPT-04 (exécution parallèle des lectures, désactivée par défaut) et script de recette par parcours."""
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from backend.agent_runtime import AgentConfig, AgentRuntime
from backend.providers.memory_llm import MockLLMProvider, say
from backend.runtime.options import RuntimeOptions
from backend.tool_registry import ToolContext, ToolRegistry, ToolSpec

ROOT = Path(__file__).resolve().parents[1]
SEEN: list = []


def slow_read(ctx, n: int = 0):
    SEEN.append((n, threading.get_ident()))
    time.sleep(0.2)
    return {"n": n}


def write_tool(ctx, n: int = 0):
    SEEN.append((n, "w"))
    return {"n": n}


class Reg(ToolRegistry):
    """Registre de test : exécute les fonctions locales (la liste blanche des exécuteurs reste celle de l'App)."""

    def run(self, spec, ctx, args):
        return {"slow_read": slow_read, "write_tool": write_tool}[spec.executor.split(":")[1]](ctx, **args)


def _spec(tid, fn, ro=True, conf=False):
    return ToolSpec(tool_id=tid, name=tid, category="Test", description=tid,
                    input_schema={"type": "object", "properties": {"n": {"type": "integer"}}},
                    output_schema={"type": "object"}, executor=f"tests.test_v1_l11_recette:{fn}", read_only=ro,
                    requires_confirmation=conf)


def _multi(*names):
    return {"role": "assistant", "content": "", "tool_calls": [
        {"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps({"n": i})}}
        for i, n in enumerate(names)]}


def _run(names, parallel, specs):
    SEEN.clear()
    rt = AgentRuntime(MockLLMProvider([_multi(*names), say("ok")]), Reg(specs), ToolContext(user_email="u@sncf.fr"))
    rt.options = RuntimeOptions(meter=False, audit=False, parallel=parallel)
    cfg = AgentConfig("a", 1, "A", "mock-chat", "x", [s.tool_id for s in specs], max_iterations=3)
    t0 = time.monotonic()
    r = rt.run(cfg, [{"role": "user", "content": "q"}])
    return r, time.monotonic() - t0


def test_opt04_off_by_default_and_bounded(monkeypatch):
    monkeypatch.delenv("AI_STUDIO_PARALLEL_TOOLS", raising=False)
    assert RuntimeOptions.from_env().parallel == 0
    monkeypatch.setenv("AI_STUDIO_PARALLEL_TOOLS", "99")
    assert RuntimeOptions.from_env().parallel == 8


def test_opt04_parallel_reads_keep_order_and_results():
    specs = [_spec("r1", "slow_read"), _spec("r2", "slow_read"), _spec("r3", "slow_read")]
    seq, t_seq = _run(["r1", "r2", "r3"], 0, specs)
    assert len({t for _, t in SEEN}) == 1                       # désactivé : un seul fil
    par, t_par = _run(["r1", "r2", "r3"], 4, specs)
    assert [e.tool_id for e in par.events] == ["r1", "r2", "r3"]
    assert [e.result for e in par.events] == [{"n": 0}, {"n": 1}, {"n": 2}]
    assert all(e.status == "succes" for e in par.events) and len({t for _, t in SEEN}) > 1
    assert t_par < t_seq * 0.7 and par.final_text == seq.final_text == "ok"


def test_opt04_never_parallel_with_write_or_confirmation():
    specs = [_spec("r1", "slow_read"), _spec("w1", "write_tool", ro=False, conf=True)]
    r, _ = _run(["r1", "w1"], 4, specs)
    assert r.pending and r.pending["tool"] == "w1" and [n for n, _ in SEEN] == [0]   # séquentiel, confirmation demandée
    rt = AgentRuntime(MockLLMProvider([]), Reg(specs), ToolContext(user_email="u@sncf.fr"))
    rt.options = RuntimeOptions(parallel=4)
    by = {s.tool_id: s for s in specs}
    assert not rt._parallel_ok([{"function": {"name": "r1"}}], by, None)
    assert not rt._parallel_ok([{"function": {"name": "r1"}}, {"function": {"name": "inconnu"}}], by, None)
    assert rt._parallel_ok([{"function": {"name": "r1"}}, {"function": {"name": "r1"}}], by, None)


def test_recette_script_lists_parcours():
    out = subprocess.run([sys.executable, str(ROOT / "tests/recette_v1.py"), "--liste"], capture_output=True,
                         text=True, cwd=ROOT, env={**os.environ}, timeout=60)
    plan = json.loads(out.stdout)["parcours"]
    assert set(plan) >= {"A", "B", "E", "G"}
    for p in plan.values():
        assert p["tests"] and all((ROOT / f).exists() for f in p["tests"])
