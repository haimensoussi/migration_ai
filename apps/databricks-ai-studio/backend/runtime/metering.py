"""OPT-07 Cost Monitoring et OPT-08 Token Monitoring : jetons et coût estimé par tour, agent, équipe, utilisateur.

Prix configurables (USD par million de jetons) : AI_STUDIO_MODEL_PRICES='{"modèle": [entrée, sortie]}'.
Sans prix connu : coût « non évalué » (None), jamais inventé.
"""
from __future__ import annotations

import json
import os
import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any, Mapping


def prices() -> dict[str, tuple[float, float]]:
    try:
        raw = json.loads(os.environ.get("AI_STUDIO_MODEL_PRICES", "") or "{}")
        return {str(k): (float(v[0]), float(v[1])) for k, v in raw.items()}
    except (ValueError, TypeError, IndexError, KeyError):
        return {}


def cost_usd(model: str, prompt: int, completion: int, table: Mapping[str, tuple[float, float]] | None = None):
    p = (table if table is not None else prices()).get(model)
    if p is None:
        return None
    return round((prompt * p[0] + completion * p[1]) / 1_000_000, 6)


@dataclass
class TurnUsage:
    agent_id: str
    model: str
    user: str = ""
    team_id: str = ""
    model_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    tool_schema_tokens: int = 0       # part des schémas d'outils offerts (estimée)
    tools_offered: int = 0
    tools_available: int = 0
    tool_calls: int = 0
    context_compacted: int = 0
    latency_ms: int = 0
    cost_usd: float | None = None
    at: float = field(default_factory=time.time)


class UsageLedger:
    def __init__(self, size: int = 2000):
        self._rows: list[TurnUsage] = []
        self._size, self._lock = size, threading.Lock()

    def add(self, u: TurnUsage) -> TurnUsage:
        if u.cost_usd is None:
            u.cost_usd = cost_usd(u.model, u.prompt_tokens, u.completion_tokens)
        with self._lock:
            self._rows.append(u)
            del self._rows[:-self._size]
        return u

    def rows(self) -> list[dict[str, Any]]:
        with self._lock:
            return [asdict(r) for r in self._rows]

    def summary(self, by: str = "agent_id") -> list[dict[str, Any]]:
        agg: dict[str, dict[str, Any]] = {}
        for r in self.rows():
            a = agg.setdefault(r[by] or "—", {by: r[by] or "—", "tours": 0, "appels_modele": 0, "jetons": 0,
                                              "jetons_schemas": 0, "outils_offerts_moy": 0.0, "cout_usd": 0.0,
                                              "cout_non_evalue": 0, "latence_ms_moy": 0.0})
            a["tours"] += 1
            a["appels_modele"] += r["model_calls"]
            a["jetons"] += r["total_tokens"]
            a["jetons_schemas"] += r["tool_schema_tokens"]
            a["outils_offerts_moy"] += r["tools_offered"]
            a["latence_ms_moy"] += r["latency_ms"]
            if r["cost_usd"] is None:
                a["cout_non_evalue"] += 1
            else:
                a["cout_usd"] = round(a["cout_usd"] + r["cost_usd"], 6)
        for a in agg.values():
            a["outils_offerts_moy"] = round(a["outils_offerts_moy"] / a["tours"], 1)
            a["latence_ms_moy"] = round(a["latence_ms_moy"] / a["tours"], 1)
        return sorted(agg.values(), key=lambda a: -a["jetons"])


LEDGER = UsageLedger()
