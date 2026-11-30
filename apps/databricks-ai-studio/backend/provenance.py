"""V1 L5 (FB16) — Étiquetage systématique réel / hypothèse : chaque résultat indique ses sources et hypothèses."""
from __future__ import annotations

from typing import Any, Iterable

NATURES = {"reel": "Réel", "hypothese": "Hypothèse", "mixte": "Réel + hypothèses", "inconnu": "Origine non indiquée"}


def label(sources: Iterable[str] = (), hypotheses: Iterable[str] = ()) -> dict:
    s = [str(x) for x in sources if str(x).strip()]
    h = [str(x) for x in hypotheses if str(x).strip()]
    nature = "mixte" if s and h else "reel" if s else "hypothese" if h else "inconnu"
    return {"nature": nature, "libelle": NATURES[nature], "sources": s, "hypotheses": h}


def for_discovery(discovery: dict | None) -> dict:
    """Découverte : structure et agrégats lus sous l'identité de l'utilisateur = réel ; liens inférés = hypothèses."""
    d = discovery or {}
    tables = [t.get("full_name") or t.get("name") for t in d.get("tables", []) if isinstance(t, dict)]
    hyps = [f"Lien inféré {l.get('from', l.get('source', '?'))} -> {l.get('to', l.get('target', '?'))} (non contrôlé)"
            for l in d.get("links", []) if isinstance(l, dict) and not l.get("verified")][:20]
    return label(tables, hyps)


def for_item(item: dict) -> dict:
    """Élément de plan (domaine, opportunité, cible) : tables citées = sources ; hypothèses déclarées sinon."""
    ev = item.get("evidence") or {}
    pl = item.get("payload") or {}
    hyps = list(pl.get("hypotheses") or [])
    if item.get("status") == "propose" and not hyps:
        hyps = ["Proposition à valider par le responsable métier"]
    return label(ev.get("tables") or [], hyps)


def badge(p: dict) -> str:
    return {"reel": ":green[Réel]", "mixte": ":orange[Réel + hypothèses]", "hypothese": ":violet[Hypothèse]",
            "inconnu": ":gray[Origine non indiquée]"}[p.get("nature", "inconnu")]


def attach(result: Any, sources: Iterable[str] = (), hypotheses: Iterable[str] = ()) -> Any:
    if isinstance(result, dict):
        return {**result, "provenance": label(sources, hypotheses)}
    return result
