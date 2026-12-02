# DISCOVERY V1.1 — Architecture cible et architecture livrée (L01)

Référence : `docs/audit/DISCOVERY_V1_1_Development_Plan_rev3.xlsx`. Principe : **Own the Intelligence — Leverage the Technology** ; stratégie : **Develop Once — Use Everywhere — Evolve Continuously**.

## 1. Producteurs et consommateurs

| Producteurs — DISCOVERY Core | Consommateurs — Workspaces |
|---|---|
| HAKIM (unique), agents et équipes système, Workspace Factory, EIA Factory, Skills et Tools mutualisés, moteurs, Knowledge Center, Dynamic Provider Framework, gouvernance et monitoring | Managers et agents métiers, Agentic Teams, Agent Mesh, Business Skills et Tools, IA Apps, workflows, KPI et cockpits |

Règles : aucun code métier dans le Core ; un Workspace référence les assets du Core et ne les copie jamais ; aucun deuxième Runtime ; Zero Data Ingestion (le manifeste ne stocke que des noms de sources).

## 2. Niveaux

1. DISCOVERY Factory (portail, supervision).
2. Intelligent Workspace Factory : `backend/factory/` (I1).
3. DISCOVERY Workspaces : un manifeste par Workspace (`WorkspaceManifest`).
4. DISCOVERY Shared Core : Runtime V1, providers, Knowledge Center, agents système V1 (inchangés).

La hiérarchie et les droits Enterprise / Domain / Project de V1 (`backend/workspaces.py`) restent la référence d'accès ; le manifeste V1.1 décrit l'environnement intelligent d'un Workspace.

## 3. Séparation des responsabilités

* Workspace Factory : environnement, composants WS01-WS20, capacités, assets mutualisés, cycle de vie.
* EIA Factory (EIA Architect, @architecte AG10) : données, domaines, organisation intelligente, Agent Mesh. La Workspace Factory ne stocke qu'une référence (`org_ref`) vers l'organisation publiée.
* Workspace Factory Team : WF-AG01 Leader et WF-AG02 Workspace Architect (LLM) ; Builder, Asset, Validation et Lifecycle (façades Python). Le moteur I1 n'appelle aucun LLM.

## 4. Workspace Capability Framework

| Responsabilité | Implémentation | Statut |
|---|---|---|
| Capability Registry | `capabilities.CapabilityRegistry` (toutes versions, publication idempotente) | Livré I1 |
| Capability Manifest | `capabilities.CapabilityManifest` (version, dépendances, permissions, menus, assets, événements) | Livré I1 |
| Capability Manager | `engine.activate / deactivate / upgrade` avec validation humaine (`approved_by`) | Livré I1 |
| Dependency Manager | `CapabilityRegistry.check` + `dependents` | Livré I1 |
| Workspace Configuration | `WorkspaceManifest.capabilities / config` | Livré I1 |
| Dynamic Navigation | `engine.navigation` (template + capacités actives) | Livré I1 (rendu UI en I5) |
| Asset Generator | registre `assets.AssetRegistry` | Registre I1, génération en I2 (L10) |
| HAKIM Context Manager | `engine.context` + `propose` | Contrat I1, branchement HAKIM en I3 |
| Lifecycle Engine | `engine.upgrade` + snapshots `FactoryStore.history` | I1 ; persistance et migrations I2 (L11) |
| Rollback Mechanism | `engine.rollback` + rollback automatique si vérification KO | Livré I1 |
| Event Contracts | `events_out / events_in` déclarés | Préparation seulement (pas de routage) |

Cycle : développement dans le Core → publication → compatibilité (`check`) → proposition HAKIM (`propose`) → validation humaine → activation sans recréation → menus générés → tests → mise à disposition.

## 5. Versions futures

`ENT_TWIN` et `GROWTH_STRATEGY` (V3), `PHYSICAL_CORE` (V4), `TWIN_SYNC` (V5, dépend des deux jumeaux) sont **réservées** dans le registre : aucun menu, aucun asset, aucune activation possible en V1.1. Elles sont optionnelles par Workspace (un Workspace Finance n'a pas à activer `PHYSICAL_CORE`).

## 6. Livré vs cible (I1)

* Livré : `backend/factory/{templates,manifest,capabilities,assets,engine}.py`, tests `tests/test_v1_1_i1_factory.py`.
* Non livré (incréments suivants) : persistance Delta (I2), rôles et workflows (I2-I3), HAKIM (I3), EIA et Agent Mesh (I4), interfaces (I5), recette (I6).
* Stockage I1 : en mémoire (aucune table créée, aucune table V1 modifiée).

## 7. Livré I2 (L07, L08, L10, L11)

| Lot | Module | Contenu |
|---|---|---|
| L07 | `backend/factory/team.py` | 6 rôles (WF-AG01 Leader et WF-AG02 Architect en LLM via `llm_calls.call_model`, 4 façades Python), rôles sélectionnés par workflow (jamais les 6), repli déterministe si sortie LLM invalide, clés d'organisation métier retirées des propositions de l'Architect |
| L08 | `backend/factory/skills.py` | 12 Skills système WF-SK01 à WF-SK12 (2 LLM, 10 Python), contrats d'entrée contrôlés, schémas d'outils pour le function-calling, trace d'exécution |
| L10 | `backend/factory/asset_generator.py` | 8 assets du Core pointés sur les modules V1 existants, assets et registres initiaux par référence, génération idempotente, nouveaux types d'assets (`assets.register_kind`) |
| L11 | `backend/factory/persistence.py`, `lifecycle.py`, `validation.py`, `database/workspace_factory_schema.sql` | Persistance append-only via DataProvider (3 tables `wf_*`, DDL non exécutée), rechargement après redémarrage, archivage et restauration à l'identique, mise à niveau de template sans perte, 12 contrôles de conformité VC01-VC12, diagnostic et réparation validée |

Non livré en I2 : orchestration des 9 workflows et branchement HAKIM (I3), création des tables `wf_*` dans `dataops_dev.ai_studio` (à valider), comportement d'un modèle réel (tests sur MockLLMProvider).
