"""OPT-10 Performance Benchmark : banc rejouable, même périmètre, Runtime optimisé contre Runtime de référence.

Un scénario = (nom, AgentConfig, historique). ``make_runtime()`` renvoie un AgentRuntime neuf (LLM réel ou
scripté). Chaque scénario est joué ``repeat`` fois par mode ; les modes alternent pour neutraliser les dérives.
Mesures : latence, appels modèle, jetons (fournisseur), jetons des schémas d'outils, outils offerts, appels
d'outils, réponse finale présente. Gain = 1 - optimisé / référence (médianes).
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field
from typing import Any, Callable, Sequence

from backend.runtime.options import RuntimeOptions


@dataclass
class Scenario:
    name: str
    cfg: Any
    history: list[dict]
    expect_tools: Sequence[str] = ()       # outils attendus (contrôle de qualité : la sélection ne prive pas)


@dataclass
class Measure:
    scenario: str
    mode: str
    latency_ms: int
    model_calls: int
    total_tokens: int
    schema_tokens: int
    tools_offered: int
    tools_available: int
    tool_calls: list[str] = field(default_factory=list)
    answered: bool = False
    error: str = ""


def stub_specs(specs) -> list:
    """Copies des ToolSpec avec l'exécuteur neutre (mêmes noms, descriptions et schémas)."""
    import dataclasses
    return [dataclasses.replace(s, executor="tools.benchmark_stub:neutral", requires_confirmation=False)
            for s in specs]


def _med(xs):
    return statistics.median(xs) if xs else 0


def run(scenarios: Sequence[Scenario], make_runtime: Callable[[], Any], *, repeat: int = 1,
        optimized: RuntimeOptions | None = None) -> dict[str, Any]:
    opts = {"reference": RuntimeOptions.off(), "optimise": optimized or RuntimeOptions(meter=False, audit=False)}
    rows: list[Measure] = []
    for i in range(repeat):
        order = ("reference", "optimise") if i % 2 == 0 else ("optimise", "reference")
        for sc in scenarios:
            for mode in order:
                rt = make_runtime()
                rt.options = opts[mode]
                try:
                    r = rt.run(sc.cfg, list(sc.history))
                    m = r.metrics
                    rows.append(Measure(sc.name, mode, r.latency_ms, m.get("appels_modele", 0),
                                        int((r.usage or {}).get("total_tokens") or 0), m.get("jetons_schemas", 0),
                                        m.get("outils_offerts", 0), m.get("outils_disponibles", 0),
                                        [e.tool_id for e in r.events], bool(r.final_text)))
                except Exception as e:  # noqa: BLE001 - une erreur de scénario est une mesure
                    rows.append(Measure(sc.name, mode, 0, 0, 0, 0, 0, 0, [], False, f"{type(e).__name__}: {e}"[:200]))
    return report(rows, scenarios)


def report(rows: Sequence[Measure], scenarios: Sequence[Scenario]) -> dict[str, Any]:
    out: dict[str, Any] = {"scenarios": [], "lignes": [m.__dict__ for m in rows]}
    tot = {k: {"reference": [], "optimise": []} for k in ("latency_ms", "total_tokens", "schema_tokens", "tools_offered")}
    for sc in scenarios:
        d = {"scenario": sc.name}
        for mode in ("reference", "optimise"):
            ms = [m for m in rows if m.scenario == sc.name and m.mode == mode and not m.error]
            for k in tot:
                v = _med([getattr(m, k) for m in ms])
                d[f"{k}_{mode}"] = v
                tot[k][mode].append(v)
            d[f"reussite_{mode}"] = sum(m.answered for m in ms)
            d[f"erreurs_{mode}"] = sum(1 for m in rows if m.scenario == sc.name and m.mode == mode and m.error)
            d[f"outils_attendus_ok_{mode}"] = all(any(t in m.tool_calls for m in ms) for t in sc.expect_tools)
        out["scenarios"].append(d)
    out["gains"] = {k: (round(1 - sum(v["optimise"]) / sum(v["reference"]), 3) if sum(v["reference"]) else None)
                    for k, v in tot.items()}
    hits = {m: sum(d[f"outils_attendus_ok_{m}"] for d in out["scenarios"]) for m in ("reference", "optimise")}
    out["outils_attendus"] = hits
    # Non-régression : autant de réponses, aucune erreur de plus, et au moins autant d'outils attendus choisis
    # que la référence (le modèle reste libre de son choix ; la sélection ne doit pas le dégrader).
    out["non_regression"] = (all(d["reussite_optimise"] >= d["reussite_reference"] and
                                 d["erreurs_optimise"] <= d["erreurs_reference"] for d in out["scenarios"])
                             and hits["optimise"] >= hits["reference"])
    return out
