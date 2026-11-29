"""Provider Health Check et Capabilities (V0.3, lot V3-01).

Un Provider peut exposer ``health() -> bool | dict`` (contrôle léger, sans effet de bord) et
``capabilities`` (attribut ou méthode). Ce module mesure la latence, normalise l'état et ne laisse fuiter aucun
secret ni trace technique. Sans SDK et sans réseau propre : il appelle uniquement le Provider fourni.
"""
from __future__ import annotations

import dataclasses
import datetime as dt
import time
from dataclasses import dataclass
from typing import Any, Callable

STATES = ("ok", "degrade", "ko", "inconnu")
SLOW_MS = 3000.0     # au-delà : état « degrade »


@dataclass(frozen=True)
class HealthStatus:
    family: str
    name: str
    state: str                      # ok | degrade | ko | inconnu
    latency_ms: float | None
    detail: str
    checked_at: str                 # instant UTC ISO 8601

    @property
    def ok(self) -> bool:
        return self.state in ("ok", "degrade")


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).replace(microsecond=0).isoformat()


def check(family: str, name: str, provider: Any, *, clock: Callable[[], float] = time.perf_counter,
          slow_ms: float = SLOW_MS) -> HealthStatus:
    probe = getattr(provider, "health", None)
    if not callable(probe):
        return HealthStatus(family, name, "inconnu", None, "Le fournisseur ne propose pas de contrôle de santé.",
                            _now())
    t0 = clock()
    try:
        res = probe()
    except Exception as e:
        ms = round((clock() - t0) * 1000, 1)
        from backend.providers.errors import ProviderError
        # Message conservé seulement pour les erreurs normalisées (rédigées par DISCOVERY, sans secret).
        msg = f" : {str(e)[:160]}" if isinstance(e, ProviderError) else ""
        return HealthStatus(family, name, "ko", ms, f"Échec du contrôle ({type(e).__name__}){msg}", _now())
    ms = round((clock() - t0) * 1000, 1)
    ok, detail = (bool(res.get("ok", True)), str(res.get("detail", ""))[:200]) if isinstance(res, dict) \
        else (bool(res), "")
    state = "ko" if not ok else ("degrade" if ms > slow_ms else "ok")
    return HealthStatus(family, name, state, ms, detail or ("Disponible." if ok else "Indisponible."), _now())


def describe_capabilities(provider: Any) -> dict[str, Any]:
    """Capacités déclarées par le Provider (dataclass, dict ou méthode), sous forme de dictionnaire."""
    cap = getattr(provider, "capabilities", None)
    if callable(cap) and not dataclasses.is_dataclass(cap):
        try:
            cap = cap()
        except Exception:
            return {}
    if dataclasses.is_dataclass(cap) and not isinstance(cap, type):
        return dataclasses.asdict(cap)
    return dict(cap) if isinstance(cap, dict) else {}
