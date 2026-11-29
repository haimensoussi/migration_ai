# DISCOVERY V0.3 — Dynamic Provider Framework : recette et mapping Azure / NVIDIA

Date : 29/11/2026. Base : commit `a89bcaa`. État : développé, non commité.

## 1. Lots livrés

| Lot | Livrable | Fichiers | Statut |
| --- | --- | --- | --- |
| V3-00 | Cadrage, spikes B01-B05 | plan xlsx, architecture html | terminé |
| V3-01 | Noyau (SecretRef, Health, Profils, Resolver, 8 familles) | providers/secrets, health, profiles, resolver, factory | développé |
| V3-02 | Catalog et Identity ; SDK chargé à l'appel | providers/identity, databricks_identity, databricks_factory ; security, sql_client, model_client | développé, validé |
| V3-04 | StorageProvider (Volumes UC) avec périmètre de racines | providers/storage, databricks_storage, memory_extra | disponible (B05) |
| V3-05 | OpenAILLMProvider | providers/openai_llm | disponible (B01, B02, R2) |
| V3-06 | Routage `fournisseur:modèle`, actif seulement si un 2e LLM est validé | providers/router, factory.routing_targets | développé |
| V3-07 | Embedding (Databricks, OpenAI) et Vector Store (Vector Search, mémoire hybride RRF) | providers/embedding, databricks_embedding, openai_embedding, vector_store, databricks_vector | disponible |
| V3-08 | DocumentService (découpage, ai_parse_document, indexation, recherche) | services/documents | développé |
| V3-09 | Voix : clé par référence `AI_STUDIO_VOICE_KEY_REF`, mesure | backend/voice, views/hakim_voix | développé, désactivé |
| V3-10 | PowerAutomateGateway : point d'entrée unique (Smart Office, notifications EIA) | services/power_automate_gateway, tools/power_automate, eia/adapters | développé |
| V3-11 | Observabilité : latence p50/p95, erreurs, jetons, sans prompt ni secret | services/observability, llm_calls | développé |
| V3-12 | Provider Management Center (inventaire, santé, métriques, profil admin) | views/providers, services/provider_center, app.py | développé |
| V3-13 | Mapping Azure et NVIDIA (section 3) | ce document | terminé (conception) |
| V3-14 | Recette (section 2) | tests/test_v3_lots.py | hors ligne : OK ; réelle : en attente |

## 2. Recette

Hors ligne (compute serverless, Python 3.12, copie du dépôt) :

* suite complète : 923 réussis, 31 ignorés, 0 échec (897 avant V3-02) ;
* nouveaux tests : 26 (test_v3_lots.py) + 36 (V3-01) + 17 (V3-05) ;
* harnais sans réseau ni SDK : 12 ok, 5 erreur, 1 partiel (identique à V0.1) ;
* compatibilité Python 3.11 (f-strings) : aucun problème détecté ;
* import du framework complet : 52 ms ; catalogue : 26 entrées (5 validé, 5 disponible, 6 test, 10 prévu).

Comportement V0.1 conservé : sans profil, `databricks` reste le Provider par défaut ; aucun routage n'est actif
tant qu'OpenAI n'est pas validé ; les agents existants (`databricks-claude-sonnet-4-6`) sont inchangés.

Recette réelle à réaliser après déploiement :

| Contrôle | Prérequis | Critère |
| --- | --- | --- |
| Page Providers visible (Administration) | déploiement | inventaire affiché, profil en lecture seule hors admin |
| Table `provider_profiles` | exécuter `database/provider_schema.sql` | enregistrement d'un profil par un admin |
| Embedding Databricks | droit CAN_QUERY sur `databricks-qwen3-embedding-0-6b` | vecteurs renvoyés |
| Vector Search | droit sur un index Direct Access | requête hybride OK |
| Stockage Volumes | scope files de l'App (B05) | lecture/écriture sous `/Volumes/dataops_dev/ai_studio/` |
| OpenAI LLM et embeddings | B01 réseau, B02 secret `openai-key`, accord sécurité R2 | passage « disponible » vers « validé » |
| Voix | mêmes prérequis + `AI_STUDIO_VOICE_ENABLED=true` | clé éphémère obtenue |
| Power Automate | ressource `smart-office-flow` | journal de la passerelle alimenté |

Passage d'un Provider à « validé » : ajout du couple dans `factory._VALIDATED` après recette réelle, par commit.

## 3. Mapping Azure et NVIDIA (V3-13, conception)

Chaque cible reste « prévu » dans le catalogue : aucune n'est activable tant qu'un adaptateur n'est pas développé
et recetté. Le contrat Python ne change pas ; seul un module `backend/providers/<fournisseur>_<famille>.py` est ajouté
puis enregistré par `factory.register()`.

| Famille | Databricks (défaut) | Azure | NVIDIA | Point d'attention |
| --- | --- | --- | --- | --- |
| llm | Model Serving / Unity Gateway | Azure OpenAI (API compatible OpenAI : réutiliser OpenAILLMProvider avec base_url et en-tête api-key) | NIM (API compatible OpenAI) | réutilisation quasi directe de V3-05 |
| embedding | Model Serving | Azure OpenAI embeddings | NIM embeddings (NeMo Retriever) | dimension des vecteurs fixée par index |
| vector_store | Mosaic AI Vector Search | Azure AI Search | cuVS / Milvus GPU | filtres et recherche hybride à vérifier |
| storage | Volumes UC | Azure Blob / ADLS Gen2 | non applicable | périmètre de racines conservé |
| catalog | Unity Catalog | Microsoft Purview | non applicable | lecture seule au départ |
| identity | jeton utilisateur Databricks Apps | Microsoft Entra ID | non applicable | aucune identité créée par la plateforme |
| data | SQL Warehouse | Azure SQL / Fabric | non applicable | contrat DataProvider inchangé |
| documents | ai_parse_document | Azure AI Document Intelligence | NeMo Retriever extraction | via DocumentService |

Ces correspondances sont des orientations d'architecture : les capacités réelles de chaque service et les accords de
sécurité SNCF sont à vérifier avant tout développement.

## 4. Actions de déploiement

1. Commiter les fichiers V0.3 via l'interface Git.
2. Créer la table `provider_profiles` (DDL `database/provider_schema.sql`).
3. Déployer l'App ; vérifier la page Providers.
4. Lever B01, B02, B05 et R2 pour la recette réelle OpenAI, voix et stockage.
