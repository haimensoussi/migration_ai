"""OPT-18 Identity Audit : pour chaque appel d'outil, quelle identité a agi, et est-ce celle déclarée ?

Identité déclarée par l'outil (ToolSpec.identity : « utilisateur » ou « app ») comparée à l'identité réelle
du contexte (ctx.user_email ; un accès app_data marque l'usage du compte de service). Écart = alerte journalisée.
Base du lot L4 (Gouvernance). Aucune donnée métier n'est journalisée (identifiants, outil, statut, durée).
"""
from __future__ import annotations

import threading
import time
from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class IdentityRecord:
    agent_id: str
    tool_id: str
    declared: str                # utilisateur | app
    acted_as: str                # e-mail de l'utilisateur, ou « app »
    user: str
    status: str                  # succes | erreur | refuse
    read_only: bool
    conforme: bool
    motif: str = ""
    conversation_id: str = ""
    at: float = field(default_factory=time.time)


def evaluate(spec: Any, ctx: Any, status: str) -> IdentityRecord:
    declared = (getattr(spec, "identity", "") or "utilisateur").lower()
    user = getattr(ctx, "user_email", "") or ""
    acted = "app" if declared == "app" else (user or "inconnu")
    motif = ""
    if declared not in ("utilisateur", "app"):
        motif = f"identité déclarée inconnue : {declared}"
    elif declared == "utilisateur" and not user:
        motif = "outil utilisateur exécuté sans identité utilisateur"
    elif declared == "app" and not getattr(spec, "read_only", True) and not getattr(spec, "requires_confirmation", False):
        motif = "écriture sous l'identité de l'App sans validation"
    return IdentityRecord(getattr(ctx, "agent_id", "") or "", spec.tool_id, declared, acted, user, status,
                          bool(getattr(spec, "read_only", True)), not motif, motif,
                          getattr(ctx, "conversation_id", "") or "")


class IdentityJournal:
    def __init__(self, size: int = 5000):
        self._rows: list[IdentityRecord] = []
        self._size, self._lock = size, threading.Lock()

    def add(self, r: IdentityRecord) -> IdentityRecord:
        with self._lock:
            self._rows.append(r)
            del self._rows[:-self._size]
        return r

    def rows(self, only_alerts: bool = False) -> list[dict[str, Any]]:
        with self._lock:
            return [asdict(r) for r in self._rows if not (only_alerts and r.conforme)]


AUDIT = IdentityJournal()
