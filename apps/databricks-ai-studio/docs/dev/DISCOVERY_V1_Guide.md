# DISCOVERY V1 — Guide d'utilisation et d'exploitation

## Utilisateurs
* **Accueil / HakimAI** : posez votre question ; HAKIM aiguille (parcours A à I), cite ses sources (tables, documents
  [document, page], enseignements L-...) et indique ce qui est réel ou hypothèse.
* **Transformer** : Transformation Center — connexions, domaines, Skills, validation ; chaque porte part au Centre de décisions.
* **Construire** : Team Builder (3 modes), Agent Builder (Workspace, collections, classes d'écriture), Marketplace
  (agents, Skills, blueprints, Sector Packs), Knowledge Center (collections, recherche citée, évaluation).
* **Piloter** : Cockpit (KPI, tendance, prévision, alertes), Centre de décisions (valider, refuser, variante ; second
  regard pour M3), Action Center (N0 informer, N1 recommander, N2 préparer, N3 exécuter après validation ; N4 en V5).
* **Gouverner** : Apprentissage (bilans prévu / réalisé, enseignements à valider, mémoire), Assessment, Monitoring.

Règles : rien de sensible ne s'exécute sans décision validée ; l'auteur ne valide pas sa propre demande M3 ni son
enseignement ; seuils et prévisions restent « à valider » tant qu'ils ne sont pas validés.

## Exploitation
* App : `databricks-ai-studio` ; vérifier `compute_status` (redémarrer si STOPPED) avant tout déploiement.
* Déploiement : commit via l'interface Git, puis déploiement du commit ; rollback = redéployer le commit précédent.
* Recette : `python tests/recette_v1.py` (0 bloquant attendu) ; harnais hors ligne `python tests/offline_harness.py`.
* Tables V1 (`dataops_dev.ai_studio`) : provider_connections, project_workspaces, decisions, shared_artifacts,
  kc_collections, kc_documents, kc_chunks, kc_evaluations, agent_extensions, marketplace_reuse, actions,
  action_missions, lessons, lesson_reuse — compte de l'App : SELECT + MODIFY.
* Variables : AI_STUDIO_POLICY_MODE (off / audit / enforce), AI_STUDIO_JOB_ALLOWLIST (vide), AI_STUDIO_PARALLEL_TOOLS
  (0), AI_STUDIO_KC_INDEX (désactivé), AI_STUDIO_DEMO_PACK (true), AI_STUDIO_TOOL_K (12), AI_STUDIO_CONTEXT_BUDGET (24000).
