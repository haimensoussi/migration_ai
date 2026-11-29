"""OPT-14 — Shared Task Context : contexte de tâche partagé entre les agents d'une même demande.

Le superviseur et ses partenaires partagent le Workspace actif, l'objectif et les résultats déjà obtenus :
un partenaire sollicité après un autre reçoit ces éléments au lieu de les redemander. Borné en taille.
"""
from __future__ import annotations

from dataclasses import dataclass, field

MAX_NOTES, NOTE_CHARS, TOTAL_CHARS = 6, 600, 2400


@dataclass
class TaskContext:
    workspace: str = ""                     # « SNCF Réseau > Supply Chain > Jumeau Argenteuil »
    goal: str = ""
    notes: list[tuple[str, str]] = field(default_factory=list)   # (agent, résultat résumé)

    def add(self, agent: str, text: str) -> None:
        text = " ".join((text or "").split())
        if not text:
            return
        self.notes.append((agent, text[:NOTE_CHARS] + ("…" if len(text) > NOTE_CHARS else "")))
        del self.notes[:-MAX_NOTES]

    def render(self, for_agent: str = "") -> str:
        lines = ["Contexte de tâche partagé (ne pas redemander ces éléments) :"]
        if self.workspace:
            lines.append(f"- Workspace actif : {self.workspace}")
        if self.goal:
            lines.append(f"- Objectif de la demande : {self.goal[:NOTE_CHARS]}")
        for agent, text in self.notes:
            if agent != for_agent:
                lines.append(f"- Résultat déjà obtenu de {agent} : {text}")
        out = "\n".join(lines)
        return out[:TOTAL_CHARS] if len(lines) > 1 else ""

    def wrap(self, question: str, for_agent: str = "") -> str:
        head = self.render(for_agent)
        return f"{head}\n\nQuestion : {question}" if head else question
