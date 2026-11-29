"""Supervision des Providers (V0.3) : contrôle de santé de CHAQUE famille, par le contrat, sans SDK.

Un Provider qui expose ``health()`` est contrôlé par cette méthode ; sinon une sonde légère du contrat est utilisée
(data : SELECT 1 ; llm : list_models ; catalog : catalog_kinds ; embedding : 1 vecteur ; vector_store : index
configuré). Les résultats sont journalisés (journal borné) pour l'onglet Santé et la supervision.
"""
from __future__ import annotations

import collections
import os
import threading
from typing import Any, Callable, Mapping

from backend.providers.errors import ProviderConfigError
from backend.providers.health import HealthStatus, _now, check

FAMILY_ORDER = ("data", "llm", "catalog", "identity", "storage", "embedding", "vector_store", "jobs")


def _cfg(settings: Any, attr: str, env: str, default: str = "") -> str:
    v = getattr(settings, attr, None) if settings is not None else None
    return str(v) if v not in (None, "") else os.environ.get(env, default)


def _probe(family: str, provider: Any, settings: Any) -> Callable[[], Any]:
    if callable(getattr(provider, "health", None)):
        return provider.health
    if family == "data":
        return lambda: bool(provider.query("SELECT 1 AS ok", row_limit=1).get("rows"))
    if family == "llm":
        return lambda: {"ok": bool(provider.list_models()), "detail": f"{len(provider.list_models())} modèle(s)"}
    if family == "catalog":
        return lambda: {"ok": True, "detail": f"{len(provider.catalog_kinds())} catalogue(s)"}
    if family == "embedding":
        model = _cfg(settings, "default_embedding_model", "AI_STUDIO_EMBEDDING_MODEL", "databricks-qwen3-embedding-0-6b")
        return lambda: {"ok": len(provider.embed(["supervision"], model)) == 1, "detail": f"modèle {model}"}
    if family == "vector_store":
        index = _cfg(settings, "vector_index", "AI_STUDIO_VECTOR_INDEX")

        def run():
            if not index:
                raise ProviderConfigError("Aucun index configuré (AI_STUDIO_VECTOR_INDEX).")
            provider.query(index, text="supervision", k=1)
            return {"ok": True, "detail": f"index {index}"}
        return run
    if family == "jobs":
        return lambda: {"ok": True, "detail": "API Jobs disponible (lecture des exécutions)."}
    return lambda: None


class _Probe:
    def __init__(self, fn):
        self.health = fn


class HealthJournal:
    def __init__(self, size: int = 500):
        self._d: collections.deque = collections.deque(maxlen=size)
        self._lock = threading.Lock()

    def add(self, s: HealthStatus) -> None:
        with self._lock:
            self._d.append(s)

    def last(self) -> dict[tuple[str, str], HealthStatus]:
        with self._lock:
            return {(s.family, s.name): s for s in self._d}

    def history(self, family: str | None = None) -> list[HealthStatus]:
        with self._lock:
            return [s for s in self._d if family in (None, s.family)]


JOURNAL = HealthJournal()


def supervise(family: str, name: str, provider: Any, settings: Any = None, *,
              journal: HealthJournal | None = JOURNAL) -> HealthStatus:
    """Contrôle d'une famille : provider absent -> « inconnu » (capacité absente) ; sinon sonde, mesure, journal."""
    if provider is None:
        st = HealthStatus(family, name or "—", "inconnu", None, "Capacité absente pour cette session.", _now())
    else:
        detail_err = None
        try:
            fn = _probe(family, provider, settings)
        except Exception as e:  # noqa: BLE001
            fn, detail_err = None, f"Sonde indisponible ({type(e).__name__})."
        st = check(family, name, _Probe(fn)) if fn else HealthStatus(family, name, "ko", None, detail_err, _now())
    if journal is not None:
        journal.add(st)
    return st


def supervise_all(build: Callable[[str], tuple[str, Any]], settings: Any = None,
                  families: tuple[str, ...] = FAMILY_ORDER, journal: HealthJournal | None = JOURNAL) -> list[HealthStatus]:
    """build(family) -> (nom, provider) ; une erreur de construction donne « ko » avec le motif (jamais d'arrêt)."""
    out = []
    for f in families:
        try:
            name, provider = build(f)
        except Exception as e:  # noqa: BLE001 - supervision : chaque famille indépendante
            st = HealthStatus(f, "—", "ko", None, f"Construction impossible : {str(e)[:160]}", _now())
            if journal is not None:
                journal.add(st)
            out.append(st)
            continue
        out.append(supervise(f, name, provider, settings, journal=journal))
    return out
