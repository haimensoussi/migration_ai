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
                        "mock": "backend.providers.memory_llm:build_llm",           # R10 : tests hors ligne
                        "openai": "backend.providers.openai_llm:build_llm"}         # V0.3 V3-05 : non validé
# R8 — capacité optionnelle (D1) : lecture des exécutions d'ordonnanceur, même écosystème que les données
_JOBS: dict[str, str] = {"databricks": "backend.providers.databricks_factory:build_jobs"}

# Prévus, NON développés (feuille de route) : un choix de configuration les cite, la fabrique refuse explicitement.
PLANNED_DATA = {"azure_sql": "Microsoft Azure SQL (V0.2)", "postgresql": "PostgreSQL (ultérieur)"}
PLANNED_LLM = {"azure_openai": "Microsoft Azure OpenAI / AI Foundry (ultérieur)",
               "anthropic": "Anthropic API (ultérieur)", "nvidia": "NVIDIA NIM (ultérieur)"}

# --- V0.3 (lot V3-01) : Dynamic Provider Framework -------------------------------------------------------------
# Sept familles retenues + JobsProvider transverse. data / llm / jobs gardent leurs registres historiques.
FAMILIES = ("data", "llm", "catalog", "identity", "storage", "embedding", "vector_store", "jobs")
_DBX = "backend.providers.databricks_factory:"
_EXTRA: dict[str, dict[str, str]] = {
    "catalog": {"databricks": _DBX + "build_catalog"},                                     # V3-02
    "identity": {"databricks": _DBX + "build_identity",
                 "memory": "backend.providers.memory_extra:build_identity"},                # V3-02
    "storage": {"databricks": _DBX + "build_storage",
                "memory": "backend.providers.memory_extra:build_storage"},                  # V3-04
    "embedding": {"databricks": _DBX + "build_embedding",
                  "openai": "backend.providers.openai_embedding:build_embedding",
                  "memory": "backend.providers.memory_extra:build_embedding"},              # V3-07
    "vector_store": {"databricks": _DBX + "build_vector_store",
                     "memory": "backend.providers.memory_extra:build_vector_store"},        # V3-07
}
PLANNED: dict[str, dict[str, str]] = {
    "data": PLANNED_DATA, "llm": PLANNED_LLM,
    "catalog": {"purview": "Microsoft Purview (futur)"},
    "identity": {"entra_id": "Microsoft Entra ID (futur)"},
    "storage": {"azure_blob": "Azure Blob Storage (futur)"},
    "embedding": {"azure_openai": "Azure OpenAI (futur)"},
    "vector_store": {"azure_ai_search": "Azure AI Search (futur)"},
    "jobs": {},
}
# Statut d'activation : « validé » = activable par un profil Workspace ; « test » = configuration de test seulement ;
# tout Provider implémenté non listé ici est « disponible » (non activable par profil tant qu'il n'est pas validé).
# catalog / identity Databricks : refactorisation des composants V0.1 déjà en production (validés).
# storage, embedding, vector_store et OpenAI : implémentés, « disponibles » jusqu'à la recette réelle.
_VALIDATED: set[tuple[str, str]] = {("data", "databricks"), ("llm", "databricks"), ("jobs", "databricks"),
                                    ("catalog", "databricks"), ("identity", "databricks"),
                                    # Recette réelle du 29/11/2026 (compute, identité utilisateur) : qwen3/gte-large-en,
                                    # requête hybride corisk_chunks_index, RAG sourcé (DISCOVERY_V0_3_Validation.xlsx)
                                    ("embedding", "databricks"), ("vector_store", "databricks")}
_TEST_ONLY: set[tuple[str, str]] = {("data", "memory"), ("llm", "mock"), ("identity", "memory"),
                                    ("storage", "memory"), ("embedding", "memory"), ("vector_store", "memory")}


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
    out = {"data": {**{k: "disponible" for k in _DATA}, **{k: f"prévu : {v}" for k, v in PLANNED_DATA.items()}},
           "llm": {**{k: "disponible" for k in _LLM}, **{k: f"prévu : {v}" for k, v in PLANNED_LLM.items()}}}
    for kind in FAMILIES[2:]:     # V0.3 : autres familles, même format
        out[kind] = {**{k: "disponible" for k in _table(kind)},
                     **{k: f"prévu : {v}" for k, v in PLANNED.get(kind, {}).items() if k not in _table(kind)}}
    return out


def register(kind: str, name: str, target: str, *, validated: bool = False) -> None:
    """Enregistre un fournisseur d'une des familles FAMILIES. Réservé aux modules de backend.providers.

    ``validated=True`` le rend activable par un profil Workspace (décision de validation, jamais automatique).
    """
    if kind not in FAMILIES:
        raise ProviderConfigError(f"Type de fournisseur inconnu : {kind!r}")
    if not _NAME.match(name or ""):
        raise ProviderConfigError(f"Nom de fournisseur invalide : {name!r}")
    _check_target(target)
    _table(kind)[name] = target
    if validated:
        _VALIDATED.add((kind, name))


def routing_targets(default_llm: str | None) -> list[str]:
    """Providers LLM validés autres que celui par défaut (cibles possibles d'une référence « fournisseur:modèle »)."""
    ok = _VALIDATED | _OPERATIONAL
    if ("llm", default_llm) not in ok:                  # Provider de test : jamais de routage
        return []
    return sorted(n for n in _LLM if n != default_llm and (("llm", n) in ok))


_OPERATIONAL: set[tuple[str, str]] = set()     # validés en exploitation par une connexion activée (sans commit)


def set_operational(pairs: set[tuple[str, str]] | frozenset) -> None:
    """Référentiel des connexions : (famille, provider) servis par une connexion testée, validée et activée par un
    administrateur. Seuls les Providers DÉVELOPPÉS (statut disponible) deviennent activables ; prévus : jamais."""
    _OPERATIONAL.clear()
    _OPERATIONAL.update((k, n) for k, n in pairs if k in FAMILIES and n in _table(k) and (k, n) not in _TEST_ONLY)


def status(kind: str, name: str) -> str:
    """validé | test | disponible | prévu | inconnu."""
    if kind not in FAMILIES:
        return "inconnu"
    if name in _table(kind):
        return "validé" if (kind, name) in _VALIDATED or (kind, name) in _OPERATIONAL else ("test" if (kind, name) in _TEST_ONLY else "disponible")
    return "prévu" if name in PLANNED.get(kind, {}) else "inconnu"


def require_activable(kind: str, name: str, *, source: str = "profil") -> None:
    """Refuse explicitement tout Provider non implémenté ou non validé (aucun repli silencieux)."""
    st = status(kind, (name or "").strip().lower())
    if st == "validé":
        return
    reason = {"prévu": "prévu mais non développé", "inconnu": "inconnu", "test": "réservé aux tests",
              "disponible": "implémenté mais non validé"}[st]
    raise ProviderConfigError(f"Choix {source} refusé : fournisseur {kind} {name!r} {reason}.")


def catalogue() -> list[dict[str, str]]:
    """Inventaire complet par famille (Provider Management Center, documentation, tests)."""
    out = []
    for kind in FAMILIES:
        for name in sorted(_table(kind)):
            out.append({"family": kind, "name": name, "status": status(kind, name),
                        "detail": "validé en exploitation (connexion active)" if (kind, name) in _OPERATIONAL
                        and (kind, name) not in _VALIDATED else ""})
        for name, why in sorted(PLANNED.get(kind, {}).items()):
            if name not in _table(kind):
                out.append({"family": kind, "name": name, "status": "prévu", "detail": why})
    return out


def build_one(kind: str, name: str, settings: Any, host: Any, identity: str) -> Any:
    """Instancie un Provider d'une famille V0.3 (catalog, identity, storage, embedding, vector_store, jobs)."""
    if host is None:
        raise ProviderConfigError("Aucune session authentifiée : les fournisseurs ne sont jamais créés sans identité.")
    if kind not in FAMILIES:
        raise ProviderConfigError(f"Type de fournisseur inconnu : {kind!r}")
    return _instantiate(kind, (name or "").strip().lower(), settings, host, identity)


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
    if llm is not None and routing_targets(lk):   # V3-06 : routage seulement si un autre Provider LLM est validé
        from backend.providers.router import RoutingLLMProvider
        llm = RoutingLLMProvider(lk, llm, lambda name: _instantiate("llm", name, settings, host, identity))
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


def _table(kind: str) -> dict[str, str]:
    # Lecture dynamique des registres du module (compatible avec les tests qui remplacent _DATA, _LLM ou _JOBS).
    if kind == "data":
        return _DATA
    if kind == "llm":
        return _LLM
    if kind == "jobs":
        return _JOBS
    return _EXTRA[kind]


def _instantiate(kind: str, name: str, settings: Any, host: Any, identity: str) -> Any:
    table = _table(kind)
    planned = PLANNED_DATA if kind == "data" else (PLANNED_LLM if kind == "llm" else PLANNED.get(kind, {}))
    if name not in table:
        if name in planned:
            raise ProviderConfigError(f"Fournisseur {kind} {name!r} prévu mais non développé : {planned[name]}.")
        raise ProviderConfigError(f"Fournisseur {kind} inconnu : {name!r} (disponibles : {sorted(table)}).")
    target = table[name]
    _check_target(target)
    mod, fn = target.split(":", 1)
    builder: Callable[..., Any] = getattr(importlib.import_module(mod), fn)
    return builder(settings, host, identity)
