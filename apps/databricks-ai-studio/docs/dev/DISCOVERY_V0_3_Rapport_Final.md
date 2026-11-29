# DISCOVERY V0.3 — Rapport final de développement et de recette (29/11/2026)

## Synthèse
* Tests : 935 réussis, 0 échec, 31 ignorés (tests d'intégration réels). Harnais hors ligne : 18/18 étapes ok (V0.1 : 12 ok, 5 erreur, 1 partiel).
* Python 3.11 : aucun problème sur 241 fichiers. Aucun module n'importe un SDK externe au niveau module.
* Databricks reste le fournisseur par défaut ; OpenAI, Storage et Power Automate sont prêts, activables après recette réelle.

## Travaux de finalisation
* Harnais : traduction mémoire de current_timestamp(), current_date(), CAST AS STRING et du MERGE mono-ligne ; chef d'équipe ajouté au jeu de test. Le MERGE depuis une table reste refusé (test R10).
* Reprises bornées (backend/providers/retry.py) : OpenAI rejoue 429 (Retry-After), délais, 5xx, hôte injoignable ; jamais 401/403/4xx. Power Automate : reprises sur lectures uniquement (aucun double envoi).
* Modèles : resolve_agent_model (agent, sinon « inherit » vers équipe team:<id>, Workspace, global) et AgentRuntime.model_resolver.
* RAG : backend/services/rag.py, réponse sourcée [n], aucun appel modèle sans passage pertinent.
* Vector Search : colonnes configurables (défaut corrigé pendant la recette réelle : les index existants n'ont pas id/text/metadata).
* flux.py et flow_tools n'appellent pas HTTP (canal table lu par Power Automate) : la passerelle reste le seul point HTTP.

## Recette réelle (compute serverless, identité utilisateur)
| Contrôle | Résultat | ms | Détail |
| --- | --- | --- | --- |
| embedding databricks-qwen3-embedding-0-6b | OK | 493 | (2, 1024) |
| embedding databricks-gte-large-en | OK | 415 | 1024 |
| index corisk_chunks_index (description) | OK | 0 | type=VectorIndexType.DELTA_SYNC, primary_key=chunk_id |
| vector search requête hybride (corisk_chunks_index) | OK | 275 | [('9da5b137c3553628b1274f466a1c3f6370d96efc3859f79b1bcf3d23cd642038', 'projet_demo_001_fic |
| volumes du schéma ai_studio | OK | 0 | [] |
| storage hors périmètre refusé | KO | 0 | DataPermissionError: Chemin hors du périmètre autorisé : /Volumes/autre_catalogue/x/y |
| réseau compute -> api.openai.com:443 | KO | 1 | gaierror: [Errno -3] Temporary failure in name resolution |
| réseau compute -> prod-00.westeurope.logic.azure.com:443 | KO | 0 | gaierror: [Errno -3] Temporary failure in name resolution |
| réseau compute -> login.microsoftonline.com:443 | OK | 42 | connexion TCP établie |
| vector search texte seul (embedding géré) | OK | 256 | 3 |
| RAG réel (gte-large-en + Vector Search + Claude Sonnet 4.6) | OK | 4953 | {'cite': [2, 3], 'n_sources': 3, 'extrait': "## Principaux risques identifiés dans le proj |
| data databricks (SqlClient, 2 792 gares attendues) | OK | 1349 | [{'n': '2792'}] |
| identity databricks (current_user) | OK | 712 | commun.ad.sncf.fr |
| table provider_profiles présente | OK | 37 | False |

Le refus « hors périmètre » est le résultat attendu. Les échecs DNS vers api.openai.com et logic.azure.com sont mesurés depuis le compute, pas depuis l'App.

## Déploiement (soumis à validation)
1. Commit consolidé V0.3 via l'interface Git (fichiers listés dans DISCOVERY_V0_3_Validation.xlsx).
2. Exécuter database/provider_schema.sql (table dataops_dev.ai_studio.provider_profiles, absente au 29/11).
3. Ressources App : ajouter le scope files (B05) ; plus tard, la ressource secret openai-key puis décommenter OPENAI_API_KEY.
4. Déployer ; contrôler la page Administration > Providers (inventaire, santé, métriques) et faire les captures.
5. Rollback : redéployer le commit a89bcaa ; la table provider_profiles peut rester (non lue par V0.1).

## Après ouverture des accès
Scénarios RR-01 à RR-08 (Network_Requirements.xlsx), sans développement métier : activer AI_STUDIO_OPENAI_ENABLED, recetter, puis ajouter (llm, openai) dans factory._VALIDATED par commit.

## Non réalisé
* Captures d'écran : impossibles avant déploiement (Streamlit absent du compute, aucun navigateur).
* Développement Azure et NVIDIA : conception seulement (V1).
