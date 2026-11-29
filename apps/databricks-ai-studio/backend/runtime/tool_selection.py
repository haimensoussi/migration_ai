"""OPT-01 Dynamic Tool Selection : n'offrir au modèle que les outils pertinents pour la demande.

L'autorisation ne change pas : tous les outils de l'agent restent exécutables (le prompt système les nomme) ;
seule la charge utile des schémas envoyée au modèle est réduite. Sélection déterministe (lexicale) :
outils déjà utilisés dans la conversation + outils épinglés + meilleurs scores sur la dernière demande.
"""
from __future__ import annotations

import math
import re
import unicodedata
from typing import Iterable, Mapping, Sequence

_WORD = re.compile(r"[a-z0-9]+")
_STOP = set("""le la les un une des de du d l a au aux et ou en pour par sur dans avec sans ce ces cet cette est sont
qui que quoi quel quelle quels quelles mon ma mes ton ta tes son sa ses nos vos leur leurs je tu il elle on nous vous
ils elles me te se y ne pas plus moins tres fais faire donne donner montre montrer peux peut veux the of to and in is
for on with""".split())


def _norm(text: str) -> str:
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode().lower()
    return t.replace("_", " ").replace("-", " ")


def terms(text: str) -> list[str]:
    out = []
    for w in _WORD.findall(_norm(text)):
        if w in _STOP or len(w) < 2:
            continue
        for suf in ("ements", "ement", "ations", "ation", "ions", "ion", "ees", "ee", "es", "s", "e"):
            if len(w) > len(suf) + 3 and w.endswith(suf):
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


def _doc(spec) -> str:
    props = " ".join((spec.input_schema or {}).get("properties", {}) or {})
    return " ".join([spec.tool_id, spec.name, spec.category, spec.description or "", props])


def last_request(messages: Sequence[Mapping]) -> str:
    for m in reversed(messages):
        if m.get("role") == "user" and isinstance(m.get("content"), str):
            return m["content"]
    return ""


def used_tools(messages: Sequence[Mapping]) -> list[str]:
    out = []
    for m in messages:
        for c in m.get("tool_calls") or []:
            name = (c.get("function") or {}).get("name")
            if name and name not in out:
                out.append(name)
    return out


def score(query: str, specs: Mapping[str, object]) -> dict[str, float]:
    q = terms(query)
    if not q:
        return {k: 0.0 for k in specs}
    docs = {k: terms(_doc(s)) for k, s in specs.items()}
    n = len(docs) or 1
    df: dict[str, int] = {}
    for d in docs.values():
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    out = {}
    for k, d in docs.items():
        s, L = 0.0, max(len(d), 1)
        for t in set(q):
            tf = d.count(t) + 0.5 * sum(1 for x in d if x != t and (x.startswith(t) or t.startswith(x)) and min(len(x), len(t)) >= 4)
            if tf:
                idf = math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5))
                s += idf * (tf * 2.2) / (tf + 1.2 * (0.25 + 0.75 * L / 12))
        out[k] = round(s, 4)
    return out


def select(specs: Mapping[str, object], messages: Sequence[Mapping], *, k: int = 12,
           pinned: Iterable[str] = ()) -> list[str]:
    """Identifiants des outils à offrir (ordre stable). Pas de réduction si l'agent a k outils ou moins ;
    aucune pertinence détectée -> tous les outils (jamais de privation silencieuse)."""
    ids = list(specs)
    if len(ids) <= k:
        return ids
    keep = [t for t in list(pinned) + used_tools(messages) if t in specs]
    sc = score(last_request(messages), specs)
    ranked = [t for t in sorted(ids, key=lambda t: (-sc[t], ids.index(t))) if sc[t] > 0]
    if not ranked:
        return ids
    for t in ranked:
        if len(keep) >= max(k, len(keep)):
            break
        if t not in keep:
            keep.append(t)
    return [t for t in ids if t in keep]
