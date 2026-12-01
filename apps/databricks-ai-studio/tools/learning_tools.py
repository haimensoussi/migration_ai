"""V1 L10 (FB18) — Outil HAKIM : consulter la mémoire (enseignements validés), lecture seule ; chaque consultation
qui sert une réponse est tracée comme réutilisation."""
from __future__ import annotations

from backend.tool_registry import ToolContext, ToolError
from tools.hakim_tools import _p


def consulter_enseignements(ctx: ToolContext, question: str = "", k: int = 5) -> dict:
    p = _p(ctx)
    if not getattr(p, "learning", None):
        raise ToolError("Learning Center indisponible dans cette session.")
    lc, keys, wk = p.learning
    rows = lc.memory(keys, question, k=max(1, min(int(k or 5), 10)))
    for r in rows:
        try:
            lc.reuse(r["lesson_id"], p.user, f"HakimAI : {question}"[:500], keys, wk)
        except Exception:  # noqa: BLE001 - la trace ne bloque pas la lecture
            pass
    return {"enseignements": [{"id": r["lesson_id"], "titre": r["title"], "enseignement": r["enseignement"],
                               "type": r["kind"], "portee": r["scope"], "valide_par": r.get("validated_by"),
                               "source": f"{r['source_kind']} {r['source_id']}"} for r in rows],
            "consigne": "Ces enseignements sont validés mais restent des retours d'expérience : cite leur identifiant "
                        "(L-...) et ne les présente pas comme une règle officielle."}
