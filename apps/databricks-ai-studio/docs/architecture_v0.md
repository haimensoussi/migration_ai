# DISCOVERY — Architecture V0.1 (R11)

Statut : rédigé le 29/11/2026, à valider. Décrit le code présent dans le dossier Git `migration_ai` (non encore commité au-delà de `cee4b2d`).

## 1. Principe

Le Core métier de DISCOVERY (HAKIM, EIA Factory, agents, outils) ne connaît aucune technologie. Il reçoit des fournisseurs (Providers) déjà assemblés, conformes à des contrats Python. Databricks est le fournisseur principal de V0.1/V1, implémenté dans des adaptateurs isolés.

## 2. Couches

| Couche | Rôle | Emplacement | Peut importer un SDK |
| --- | --- | --- | --- |
| 1. Hébergement / UI | Authentification, session, pages Streamlit | `app.py`, `ui/`, `views/` | Non (sauf `ui/state.py`, point d'assemblage) |
| 2. Core métier | HAKIM, EIA, agents, outils, registre | `backend/` (hors `providers/`), `tools/` | Non |
| 3. Provider Factory | Assemble les fournisseurs selon la configuration | `backend/providers/factory.py` | Non (chargement « module:fonction » à la demande) |
| 4. Adaptateurs | Implémentations des contrats | `backend/providers/databricks_*.py`, `memory_*.py` | Oui, uniquement ici |

## 3. Contrats

* `DataProvider` (`data.py`, 12 membres) : `capabilities`, `dialect`, `query`, `execute`, `list_catalogs`, `list_schemas`, `list_tables`, `describe_table`, `column_tags`, `upsert`, `replace_where`, `qualify`, `current_user`.
* `LLMProvider` (`llm.py`, 4 membres) : `list_models`, `capabilities`, `chat`, `chat_stream`.
* `CatalogOps` (`catalog.py`) : capacités optionnelles de catalogue (connexions, fonctions, requêtes HTTP, EXPLAIN).
* `JobsProvider` (`jobs.py`) : lecture des exécutions d'ordonnanceur.
* `SqlDialect` (`dialect.py`) : `DatabricksDialect`, `AnsiDialect` ; le dialecte est toujours déclaré par le fournisseur.
* Erreurs normalisées (`errors.py`) : `ProviderError`, `ProviderConfigError`, `CapabilityNotSupported`, `DataError` (`DataTimeout`, `DataPermissionError`, `DataNotFound`), `LLMError` (`LLMTimeout`, `LLMRateLimited`, `LLMPermissionError`).

## 4. Fournisseurs disponibles

| Type | Nom | Module | Usage |
| --- | --- | --- | --- |
| Données | `databricks` | `databricks_factory:build_data` | Production |
| Données | `memory` | `memory_data:build_data` (SQLite) | Tests hors ligne (R10) |
| LLM | `databricks` | `databricks_factory:build_llm` | Production |
| LLM | `mock` | `memory_llm:build_llm` | Tests hors ligne (R10) |
| Jobs | `databricks` | `databricks_factory:build_jobs` | Production |

Prévus et refusés explicitement par la fabrique : `azure_sql`, `postgresql`, `openai`, `azure_openai`, `anthropic`, `nvidia`.

Sélection : variables `AI_STUDIO_DATA_PROVIDER` et `AI_STUDIO_LLM_PROVIDER`, lues par `backend/config.py` (défaut `databricks`).

## 5. Identités

Un `ProviderBundle` (data, llm, identité) est construit par identité :
* utilisateur connecté : données, outils, modèles ;
* compte de service de l'App (`app`) : configuration de l'application (`ctx.app_data`).

La fabrique transmet l'identité fournie par l'hébergement, sans jamais en créer.

## 6. Contexte des outils

`ToolContext` expose `data`, `llm`, `app_data`, `jobs`, `allowed_tables`, `max_rows`, `conversation_id`, `user_email`, `delegate`. Les alias `sql`, `workspace`, `app_sql` ont été retirés en R9.

## 7. Garde-fous automatiques

* `tests/test_architecture.py` : aucun import Databricks ni Streamlit dans le Core.
* `tests/test_r10_guards.py` : SQLite et les fournisseurs de test ne sont importés que par les adaptateurs.
* `tests/test_sql_guard.py`, `tests/test_providers_contracts.py`.

## 8. Résultats de tests (29/11/2026, copie isolée du dossier)

* Suite unitaire : 844 réussis, 31 ignorés.
* Harnais hors ligne `tests/offline_harness.py` (aucun SDK, aucun réseau, aucun credential) : 18 étapes, 12 conformes, 1 partielle, 5 en échec. Les échecs correspondent à des constructions propres à Databricks (`MERGE`, `current_timestamp()`…) que SQLite n'exécute pas ; ils sont journalisés.
* Intégration réelle (`DISCOVERY_IT=1`) : 30 réussis, 1 ignoré (mesure R9, à refaire après consolidation).

## 9. Ajouter un fournisseur

1. Écrire un module dans `backend/providers/` (couche 4) exposant `build_data(settings, host, identity)` ou `build_llm(settings, host, identity)`.
2. Implémenter le contrat complet et déclarer ses capacités (`DataCapabilities`, `LLMCapabilities`) et son dialecte.
3. Traduire les erreurs du fournisseur en erreurs normalisées.
4. L'enregistrer : `factory.register(kind, name, "backend.providers.module:fonction")` ou dans la table `_DATA` / `_LLM`.
5. Le sélectionner par configuration, sans modifier le Core.
6. Ajouter les tests de contrat et vérifier que les garde-fous restent verts.

## 10. Évolution prévue en V1 : Dynamic Provider Framework

* Provider Registry : découverte des fournisseurs et de leurs capacités (base existante : `available()` et `register()`).
* Sélection selon le Workspace, les capacités requises et les politiques de gouvernance.
* Nouveaux contrats (V1) : `DocumentProvider`, `EmbeddingProvider`, `VectorStoreProvider` (Knowledge Center).
* Contrats seulement pour Azure, AWS, GCP et NVIDIA ; aucune implémentation en V1.

## 11. Limites connues

* `policy_engine.py` et `hakim_guard.py` sont écrits mais non branchés (prévu en L4).
* Recette R10 sur l'App à réaliser après consolidation et déploiement.
* Le fournisseur `memory` n'exécute pas les constructions SQL propres à Databricks.
