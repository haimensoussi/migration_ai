# DISCOVERY — Bilan fonctionnel de l'existant et plan de nettoyage

Date : 10/12/2026. Périmètre : `apps/databricks-ai-studio` (branche `main`).
Statut : constat uniquement. Aucun fichier, aucune table et aucun agent n'a été supprimé.

Sources du constat : registre de couverture `react_poc/api/coverage_registry.py`, `app.yaml`, analyse des imports du
code, logs de déploiement de l'App, tables `dataops_dev.ai_studio.*` (lecture seule), suite de tests.

## 1. État de référence

| Élément | État constaté |
| --- | --- |
| App Databricks | `databricks-ai-studio`, RUNNING, déployée depuis Git `main` (commit `7cc9a25`) |
| Interface servie | React (frontend précompilé, empreinte `d27f639b`) + API FastAPI (`react_poc.launch`) |
| Streamlit | n'est plus servi (`app.yaml` : « Streamlit n'est plus servi ») |
| Tests | 1270 réussis, 32 ignorés après le retrait de Streamlit (11/12) ; 1355 réussis avant |
| Couverture fonctionnelle | 132 fonctionnalités : 102 livrées (M), 7 partielles (P), 23 absentes (X) ; 77,3 % strict, 79,9 % pondéré |

## 2. Bilan fonctionnel par espace

Comptes issus du registre de couverture (total, livrées, partielles, absentes).

| Espace | Total | Livrées | Partielles | Absentes | Constat |
| --- | --- | --- | --- | --- | --- |
| Accueil et paramètres | 4 | 3 | 0 | 1 | initialisation des tables (admin) absente |
| HAKIM | 14 | 11 | 1 | 2 | cartes partielles ; mentions @agent et voix absentes |
| Factory | 10 | 6 | 1 | 3 | découverte avec droits utilisateur, démos et services absents |
| Workspace | 12 | 12 | 0 | 0 | complet |
| RUN | 22 | 22 | 0 | 0 | complet |
| Transformation et Skills | 18 | 18 | 0 | 0 | complet |
| Agent Mesh | 3 | 0 | 1 | 2 | annuaire et recherche par capacité absents ; carte partielle |
| Maker Studio | 18 | 11 | 1 | 6 | persona, fiche produit, flux et Power Automate absents |
| Team Builder et Équipes | 14 | 7 | 3 | 4 | modèles, garde-fous, agents système absents |
| Knowledge Center | 7 | 7 | 0 | 0 | complet (Lot 4) |
| Marketplace | 2 | 2 | 0 | 0 | complet |
| Gouvernance | 8 | 3 | 0 | 5 | santé, profils, consommation, audit d'identité absents |

Reste à faire par lot : lot 5 (4 fonctionnalités), lot 6 (10), lot 7 (8), lot 8 (6), lot 9 (2).

### EIA Factory — AI Workforce (hors registre de couverture)

| Livraison | Contenu | État |
| --- | --- | --- |
| L01 | WorkforceSpec 1.0 (contrat central, versions, provenance) | livré, déployé |
| L02 | Business Skills dynamiques, registre des livrables, routage minimal | livré, déployé |
| L03 | Simulation what-if, Workforce Assessment (14 dimensions), exécuteur | livré, déployé |
| HAKIM | outils `workforce_routage`, `workforce_executer`, `workforce_evaluation` | déployé ; 2 corrections non commitées (§ 6) |
| L04 | page React AI Workforce (4 onglets) | déployée, jamais essayée dans un navigateur |
| Validation des Skills | valider / retirer, registre, traçabilité | déployée |

Constat sur le seul plan réel déployé (`tp_c54dea641753`, « MVP Sales Analytics ») :

* La WorkforceSpec, le routage, les Skills et l'évaluation fonctionnent sur ses données (lecture seule).
* La WorkforceSpec est désormais enregistrée dans une colonne dédiée, utilisable sur un plan validé ou déployé (option A, § 6, non déployée).
* Ses 7 agents déployés sont en brouillon : aucune exécution réelle par HAKIM n'est possible tant qu'un administrateur ne les publie pas.

## 3. Inventaire du code

| Dossier | Fichiers | Lignes | Rôle | En service |
| --- | --- | --- | --- | --- |
| `backend/` | 161 | 24 418 | Core métier (EIA, Factory, Knowledge, Providers, Runtime, SaaS) | oui |
| `tools/` | 35 | 4 129 | outils des agents et de HAKIM | oui |
| `react_poc/api/` | 13 | 4 023 | API FastAPI | oui |
| `react_poc/web/src/` | 40 | 6 001 | frontend React | oui |
| `ui/` | 32 | 4 494 | composants Streamlit | non (3 modules encore importés par l'API) |
| `views/` | 34 | 4 819 | pages Streamlit | non |
| `app.py`, `poc_app.py` | 2 | — | points d'entrée Streamlit | non |
| `database/` | 15 | 1 039 | schémas SQL | oui |
| `tests/` | 121 | 19 380 | tests | oui (24 fichiers testent encore Streamlit) |

## 4. Candidats au nettoyage

Aucun de ces éléments n'est à supprimer sans vérification : la colonne « Prérequis » dit ce qu'il faut faire avant.

### 4.1 Interface Streamlit héritée (gain : environ 9 300 lignes)

| Élément | Constat | Prérequis |
| --- | --- | --- |
| `app.py`, `poc_app.py` | points d'entrée Streamlit, plus servis | aucun |
| `views/` (34 fichiers) | pages Streamlit, aucune importation par l'API | aucun |
| `ui/` (32 fichiers) | composants Streamlit | déplacer d'abord les 3 modules utilisés par l'API |
| `ui/discovery_icons.py` | utilisé par `hakim_service.py`, `host.py`, `migration_routes.py` | déplacer vers `react_poc/api/` ou `backend/` |
| `ui/denf_pages.py` | utilisé par `main.py` (`ACTIONS`, `search_hits`) | déplacer |
| `ui/denf_mesh.py` | utilisé par `main.py` (`NODE_PAGES`, `payload`) ; importe Streamlit | déplacer en retirant la dépendance Streamlit |
| 24 fichiers de tests | testent `ui/` ou `views/` | supprimer avec le code testé, garder ceux des 3 modules déplacés |
| `streamlit` dans `requirements.txt` | à vérifier après le retrait | retirer seulement si plus aucun import |

### 4.2 Modules du Core utilisés seulement par Streamlit

Vérification du 11/12 (correction de la première analyse) :

* `backend/design_tokens.py` : utilisé seulement par `ui/`, mis à la corbeille.
* `backend/factory/portal_model.py`, `backend/org_chart.py`, `backend/marketplace.py`, `backend/personas.py` :
  utilisés par l'API React ou par le Core, conservés.
* `backend/packs/demo_pack.py` : pack de démonstration optionnel, conservé.

### 4.3 Modules sans référence statique (à vérifier, pas à supprimer d'office)

L'analyse ne voit pas les références dynamiques (outils déclarés par chaîne `module:fonction`, imports à la demande).
Les outils `tools/hakim_*` sont par exemple déclarés ainsi dans `backend/hakim.py` : ils sont bien utilisés.

| Module | Hypothèse |
| --- | --- |
| `backend/packs/demo_skills.py` | optionnel par conception (SK01-SK09), non enregistré par défaut : à garder |
| `backend/providers/jobs.py`, `backend/services/rag.py`, `backend/factory/skills.py` | à vérifier |
| `backend/eia/staff_seed.py`, `backend/runtime/benchmark.py` | outils de données ou de mesure : à vérifier |
| `backend/hakim_guard.py`, `backend/voice.py` | à vérifier (voix : fonctionnalité F17 absente) |
| `backend/saas/agent_studio.py`, `setup_checks.py`, `tenant_service.py` | à vérifier |
| `tools/knowledge_tools.py`, `learning_tools.py`, `system_agent_tools.py`, `testing.py` | probablement référencés par chaîne : à vérifier |

### 4.4 Documentation

| Élément | Constat | Proposition |
| --- | --- | --- |
| `docs/audit/` | 33 classeurs, avec des versions successives (`v1`, `v2`, `Final`, `rev2`, `rev3`) | garder la dernière version de chaque document, archiver les autres |
| `COMMIT_MIGRATION_REACT.md` (racine) | fiche de préparation d'un commit déjà fait | mis à la corbeille le 11/12 |
| `DISCOVERY_EIA_Factory_AI_Workforce_Plan.xlsx`, `docs/maquette/DISCOVERY_EIA_Factory_Workforce.svg` | non suivis par Git | décider : commiter ou supprimer |

### 4.5 Données (tables `dataops_dev.ai_studio`, lecture seule)

| Élément | Constat | Proposition |
| --- | --- | --- |
| Plans du Transformation Center | 9 plans, dont 3 de recette (« Recette lot A », « lot A v2 », « lot B1 ») et 2 plans proches sans découverte (« Transformation IA - Analyse de fréquence », « analyse fréquences ») | archiver les plans de recette et les doublons, par décision du propriétaire |
| Plan « COPLAN » | architecture en brouillon, vide | retirer l'architecture ou la compléter |
| Agents du plan « MVP Sales Analytics » | 7 agents en brouillon depuis le 27/11 | publier (administrateur) ou archiver |

Toute suppression de données demande une décision explicite et une sauvegarde préalable.

## 5. Plan de nettoyage proposé

| Étape | Action | Vérification |
| --- | --- | --- |
| 1 | Commiter ou abandonner le travail en cours (§ 6) | fait : option A commitée et déployée (`725c3e9`) |
| 2 | Déplacer `discovery_icons`, `denf_pages`, `denf_mesh` hors de `ui/`, sans Streamlit | fait : `react_poc/api/shell_model.py`, API sans import `ui.` |
| 3 | Supprimer `app.py`, `poc_app.py`, `views/`, `ui/` et les modules du § 4.2 | fait le 11/12 (corbeille, restaurable) ; aucun import restant |
| 4 | Supprimer les tests Streamlit devenus sans objet | fait : 8 fichiers retirés, tests de câblage Streamlit retirés ; 1270 réussis, 32 ignorés |
| 5 | Vérifier un par un les modules du § 4.3 | référence trouvée ou suppression justifiée |
| 6 | Archiver la documentation obsolète (§ 4.4) | un seul document courant par sujet |
| 7 | Nettoyer les données de recette (§ 4.5), sur décision du propriétaire | sauvegarde faite, décompte avant et après |
| 8 | Recompiler `dist` si le frontend change, puis redéployer | `check-dist` à jour, App RUNNING |

## 6. Travail en cours (au 10/12, option A commitée et déployée depuis)

| Fichier | Modification | État |
| --- | --- | --- |
| `tools/hakim_workforce_tools.py` | HAKIM n'exécute que des agents publiés ; chef d'équipe correctement relié | testé (1353 réussis) |
| `tests/test_hakim_workforce.py` | 2 tests ajoutés | testé |
| `backend/eia/store.py`, `database/eia_schema.sql`, `react_poc/api/transformation_routes.py` | option A : colonne `workforce` dédiée à la WorkforceSpec | terminé ; colonne ajoutée à la table réelle le 10/12 |
| `tests/test_l04_workforce_api.py` | 2 tests : plan déployé pilotable, conception EIA figée | testé |

La colonne `workforce` existe désormais dans `dataops_dev.ai_studio.eia_architectures` (vide pour les 7
architectures) : l'option A peut être déployée. Suite après l'option A : 1355 réussis, 37 ignorés.
