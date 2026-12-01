"""V1 L7b (FB40) — Outil documentaire des agents : recherche dans les collections attachées à l'agent, filtrée par
les droits de l'utilisateur (RK07). Lecture seule."""
from __future__ import annotations

from backend.providers.errors import DataPermissionError, ProviderConfigError
from backend.tool_registry import ToolContext, ToolError


def kc_rechercher(ctx: ToolContext, question: str, k: int = 5) -> dict:
    if ctx.knowledge is None:
        raise ToolError("Knowledge Center indisponible dans cette session.")
    if not ctx.agent_id:
        raise ToolError("Recherche documentaire réservée aux agents (collections attachées).")
    acc = ctx.knowledge() if callable(ctx.knowledge) else ctx.knowledge
    try:
        return acc.search_for_agent(ctx.agent_id, question, k=max(1, min(int(k or 5), 10)))
    except (DataPermissionError, ProviderConfigError) as e:
        raise ToolError(str(e)) from e
