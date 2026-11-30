"""V1 L6 (OPT-16) — Détection des tâches identiques : une même sous-question à un même agent, dans une même
demande (ou pendant une fenêtre courte), n'est traitée qu'une fois ; le résultat est réutilisé par référence."""
from __future__ import annotations

import hashlib
import time
import unicodedata


def task_key(agent: str, question: str, scope: str = "") -> str:
    t = unicodedata.normalize("NFKD", (question or "").lower())
    t = " ".join("".join(c for c in t if not unicodedata.combining(c)).split()).strip(" ?.!")
    return hashlib.sha256(f"{agent}|{scope}|{t}".encode()).hexdigest()[:24]


class TaskDeduplicator:
    def __init__(self, window_s: float = 300.0):
        self.window_s, self.items, self.hits = window_s, {}, 0

    def get(self, key: str):
        v = self.items.get(key)
        if v and time.monotonic() - v[0] <= self.window_s:
            self.hits += 1
            return v[1]
        return None

    def put(self, key: str, value) -> None:
        self.items[key] = (time.monotonic(), value)
