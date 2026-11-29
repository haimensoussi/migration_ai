"""Service d'observabilité (V0.3, lot V3-11) : métriques des appels de Providers, en mémoire et sans SDK.

Chaque appel enregistre famille, Provider, opération, modèle, latence, succès, type d'erreur et jetons.
Aucune donnée métier, aucun prompt et aucun secret ne sont conservés. Le journal est borné (dernier N appels).
"""
from __future__ import annotations

import threading
import time
from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Any, Iterator


@dataclass(frozen=True)
class CallMetric:
    family: str
    provider: str
    operation: str
    model: str
    latency_ms: float
    ok: bool
    error_type: str = ""
    tokens: int = 0
    at: float = field(default_factory=time.time)


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    v = sorted(values)
    k = max(0, min(len(v) - 1, int(round(p / 100 * (len(v) - 1)))))
    return round(v[k], 1)


class MetricsRecorder:
    def __init__(self, capacity: int = 5000):
        self._items: deque[CallMetric] = deque(maxlen=capacity)
        self._lock = threading.Lock()

    def record(self, metric: CallMetric) -> None:
        with self._lock:
            self._items.append(metric)

    def items(self) -> list[CallMetric]:
        with self._lock:
            return list(self._items)

    def clear(self) -> None:
        with self._lock:
            self._items.clear()

    @contextmanager
    def track(self, family: str, provider: str, operation: str, model: str = "") -> Iterator[dict]:
        """Mesure un appel ; ``info["tokens"]`` peut être renseigné par l'appelant."""
        info: dict[str, Any] = {"tokens": 0}
        t0 = time.perf_counter()
        try:
            yield info
        except Exception as e:
            self.record(CallMetric(family, provider, operation, model, round((time.perf_counter() - t0) * 1000, 1),
                                   False, type(e).__name__, int(info.get("tokens") or 0)))
            raise
        self.record(CallMetric(family, provider, operation, model, round((time.perf_counter() - t0) * 1000, 1),
                               True, "", int(info.get("tokens") or 0)))

    def summary(self) -> list[dict[str, Any]]:
        """Une ligne par (famille, Provider, opération) : appels, taux d'erreur, p50, p95, jetons."""
        groups: dict[tuple, list[CallMetric]] = {}
        for m in self.items():
            groups.setdefault((m.family, m.provider, m.operation), []).append(m)
        out = []
        for (fam, prov, op), ms in sorted(groups.items()):
            lat = [m.latency_ms for m in ms]
            errors = sum(1 for m in ms if not m.ok)
            out.append({"family": fam, "provider": prov, "operation": op, "calls": len(ms), "errors": errors,
                        "error_rate": round(errors / len(ms), 3), "p50_ms": _pct(lat, 50), "p95_ms": _pct(lat, 95),
                        "tokens": sum(m.tokens for m in ms)})
        return out


RECORDER = MetricsRecorder()
