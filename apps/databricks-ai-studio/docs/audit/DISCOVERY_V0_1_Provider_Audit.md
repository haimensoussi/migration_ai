# DISCOVERY V0.1 — Audit architectural et inventaire des Providers

* Version auditée : commit `a89bcaa33adc35ec0ed9985a316c64c111fc7749` (main, déployé le 29/11/2026 10:22 UTC).
* Méthode : analyse statique du code réel (AST Python, graphe d'imports, recherches par motifs), import de chaque module avec SDK et réseau bloqués, exécution des tests par famille. Aucun code modifié.
* Règle de maturité : une interface ou une classe seule ne suffit pas. Critères vérifiés pour chaque Provider : C = contrat Python (Protocol), A = au moins un adaptateur, F = instancié par la fabrique, U = consommé par le Core ou l'UI, T = tests exécutés et réussis, P = au moins deux adaptateurs (portabilité prouvée).
  * **Opérationnel** : C+A+F+U+T+P.
  * **Partiel** : contrat et adaptateur présents, mais un critère manque (fabrique, second adaptateur, tests).
  * **Déclaré** : cité dans la configuration ou la feuille de route, aucun adaptateur.
  * **Absent** : aucun contrat ; la fonction peut exister codée en direct, hors Provider.

## 1. Architecture AS IS

### 1.1 Couches mesurées

| Couche | Paquet | Fichiers | Lignes |
| --- | --- | --- | --- |
| Interface utilisateur | `app.py`, `views/`, `ui/` | 42 | 5 699 |
| Python Core (métier, runtime, HAKIM, orchestration, persistance) | `backend/*.py` | 28 | 6 451 |
| Core EIA (mesh, alerting, prévision, staffing, équipes) | `backend/eia/` | 18 | 4 675 |
| SaaS (tenants, setup) | `backend/saas/` | 7 | 1 300 |
| Outils des agents | `tools/` | 27 | 3 643 |
| Provider Framework | `backend/providers/` | 15 | 1 959 |
| Données initiales | `database/` | 2 | 60 |
| Tests | `tests/` | 74 | 11 356 |

### 1.2 Dépendances réelles entre couches (nombre d'imports)

```mermaid
flowchart TD
  APP[app.py] -->|2| UI[ui/]
  VIEWS[views/] -->|40| UI
  VIEWS -->|20| CORE[backend Core]
  VIEWS -->|7| EIA[backend/eia]
  VIEWS -->|5| TOOLS[tools/]
  VIEWS -->|1| PROV[backend/providers]
  UI -->|22| CORE
  UI -->|3| EIA
  UI -->|3| TOOLS
  UI -->|2| PROV
  TOOLS -->|41| CORE
  TOOLS -->|8| EIA
  TOOLS -->|5| PROV
  CORE -->|8| PROV
  CORE -.->|8 inversion| TOOLS
  EIA -->|5| CORE
  EIA -.->|1| TOOLS
  SAAS[backend/saas] -->|2| CORE
  PROV -->|1| CORE
  LEG[sql_client / model_client / security] -->|SDK| DBX[(Databricks SDK)]
  PROV -->|reçoit la session host| LEG
```

Constats :
* `streamlit`, `pandas`, `altair`, `pydeck` ne sont importés que par `app.py`, `ui/` et `views/` : le Core est indépendant de l'UI.
* Inversion à corriger : le Core importe 8 fois `tools/`, et `backend/eia` 1 fois.
* Le SDK Databricks n'est importé que par 3 modules historiques, situés à la racine de `backend/` et non dans `backend/providers/` : `sql_client.py`, `model_client.py`, `security.py`.
* `requests` n'est importé que par `backend/model_client.py`.

### 1.3 Composants par couche

| Couche | Composants principaux |
| --- | --- |
| Interface utilisateur | 20 pages `views/`, composants `ui/` (chat, cartes, rapports, thème), `ui/state.py` (assemblage de session) |
| Agent Runtime et orchestration | `agent_runtime`, `orchestrator`, `hakim`, `hakim_plan`, `hakim_guard`, `mentions`, `tools/orchestration.py` |
| Agents, équipes, outils | `agent_repository`, `agent_designer`, `agent_contracts`, `teams`, `team_repository`, `tool_registry`, `tool_builder`, `tool_designer`, `tools/*` |
| Persistance | `DataProvider`, `agent_repository`, `team_repository`, `eia/store`, `saas/store`, `transformation`, `publication` |
| Provider Framework | `backend/providers/` : contrats, fabrique, adaptateurs Databricks, mémoire et simulé |
| Sécurité et identités | `security.py` (compte de service, utilisateur via en-têtes de l'App), `policy_engine`, `sql_guard`, `hakim_guard` |
| Intégrations externes | `tools/http_tools`, `tools/power_automate`, `flux`, `CatalogOps.http_request` |
| Monitoring et gouvernance | `eia/alerting`, `eia/kpi`, `eia/console`, `policy_engine`, journaux en tables (`tool_calls`, `generation_log`, `app_power_log`) |

## 2. Inventaire des Providers

### 2.1 Synthèse

| Famille | Contrat | Adaptateurs | Fabrique | Tests (fichiers : résultat) | Critères | Maturité |
| --- | --- | --- | --- | --- | --- | --- |
| Data | `DataProvider` | Databricks, InMemory (SQLite) | oui | 25 : 360 réussis, 20 ignorés | C A F U T P | Opérationnel |
| LLM | `LLMProvider` | Databricks, Mock | oui | 9 : 153 réussis, 14 ignorés | C A F U T P | Opérationnel |
| Dialecte SQL (transverse) | `SqlDialect` | Databricks, ANSI, SQLite | via `dialect_of` | 4 : 99 réussis, 7 ignorés | C A U T P | Opérationnel |
| Catalog | `CatalogOps` | Databricks | non (fonction `catalog_ops`) | 3 : 37 réussis, 7 ignorés | C A U T | Partiel |
| Execution (Jobs) | `JobsProvider` | Databricks | oui (`_JOBS`) | 2 : 45 réussis | C A F U T | Partiel |
| Identity | aucun | `security.py` (Databricks) | hôte transmis, non interprété | 4 : 94 réussis, 7 ignorés | A U T | Partiel, sans contrat |
| Notification | `Notifier`, `KpiSource` (dans `eia/alerting`) | Memory, Power Automate, SQL KPI | non | 5 : 110 réussis | C A U T P | Partiel, hors Provider Framework |
| Integration (API, SDK, MCP) | aucun | `http_tools`, `power_automate`, `CatalogOps.http_request` | non | 7 : 97 réussis, 7 ignorés | A U T | Absent comme Provider ; MCP absent |
| Automation | aucun | `flux` (Power Automate), `job_tools` | non | 2 : 38 réussis | A U T | Absent comme Provider |
| Rendering | aucun | `chart_tools`, `map_tools`, `smartart_tools`, `report_tools`, `excel_tools` | non | 9 : 63 réussis | U T | Absent comme Provider (fonction présente) |
| Observability | aucun | écritures en tables (`tool_calls`, `generation_log`, `app_power_log`) | non | non isolés | U | Absent ; coûts absents |
| Memory (agents) | aucun | historique en table `conversations` | non | non isolés | U | Absent |
| Optimization | aucun | heuristique `eia/staffing` | non | inclus suite EIA | U | Absent |
| Simulation | aucun | `eia/forecast` = prévision statistique, pas une simulation | non | inclus suite EIA | — | Absent |
| Storage | aucun | exports en mémoire (`BytesIO`) | non | — | — | Absent |
| Document | aucun | aucun code dans l'App | non | — | — | Absent (L7a, S2) |
| Embedding | aucun | aucun code dans l'App | non | — | — | Absent (L7a, S2) |
| Vector Store | aucun | aucun code dans l'App | non | — | — | Absent (L7a, S2) |
| Data et LLM hors Databricks | — | `azure_sql`, `postgresql`, `openai`, `azure_openai`, `anthropic`, `nvidia` | refus explicite | — | — | Déclarés (`PLANNED_*`) |

Les groupes de tests se recoupent : un même fichier peut couvrir plusieurs familles. La suite complète compte 844 tests réussis et 31 ignorés (intégration Databricks sous `DISCOVERY_IT=1` : 30 réussis, 1 ignoré).

### 2.2 Détail des Providers existants

**Data — `backend/providers/data.py`**
* Responsabilité : lecture, écriture et métadonnées des données.
* Méthodes : `capabilities`, `dialect`, `query`, `execute`, `list_catalogs`, `list_schemas`, `list_tables`, `describe_table`, `column_tags`, `upsert`, `replace_where`, `qualify`, `current_user`. Types `QueryResult`, `TableInfo`, `ColumnInfo`, `DataCapabilities` ; contrôles `check_identifier`, `check_query_result`.
* Adaptateurs : `DatabricksDataProvider` (`databricks_data.py`, s'appuie sur `sql_client.py`, API Statement Execution) ; `InMemoryDataProvider` (`memory_data.py`, SQLite stdlib, droits simulés, adaptations SQL journalisées).
* Configuration : `AI_STUDIO_DATA_PROVIDER` (défaut `databricks`), catalogue et schéma `AI_STUDIO_CATALOG` / `AI_STUDIO_SCHEMA` (défauts `dataops_dev` / `ai_studio`), `DATABRICKS_WAREHOUSE_ID`, `AI_STUDIO_MAX_ROWS`, `AI_STUDIO_SQL_TIMEOUT_S`.
* Identités : un fournisseur par identité (utilisateur ou compte de service) ; la fabrique refuse toute création sans session.
* Limitations : `upsert` et `replace_where` en SQL Databricks ; pas de pool de connexions ; adaptateur InMemory incompatible avec `current_timestamp()` et `MERGE INTO` (section 3).

**LLM — `backend/providers/llm.py`**
* Méthodes : `list_models`, `capabilities`, `chat`, `chat_stream` ; types `ToolCall`, `ChatResult`, `ModelInfo`, `LLMCapabilities` ; `normalize_usage`, `check_chat_result`.
* Adaptateurs : `DatabricksLLMProvider` (via `model_client.py`, format OpenAI chat completions, appel d'outils, streaming) ; `MockLLMProvider` (réponses scriptées).
* Configuration : `AI_STUDIO_LLM_PROVIDER`, `AI_STUDIO_DEFAULT_MODEL` (défaut `databricks-claude-sonnet-4-6`).
* Limitations : un modèle par défaut global ; pas de sélection par agent ou équipe dans la fabrique ; pas de suivi des coûts.

**Catalog — `backend/providers/catalog.py`**
* Méthodes : `catalog_kinds`, `check_table`, `table_details`, `explain`, `list_connections`, `check_connection`, `check_function`, `http_request`, `explain_http`.
* Adaptateur unique : `DatabricksCatalogOps`. Consommateurs : `tool_builder`, `custom_tools`, `hakim_write_tools`, `uc_tools`, `views/transformation`.
* Limitations : hors registre de la fabrique ; aucun adaptateur hors ligne.

**Execution — `backend/providers/jobs.py`**
* Méthodes : `get_run`, `list_runs` (lecture seule). Adaptateur `DatabricksJobsProvider`.
* Instanciation : registre `_JOBS`, ajouté au `ProviderBundle` seulement pour l'utilisateur (pas pour le compte de service).
* Consommateurs : `tools/job_tools.py`, `ui/state.py` via `bundle.jobs`. Le contrat `JobsProvider` n'est importé par aucun module consommateur.
* Limitations : pas de lancement ni d'annulation ; pas d'adaptateur hors ligne.

**Dialecte SQL — `backend/providers/dialect.py`**
* Méthodes : `quote`, `date_of`, `count_if`, `approx_distinct`, `as_text`, `since_days`, `days_ago_date`, `month_start`. Implémentations Databricks, ANSI, SQLite. Neuf modules consommateurs.
* Limitations : ne couvre pas l'horodatage courant ni les fusions, d'où les incompatibilités R10.

**Identity — `backend/security.py`**
* Fonctions : `app_client`, `resolve_user` (session utilisateur à partir des en-têtes de Databricks Apps), `user_display_name`, `UserIdentity`, `UserAuthMissing`.
* Limitations : aucun contrat ; dépend directement du SDK ; non remplaçable sans modifier `ui/state.py`.

**Notification — `backend/eia/alerting.py` et `backend/eia/adapters.py`**
* Contrats `KpiSource` et `Notifier` ; adaptateurs `SqlKpiSource`, `MemoryNotifier`, `PowerAutomateNotifier`. Consommateurs : `eia/agents`, `eia/console`, `views/notifications`.
* Bon modèle à généraliser, mais hors du Provider Framework : pas de fabrique, pas de configuration par Workspace.

**Fabrique — `backend/providers/factory.py`**
* `available()`, `register(kind, name, target)`, `build(...)` et `ProviderBundle(data, llm, identity, data_kind, llm_kind, meta, jobs)`.
* Sécurité : chemins limités à `backend.providers.*`, noms validés, refus explicite des Providers déclarés, contrôle du contrat à l'instanciation.
* Limitations : `register` n'accepte que `data` et `llm` ; registres séparés en dur (`_DATA`, `_LLM`, `_JOBS`) ; configuration globale à l'App, pas par Workspace.

## 3. Découplage technologique

### 3.1 Indicateurs vérifiables

| Critère | Mesure | Lecture |
| --- | --- | --- |
| Modules `backend/` et `tools/` importables sans SDK, sans `requests`, sans UI et sans réseau | 92 sur 95 (97 %) | Les 3 échecs sont `sql_client`, `model_client`, `security` |
| Modules du Core important le SDK Databricks | 3 (adaptateurs historiques hors `backend/providers/`) | À déplacer dans `backend/providers/databricks/` |
| Appels `w.*` directs au SDK | 11 : 2 dans les Providers, 9 hors (`sql_client` 3, `model_client` 2, `saas/setup_checks` 2, `security` 2) | `setup_checks` contourne les Providers |
| `current_timestamp()` | 51, dont 48 hors Providers ; principaux fichiers : `saas/store` 17, `agent_repository` 11, `publication` 5, `transformation` 5, `flux` 3 | Non portable ; R10 n'en a détecté que 3 sur les chemins exécutés par le harnais |
| `MERGE INTO` | 6 en Python, dont 4 dans `saas/store.py` hors Providers ; plus les scripts `sql/mesh_schema.sql` (4) et `sql/saas_schema.sql` (1) relevés en R10 | Remplacer par `DataProvider.upsert` |
| `REPLACE WHERE`, `USING DELTA`, `TBLPROPERTIES` | 100 % dans les Providers | Conforme |
| `information_schema` hors Providers | 2 (`tool_designer`, `views/transformation`) | Contournement de `list_tables` / `describe_table` |
| `DESCRIBE` / `SHOW` hors Providers | 18 occurrences, dont des listes d'autorisation de `sql_guard` | À qualifier : texte de garde ou SQL exécuté |
| `dataops_dev` codé en dur | 16 occurrences dans 10 fichiers (dont `config.py` 3 en valeur par défaut, `database/seed_data.py` 4, `hakim.py` 2) | Configuration à centraliser |
| Point de terminaison LLM codé en dur | 1 valeur par défaut (`config.py`) | Acceptable comme défaut |
| Suite de tests sans Databricks | 844 réussis, 31 ignorés (intégration) | Conforme |
| Harnais hors ligne R10 | 18 étapes : 12 conformes, 1 partielle, 5 en échec | Les échecs sont les 5 incompatibilités SQL |

### 3.2 Les cinq incompatibilités SQL R10

| ID | Fichier | Motif | Correction prévue |
| --- | --- | --- | --- |
| V02-SQL-01 | `agent_repository.py:_insert_version` | `current_timestamp()` | Horodatage Python en paramètre |
| V02-SQL-02 | `transformation.py:insert_plan` | `current_timestamp()`, `CAST` | Idem |
| V02-SQL-03 | `policy_engine.py:log` | `current_timestamp()`, `CAST` | Idem |
| V02-SQL-04 | `saas/store.py:insert_tenant` | `MERGE INTO` | `DataProvider.upsert` |
| V02-SQL-05 | `sql/mesh_schema.sql`, `sql/saas_schema.sql` | `MERGE INTO` | `upsert` ou script par dialecte |

Le périmètre réel est plus large que ces cinq points : 48 `current_timestamp()` et 4 `MERGE INTO` hors Providers. La correction doit être systématique : une méthode `now()` dans `SqlDialect` ou un horodatage Python, plus un test d'architecture qui interdit ces motifs hors Providers.

### 3.3 Compatibilité d'exécution

L'App tourne en Python 3.11 et les tests en Python 3.12. Le correctif `a89bcaa` a supprimé la seule f-string incompatible détectée. Un test permanent de compatibilité 3.11 est recommandé en L0-B.

## 4. Architecture cible TO BE — Dynamic Provider Framework

```mermaid
flowchart LR
  subgraph Core[Python Core — sans SDK]
    RT[Agent Runtime / HAKIM]
    BIZ[Métier EIA]
  end
  RT --> RES[Provider Resolver]
  BIZ --> RES
  RES --> REG[Provider Registry<br/>famille x technologie]
  RES --> WSP[Profil Workspace<br/>fournisseurs, modèles, politiques]
  RES --> CAP[Découverte des capacités]
  RES --> SEC[Connexions sécurisées<br/>secrets, connexions UC, identité]
  REG --> DBX[Adaptateurs Databricks]
  REG --> LOC[Adaptateurs locaux<br/>SQLite, Mock, Memory]
  REG --> AZ[Azure]
  REG --> AWS[AWS]
  REG --> GCP[GCP]
  REG --> NV[NVIDIA]
```

| Besoin | Réutilisation de l'existant | Évolution |
| --- | --- | --- |
| Sélection par Workspace | `build(settings, host, identity)`, `Settings` | `WorkspaceProfile` (famille, technologie, paramètres) lu par la fabrique ; défaut = configuration actuelle |
| Modèle par agent ou équipe | `LLMProvider.list_models`, `AgentConfig` | Résolution agent, puis équipe, puis Workspace, puis défaut ; validation par `capabilities` |
| Découverte des capacités | `DataCapabilities`, `LLMCapabilities`, `CapabilityNotSupported` | Méthode `capabilities()` commune à toutes les familles ; `available()` étendu |
| Configuration centralisée | `config.py`, variables `AI_STUDIO_*` | Profils stockés via `DataProvider` ; suppression des `dataops_dev` en dur |
| Connexions sécurisées | hôte opaque, `ProviderConfigError` | Références de secrets ou de connexions UC, jamais de valeurs en clair ; identité par contrat `IdentityProvider` |
| Nouveaux adaptateurs sans toucher au Core | `register`, préfixe `backend.providers.`, `PLANNED_*` | Registre générique `dict[famille, dict[nom, cible]]` ; un module par technologie |
| Portabilité | InMemory, Mock, `SqlDialect` | Contrats d'abord ; implémentations Azure, AWS, GCP, NVIDIA hors V1 |

Nouveaux contrats à créer, par priorité :
1. Généraliser : `IdentityProvider`, `CatalogProvider` (renommage de `CatalogOps`), `JobsProvider` en lecture et action, `NotificationProvider` (reprise de `Notifier`).
2. RAG (L7a, S2) : `DocumentProvider`, `EmbeddingProvider`, `VectorStoreProvider`.
3. Plateforme : `StorageProvider`, `MemoryProvider`, `ObservabilityProvider` (journaux et coûts), `IntegrationProvider` (HTTP, MCP).
4. Après V1 : `AutomationProvider`, `RenderingProvider`, `OptimizationProvider`, `SimulationProvider`.

## 5. Écarts et plan

Le message de demande s'arrêtant à « actuellement en développement, notamment dans », la colonne « En cours » reprend l'organisation validée : S1 Runtime (L0-B), S2 RAG (L7a, L7b), S3 Socle V1 (L1 à L6). Les charges sont celles du plan V1 validé.

| Famille | Existe en V0.1 | En cours | Écart à combler | Lot V1 |
| --- | --- | --- | --- | --- |
| Data | Opérationnel | S1 : V02-SQL-01 à 05 | 48 `current_timestamp()`, 4 `MERGE` hors Providers ; profil Workspace | L0-B |
| LLM | Opérationnel | — | Modèle par agent ou équipe ; coûts | L0-B, L3 |
| Dialecte SQL | Opérationnel | — | `now()`, fusion portable | L0-B |
| Catalog | Partiel | — | Fabrique ; adaptateur hors ligne | L0-B |
| Execution | Partiel | — | Fabrique générique ; adaptateur hors ligne | L0-B, L9 |
| Identity | Partiel, sans contrat | — | Contrat ; déplacer `security.py` dans les Providers | L0-B, L2 |
| Notification | Partiel, hors Framework | — | Intégration à la fabrique | L9 |
| Integration | Absent comme Provider | — | Contrat HTTP, MCP | L8 |
| Automation | Absent comme Provider | — | Contrat après V1 ; flux conservés | L9 |
| Document, Embedding, Vector Store | Absents dans l'App | S2 : RAG L01 à L06 | Contrats et adaptateurs Databricks | L7a |
| Storage | Absent | — | Contrat, adaptateur Volumes | L7a |
| Memory | Absent | — | Contrat mémoire d'agent | L3 |
| Observability | Absent | — | Contrat journaux et coûts | L9 |
| Rendering, Optimization, Simulation | Absents comme Providers | — | Hors V1 (fonctions conservées) | V2 |
| Data et LLM hors Databricks | Déclarés | — | Contrats seulement en V1 | V2 |

## 6. Limites de l'audit

* Analyse statique : les motifs SQL dans des chaînes de garde ou de documentation sont comptés comme des occurrences ; les 18 `DESCRIBE`/`SHOW` restent à qualifier.
* Les familles sans contrat ont été repérées par mots-clés puis vérifiées module par module ; une fonction codée sous un autre nom peut avoir échappé.
* Les tests par famille ont été exécutés sur une copie du commit `a89bcaa`, en Python 3.12.
* Le code RAG de la session S2 n'est pas dans ce dépôt et n'est pas audité.
