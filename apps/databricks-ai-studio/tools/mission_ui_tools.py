"""Chat interactif : outil de présentation « show_missions » (lecture seule, aucune donnée lue ni écrite).

Le modèle choisit seulement d'afficher le catalogue des missions ; l'application construit le bloc à partir du
registre (GET /api/chat/missions) : missions, statuts, boutons et livrables ne viennent jamais du modèle.
"""
from __future__ import annotations

UI_BLOC = "_ui_bloc"


def show_missions(ctx=None) -> dict:
    return {UI_BLOC: {"type": "missions"},
            "message": ("Le catalogue des missions et livrables est affiché sous ta réponse, lu dans le registre du "
                        "Workspace. Ne liste pas toi-même les missions : résume en une phrase et invite à choisir.")}
