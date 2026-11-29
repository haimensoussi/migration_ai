"""Provider Resolver (V0.3, lot V3-01) : quel Provider et quel modèle pour une demande donnée.

Priorité : agent > équipe > Workspace > configuration globale. Chaque famille est résolue indépendamment.
Règles :
* la configuration globale (déploiement) est l'autorité de dernier recours, comme en V0.1 ;
* un choix d'agent, d'équipe ou de Workspace n'est retenu que si le Provider est implémenté ET validé ;
* aucun repli silencieux : un choix invalide lève ProviderConfigError avec la source fautive.
Une référence de modèle sans préfixe (« databricks-claude-sonnet-4-6 ») désigne le fournisseur par défaut,
ce qui garde les agents existants inchangés.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from backend.providers import factory as F
from backend.providers.errors import ProviderConfigError
from backend.providers.profiles import WorkspaceProviderProfile

SOURCES = ("agent", "equipe", "workspace", "global")
_PREFIX = re.compile(r"^([a-z][a-z0-9_]{1,40}):(.+)$")


@dataclass(frozen=True)
class Resolution:
    family: str
    provider: str
    model: str | None
    source: str        # agent | equipe | workspace | global


def parse_model_ref(ref: str, default_provider: str = "databricks") -> tuple[str, str]:
    """« openai:gpt-5 » -> (openai, gpt-5) ; « databricks-claude-sonnet-4-6 » -> (fournisseur par défaut, …)."""
    raw = (ref or "").strip()
    if not raw:
        raise ProviderConfigError("Référence de modèle vide.")
    m = _PREFIX.match(raw)
    if m:
        return m.group(1), m.group(2).strip()
    return default_provider, raw


def _global_provider(family: str, settings: Any) -> str:
    attr = {"data": "data_provider", "llm": "llm_provider"}.get(family, f"{family}_provider")
    return (getattr(settings, attr, "") or "databricks").strip().lower()


def resolve_provider(family: str, settings: Any, profile: WorkspaceProviderProfile | None = None) -> Resolution:
    """Provider d'une famille : profil du Workspace s'il en définit un (validé), sinon configuration globale."""
    if family not in F.FAMILIES:
        raise ProviderConfigError(f"Famille de Provider inconnue : {family!r}")
    if profile and profile.providers.get(family):
        name = profile.providers[family].strip().lower()
        F.require_activable(family, name, source="workspace")
        return Resolution(family, name, None, "workspace")
    return Resolution(family, _global_provider(family, settings), None, "global")


INHERIT = ("", "inherit", "herite", "hérité", "auto")


def resolve_agent_model(settings: Any, profile: WorkspaceProviderProfile | None, agent_model: str | None,
                        team_id: str | None = None, team_model: str | None = None) -> Resolution:
    """Modèle d'un agent : sa référence, sauf « inherit » ou vide -> modèle de l'équipe (champ ou profil
    ``models["team:<id>"]``) -> modèle du Workspace -> modèle global."""
    a = None if (agent_model or "").strip().lower() in INHERIT else agent_model
    t = team_model or (profile.models.get(f"team:{team_id}") if (profile and team_id) else None)
    return resolve_model(settings, profile, agent_model=a, team_model=t)


def resolve_model(settings: Any, profile: WorkspaceProviderProfile | None = None, *, family: str = "llm",
                  team_model: str | None = None, agent_model: str | None = None) -> Resolution:
    """Modèle effectif : agent > équipe > Workspace > global (settings.default_model pour les LLM)."""
    default_provider = resolve_provider(family, settings, profile).provider
    candidates = (("agent", agent_model), ("equipe", team_model),
                  ("workspace", (profile.models.get(family) if profile else None)))
    for source, ref in candidates:
        if ref and ref.strip():
            provider, model = parse_model_ref(ref, default_provider)
            F.require_activable(family, provider, source=source)
            return Resolution(family, provider, model, source)
    default = getattr(settings, "default_model", "") if family == "llm" else getattr(settings, f"default_{family}_model", "")
    if not default:
        raise ProviderConfigError(f"Aucun modèle {family} configuré (agent, équipe, Workspace ou global).")
    provider, model = parse_model_ref(default, default_provider)
    return Resolution(family, provider, model, "global")
