"""PowerAutomateGateway (V0.3, lot V3-10) : point d'entrée UNIQUE vers Power Automate.

Réutilise les garde-fous existants de tools.power_automate (URL HTTPS Power Platform lue dans un secret,
domaines de destinataires autorisés, délai) et ajoute : type d'appel, journal borné sans contenu de message,
mesure dans le service d'observabilité. Utilisé par l'outil Smart Office et par le notificateur EIA.
"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Any, Callable, Mapping

from backend.services.observability import RECORDER

KINDS = ("office_read", "office_send", "notification", "flux")
RETRY_KINDS = ("office_read",)        # lecture idempotente ; un envoi n'est jamais rejoué (pas de double courriel)


def _transient(e: BaseException) -> bool:
    msg = str(e).lower()
    return any(k in msg for k in ("injoignable", "pas de réponse", "http 429", "http 502", "http 503", "http 504"))


class PowerAutomateGateway:
    def __init__(self, post: Callable[[dict], dict] | None = None, check: Callable[[str], None] | None = None,
                 recorder: Any = RECORDER, journal_size: int = 200, retries: int = 3,
                 sleep: Callable[[float], None] = time.sleep):
        self._post, self._check, self.recorder = post, check, recorder
        self.retries, self.sleep = retries, sleep
        self._journal: deque[dict] = deque(maxlen=journal_size)
        self._lock = threading.Lock()

    def _transport(self) -> tuple[Callable[[dict], dict], Callable[[str], None]]:
        if self._post and self._check:
            return self._post, self._check
        from tools import power_automate as pa        # lecture à l'appel : compatible avec les tests existants
        return self._post or pa.post_flow, self._check or pa._check_recipients

    def check_recipients(self, to: str) -> None:
        self._transport()[1](to)

    def post(self, payload: Mapping[str, Any], *, kind: str, recipients: str | None = None) -> dict:
        if kind not in KINDS:
            raise ValueError(f"Type d'appel Power Automate inconnu : {kind!r}")
        post, check = self._transport()
        if recipients:
            check(recipients)
        t0, ok, err = time.perf_counter(), False, ""
        try:
            with self.recorder.track("automation", "power_automate", kind):
                if kind in RETRY_KINDS:
                    from backend.providers.retry import with_retry
                    out = with_retry(lambda: post(dict(payload)), attempts=self.retries, retry_if=_transient,
                                     sleep=self.sleep)
                else:
                    out = post(dict(payload))
            ok = True
            return out
        except Exception as e:
            err = type(e).__name__
            raise
        finally:
            with self._lock:
                self._journal.append({"kind": kind, "ok": ok, "error": err,
                                      "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
                                      "session": str(payload.get("sessionId", ""))[:64],
                                      "operation": str(payload.get("operation", ""))[:64], "at": time.time()})

    def journal(self) -> list[dict]:
        with self._lock:
            return list(self._journal)


GATEWAY = PowerAutomateGateway()
