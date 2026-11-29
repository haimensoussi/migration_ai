"""Couche 3 — Provider Factory : point d'assemblage UNIQUE des fournisseurs, piloté par la configuration.

Principes (propriété intellectuelle du Core EIA préservée) :
* le Core ne choisit ni n'importe jamais une technologie : il reçoit un ProviderBundle (data, llm) déjà assemblé ;
* ce module n'importe aucun SDK : chaque fournisseur est déclaré par un chemin « module:fonction » chargé à la
  demande, limité au paquet backend.providers (aucun chemin arbitraire) ;
* l'identité est fournie par l'hébergement (« host » : session déjà authentifiée de l'utilisateur ou du compte de
  service) ; la fabrique la transmet sans l'interpréter et ne crée jamais d'identité ;
* ajouter un écosystème (Anthropic, NVIDIA, Microsoft, OpenAI...) = écrire un module de couche 4 et l'enregistrer,
  sans toucher au Core ni à cette fabrique.
"""
from __future__ import annotations

import importlib
import re
from dataclasses import dataclass, field
from typing import Any, Callable, Mapping

from backend.providers.data import DataProvider
from backend.providers.errors import ProviderConfigError
from backend.providers.llm import LLMProvider

ALLOWED_PREFIX = "backend.providers."
_NAME = re.compile(r"^[a-z][a-z0-9_]{1,40}$")

# Fournisseurs disponibles (V0.1) : nom -> "module:fonction(settings, host, user) -> fournisseur"
_DATA: dict[str, str] = {"databricks": "backend.providers.databricks_factory:build_data",
                         "memory": "backend.providers.memory_data:build_data"}       # R10 : tests hors ligne
_LLM: dict[str, str] = {"databricks": "backend.providers.databricks_factory:build_llm",
                        "mock": "backend.providers.memory_llm:build_llm"}           # R10 : tests hors ligne
# R8 — capacité optionnelle (D1) : lecture des exécutions d'ordonnanceur, même écosystème que les données
_JOBS: dict[str, str] = {"databricks": "backend.providers.databricks_factory:build_jobs"}

# Prévus, NON développés (feuille de route) : un choix de configuration les cite, la fabrique refuse explicitement.
PLANNED_DATA = {"azure_sql": "Microsoft Azure SQL (V0.2)", "postgresql": "PostgreSQL (ultérieur)"}
PLANNED_LLM = {"openai": "OpenAI (V0.2)", "azure_openai": "Microsoft Azure OpenAI / AI Foundry (ultérieur)",
               "anthropic": "Anthropic API (ultérieur)", "nvidia": "NVIDIA NIM (ultérieur)"}


@dataclass(frozen=True)
class ProviderBundle:
    """Fournisseurs assemblés pour UNE identité (utilisateur connecté ou compte de service de l'App)."""
    data: DataProvider
    llm: LLMProvider | None
    identity: str                       # e-mail de l'utilisateur ou « app » (compte de service)
    data_kind: str
    llm_kind: str | None
    meta: Mapping[str, Any] = field(default_factory=dict)
    jobs: Any = None                    # R8 : JobsProvider optionnel (None = capacité absente)


def available() -> dict[str, dict[str, str]]:
    """Inventaire : fournisseurs disponibles et prévus (affichage, documentation, tests)."""
    return {"data": {**{k: "disponible" for k in _DATA}, **{k: f"prévu : {v}" for k, v in PLANNED_DATA.items()}},
            "llm": {**{k: "disponible" for k in _LLM}, **{k: f"prévu : {v}" for k, v in PLANNED_LLM.items()}}}


def register(kind: str, name: str, target: str) -> None:
    """Enregistre un fournisseur (« data » ou « llm »). Réservé aux modules de backend.providers."""
    if kind not in ("data", "llm"):
        raise ProviderConfigError(f"Type de fournisseur inconnu : {kind!r}")
    if not _NAME.match(name or ""):
        raise ProviderConfigError(f"Nom de fournisseur invalide : {name!r}")
    _check_target(target)
    (_DATA if kind == "data" else _LLM)[name] = target


def build(settings: Any, host: Any, identity: str, *, data_kind: str | None = None,
          llm_kind: str | None = None, with_llm: bool = True, with_jobs: bool | None = None) -> ProviderBundle:
    """Assemble les fournisseurs pour l'identité portée par ``host``.

    ``settings`` : configuration (attributs data_provider, llm_provider) ; ``host`` : session authentifiée fournie par
    l'hébergement, opaque pour la fabrique ; ``with_llm=False`` pour un usage données seules (compte de service).
    """
    if host is None:
        raise ProviderConfigError("Aucune session authentifiée : les fournisseurs ne sont jamais créés sans identité.")
    dk = (data_kind or getattr(settings, "data_provider", "") or "databricks").lower()
    lk = (llm_kind or getattr(settings, "llm_provider", "") or "databricks").lower() if with_llm else None
    data = _instantiate("data", dk, settings, host, identity)
    if not isinstance(data, DataProvider):
        raise ProviderConfigError(f"Le fournisseur de données {dk!r} ne respecte pas le contrat DataProvider.")
    llm = None
    if lk:
        llm = _instantiate("llm", lk, settings, host, identity)
        if not isinstance(llm, LLMProvider):
            raise ProviderConfigError(f"Le fournisseur de modèles {lk!r} ne respecte pas le contrat LLMProvider.")
    jobs = None
    if (with_llm if with_jobs is None else with_jobs) and dk in _JOBS:   # compte de service : pas de Jobs
        target = _JOBS[dk]
        _check_target(target)
        mod, fn = target.split(":", 1)
        jobs = getattr(importlib.import_module(mod), fn)(settings, host, identity)
    return ProviderBundle(data=data, llm=llm, identity=identity, data_kind=dk, llm_kind=lk, jobs=jobs)


# --- Interne ------------------------------------------------------------------------------------------------------
def _check_target(target: str) -> None:
    if ":" not in (target or "") or not target.startswith(ALLOWED_PREFIX):
        raise ProviderConfigError(f"Chemin de fournisseur non autorisé : {target!r}")


def _instantiate(kind: str, name: str, settings: Any, host: Any, identity: str) -> Any:
    table, planned = (_DATA, PLANNED_DATA) if kind == "data" else (_LLM, PLANNED_LLM)
    if name not in table:
        if name in planned:
            raise ProviderConfigError(f"Fournisseur {kind} {name!r} prévu mais non développé : {planned[name]}.")
        raise ProviderConfigError(f"Fournisseur {kind} inconnu : {name!r} (disponibles : {sorted(table)}).")
    target = table[name]
    _check_target(target)
    mod, fn = target.split(":", 1)
    builder: Callable[..., Any] = getattr(importlib.import_module(mod), fn)
    return builder(settings, host, identity)
