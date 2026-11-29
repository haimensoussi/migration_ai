"""OPT-02 Context Optimization : budget de contexte borné, sans casser les paires appel d'outil / résultat.

Règles : le message système et les ``keep_last`` derniers messages sont intacts ; au-delà du budget, les
résultats d'outils les plus anciens sont réduits à un extrait (statut + début), puis les longs messages
assistant anciens. Aucun message n'est supprimé : la structure de la conversation reste valide.
"""
from __future__ import annotations

import json
from typing import Any, Mapping, Sequence


def est_tokens(value: Any) -> int:
    """Estimation prudente (≈ 4 caractères par jeton) pour le pilotage ; le fournisseur reste la référence."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return (len(text) + 3) // 4


def messages_tokens(messages: Sequence[Mapping]) -> int:
    return sum(est_tokens(m.get("content") or "") + est_tokens(m.get("tool_calls") or "") + 4 for m in messages)


def _shrink_tool(content: str, keep: int) -> str:
    try:
        status = json.loads(content).get("status", "")
    except (ValueError, AttributeError):
        status = ""
    head = content[:keep]
    return f'{{"status": "{status}", "extrait": {json.dumps(head, ensure_ascii=False)}, "compacte": true}}'


def compact(messages: list[dict], *, budget_tokens: int = 24000, keep_last: int = 6,
            tool_keep_chars: int = 600) -> tuple[list[dict], dict]:
    """(messages compactés, rapport). Ne modifie pas la liste d'origine."""
    before = messages_tokens(messages)
    if before <= budget_tokens:
        return messages, {"avant": before, "apres": before, "compactes": 0}
    out = [dict(m) for m in messages]
    limit = max(1, len(out) - keep_last)
    n = 0
    for role, keep in (("tool", tool_keep_chars), ("assistant", 1200)):
        for i in range(1, limit):
            if messages_tokens(out) <= budget_tokens:
                break
            m = out[i]
            c = m.get("content")
            if m.get("role") != role or not isinstance(c, str) or len(c) <= keep + 80 or '"compacte": true' in c:
                continue
            out[i]["content"] = _shrink_tool(c, keep) if role == "tool" else c[:keep] + " … [compacté]"
            n += 1
    return out, {"avant": before, "apres": messages_tokens(out), "compactes": n}
