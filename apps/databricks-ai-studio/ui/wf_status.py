"""V1.1 S12b — Badge et frise d'état des workflows de la Workspace Factory (HTML échappé, sans Streamlit)."""
from __future__ import annotations

from html import escape

# état -> (libellé, couleur de fond, couleur du texte) ; contrastes sur le modèle de backend.design_tokens
STATES = {
    "proposee": ("En attente de validation", "#FFF4D6", "#5C4400"),
    "en_cours": ("En cours", "#EDF5DF", "#1F2A10"),
    "executee": ("Exécuté", "#76B900", "#1F2A10"),
    "reussi": ("Réussi", "#76B900", "#1F2A10"),
    "echec": ("Échec — retour arrière", "#FBE3E3", "#7A1010"),
    "refusee": ("Refusé", "#EEEEEE", "#333333"),
    "perimee": ("Périmé", "#EEEEEE", "#333333"),
}
STEP = {"a_faire": "○", "fait": "●", "interrompu": "✕"}


def label(state: str) -> str:
    return STATES.get(state, (state,))[0]


def badge(state: str) -> str:
    text, bg, fg = STATES.get(state, (state, "#EEEEEE", "#333333"))
    return (f'<span class="wf-badge" style="background:{bg};color:{fg};padding:2px 8px;border-radius:10px;'
            f'font-size:0.85em">{escape(text)}</span>')


def timeline(workflow: str, steps) -> str:
    """Frise des rôles mobilisés : [(rôle, libellé, statut)]."""
    items = " → ".join(f'<span title="{escape(lab)}">{STEP.get(st, "○")} {escape(role)}</span>'
                       for role, lab, st in steps)
    return f'<div class="wf-timeline"><b>WF-{escape(workflow.upper())}</b> : {items}</div>'
