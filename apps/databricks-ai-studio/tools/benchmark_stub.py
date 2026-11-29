"""V0.2 OPT-10 : exécuteur neutre du banc de performance (jamais enregistré dans le catalogue d'outils)."""


def neutral(ctx, **kwargs):
    """N'agit sur rien ; renvoie les arguments reçus (mesure du Runtime et du modèle seuls)."""
    return {"simule": True, "arguments": kwargs}
