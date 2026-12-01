# DISCOVERY V1 — Dossier de recette et mise en service (lot L11)

Date : 01/12/2026. Périmètre : lots L1 à L10 déployés, L11 (recette globale, performance, OPT-04, guide).
Version recettée : `f6ea4d2` (L10) + modifications L11 (ce lot).

## 1. Critère de sortie V1

**0 bloquant** : tous les parcours de recette verts, harnais hors ligne complet, suite complète sans échec.
Résultat : **atteint** (script `tests/recette_v1.py`, code retour 0).

| Contrôle | Résultat |
| --- | --- |
| Suite complète | 1 086 réussis, 32 ignorés, 0 échec |
| Harnais hors ligne (R10) | 18/18 |
| Parcours A, B, E, G + transverses | tous verts (détail ci-dessous) |
| Tables V1 (14) et droits du compte de l'App | 14/14 présentes, SELECT + MODIFY |

## 2. Recette par parcours

| Parcours | Objet | Tests | Réussis | Échecs |
| --- | --- | --- | --- | --- |
| A | Transformation complète (connexion -> ... -> apprentissage) | test_v1_l5_transformation_center.py, test_v1_l6_team_builder.py, test_v1_l9_action_center.py, test_v1_l10_learning.py | 34 | 0 |
| B | Question / analyse (HAKIM, équipe, réponse citée) | test_v1_l3_system_agents.py, test_v1_l7a_knowledge_center.py, test_v2_runtime_opt.py | 44 | 0 |
| E | Construire un composant (Find Skills -> brouillon -> test -> publication) | test_v1_l8_marketplace.py, test_v1_l6_team_builder.py | 16 | 0 |
| G | Demande hors droits ou refusée (explication, demande d'accès) | test_v1_l4_governance.py, test_v1_l7b_knowledge_security.py, test_v1_l2_workspaces.py | 28 | 0 |
| T | Transverses (design, navigation, OPT-04) | test_v1_l1_design.py, test_v1_l11_recette.py | 11 | 0 |

Un même fichier de tests peut couvrir plusieurs parcours (ex. Team Builder pour A et E) : les totaux par parcours ne
s'additionnent pas.

### Recettes réelles effectuées pendant les lots (tables Databricks, données de test supprimées)
* L9 : décision validée -> mission -> tâche préparée, soumise, validée, exécutée (trace complète) ; flux refusé avant
  validation ; échec réseau tracé après validation.
* L10 : enseignement validé visible dans la mémoire de son Workspace et pas d'un autre ; remontée au domaine (version
  2) ; réutilisation comptée.

### Recette fonctionnelle sur l'App (à signer par l'utilisateur)
| Parcours | Scénario | Attendu |
| --- | --- | --- |
| A | Transformation Center : 4 onglets, portes VR01-VR06 soumises au Centre de décisions | Portes dans l'ordre, aucune auto-validation |
| B | HakimAI : « Top 5 régions par nombre de gares » ; question documentaire | Réponse + visuel ; extraits cités [document, page] |
| E | Agent Builder / Marketplace : réutiliser un Skill, brouillon, test, publication | Publication après test, réutilisation tracée |
| G | Demande sur une table non autorisée | Refus expliqué, demande d'accès ou responsable proposé |
| L9 | Cockpit et Action Center | KPI + tendance + prévision ; action N3 exécutée après validation |
| L10 | Apprentissage | Enseignement validé par un autre valideur, cité par HAKIM (L-...) |

## 3. Performance (OPT-10, mesure réelle V1)

Banc rejouable `backend/runtime/benchmark.py`, 8 scénarios HAKIM, 65 outils, `databricks-claude-sonnet-4-6`,
exécuteurs neutres (aucune donnée lue ni écrite), 1 passage par mode.

| Mode | Durée totale | Jetons |
| --- | --- | --- |
| Référence (optimisations désactivées) | 26,6 s | 278 583 |
| Optimisé V1 (OPT-01, OPT-02) | 25,2 s | 51 048 |

Gains : jetons -81,7 %, schémas d'outils -87,3 %, latence -5,4 %. Non-régression : oui (mêmes réponses, mêmes
outils attendus choisis : 3/8 dans les deux modes — le modèle demande des précisions sur les questions ambiguës).
Limite : un seul passage par mode ; la latence varie d'un appel à l'autre.

## 4. OPT-04 Parallel Execution (P2, conditionnel)

Livré **désactivé** (`AI_STUDIO_PARALLEL_TOOLS=0`). Activé, il n'exécute en parallèle que des lectures (classes L/T)
sans confirmation ni second regard, résultats dans l'ordre d'origine ; toute écriture repasse en séquentiel.
Gain prouvé en test (3 lectures de 0,2 s) ; **aucun gain mesuré en réel** : les scénarios du banc ne produisent qu'un
appel d'outil par tour. Décision proposée (RK11) : rester désactivé, réévaluer en V1.1 avec un banc multi-outils.
Point d'attention : les outils qui lisent l'état Streamlit exigent `thread_wrapper` (contexte Streamlit) avant activation.

## 5. Blocages et réserves (non bloquants pour la sortie V1)

| ID | Objet | Statut |
| --- | --- | --- |
| B01 / B02 / R2 | OpenAI : réseau, secret, accord RSSI | En attente SNCF |
| Power Automate | DNS `*.logic.azure.com` non résolu depuis l'App | Flux validés tracés en échec |
| KC | Index Vector Search (`AI_STUDIO_KC_INDEX`) | Désactivé, recherche plein texte |
| Politiques | Mode audit | Passage en enforce sur décision Data Office |
| Seuils | Tendance Cockpit ±0,5 %, seuils KC, alertes | Propositions à valider |
| App | Arrêts après inactivité (6 constatés) | À investiguer ; redémarrer avant usage |

## 6. Mise en service

1. Commit L11 via l'interface Git, puis déploiement du commit (App redémarrée si arrêtée).
2. Recette fonctionnelle §2 sur l'App, signée.
3. Rollback : redéployer `f6ea4d2` (L10).
