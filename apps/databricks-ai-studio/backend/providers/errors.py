"""Erreurs normalisées des fournisseurs (indépendantes de toute technologie).

Le Core EIA ne connaît que ces classes. Chaque implémentation (Databricks aujourd'hui, Azure SQL / OpenAI demain)
traduit ses propres exceptions vers ces types. Les anciens noms (SqlError, SqlTimeout, ModelError) deviendront des
alias en R2 pour ne rien casser.
"""
from __future__ import annotations


class ProviderError(RuntimeError):
    """Racine de toutes les erreurs de fournisseur."""


class ProviderConfigError(ProviderError):
    """Configuration absente ou invalide (ex. aucun entrepôt SQL, fournisseur inconnu)."""


class CapabilityNotSupported(ProviderError):
    """Le fournisseur ne propose pas la capacité demandée (ex. étiquettes de colonnes, sortie structurée)."""


# --- Données ---------------------------------------------------------------------------------------------------
class DataError(ProviderError):
    """Échec d'une opération de données (requête refusée, syntaxe, objet introuvable...)."""


class DataTimeout(DataError):
    """Délai dépassé : la requête a été annulée."""


class DataPermissionError(DataError):
    """Droits insuffisants pour l'identité courante (les permissions du fournisseur restent la règle)."""


class DataNotFound(DataError):
    """Catalogue, schéma, table ou colonne introuvable."""


# --- Modèles ---------------------------------------------------------------------------------------------------
class LLMError(ProviderError):
    """Échec d'un appel de modèle (réponse vide, flux interrompu, erreur du service)."""


class LLMTimeout(LLMError):
    """Délai dépassé lors d'un appel de modèle."""


class LLMRateLimited(LLMError):
    """Quota ou limite de débit atteint."""


class LLMPermissionError(LLMError):
    """L'identité courante n'est pas autorisée à appeler ce modèle (ajout R2, compatible R1)."""
