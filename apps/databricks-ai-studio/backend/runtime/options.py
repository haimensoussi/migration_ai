"""Options du Runtime V0.2 (lues une fois ; modifiables par instance pour les tests et le banc)."""
from __future__ import annotations

import os
from dataclasses import dataclass


def _flag(v: str) -> bool:
    return str(v).strip().lower() in ("1", "true", "yes", "oui", "on")


@dataclass
class RuntimeOptions:
    enabled: bool = True
    tool_k: int = 12                # OPT-01 : outils offerts au plus (hors outils déjà utilisés)
    context_budget: int = 24000     # OPT-02 : jetons estimés avant compaction
    keep_last: int = 6
    meter: bool = True              # OPT-07/08
    audit: bool = True              # OPT-18

    @classmethod
    def from_env(cls) -> "RuntimeOptions":
        e = os.environ.get
        return cls(enabled=_flag(e("AI_STUDIO_RUNTIME_OPT", "true")), tool_k=int(e("AI_STUDIO_TOOL_K", "12")),
                   context_budget=int(e("AI_STUDIO_CONTEXT_BUDGET", "24000")))

    @classmethod
    def off(cls) -> "RuntimeOptions":
        return cls(enabled=False, meter=False, audit=False)
