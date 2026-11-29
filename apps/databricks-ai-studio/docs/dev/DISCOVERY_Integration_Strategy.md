# DISCOVERY — Stratégie de développement parallèle, d'intégration et de déploiement

Statut : proposition du 29/11/2026. Aucune opération Git ni aucun déploiement n'a été réalisé.

## 1. Constats (vérifiés le 29/11/2026)

| Constat | Preuve |
| --- | --- |
| Toutes les sessions travaillent dans le même dossier Git | `/Users/phsi10251@commun.ad.sncf.fr/migration_ai`, branche `main`, HEAD `cee4b2d` |
| Aucune isolation par session | R10 écrit par une autre session (08:28-08:33 UTC) dans le dossier où cette session écrit |
| Rien n'est commité depuis le 27/11 | HEAD et déploiement actif = `cee4b2d` ; 114 fichiers modifiés depuis (hors docs) |
| La CLI Git est désactivée dans le dossier | `git_cli_enabled: false` |
| Aucune API ne permet de commiter | API Repos : clonage, changement de branche, suppression uniquement |
| GitHub est injoignable depuis le compute | « Could not resolve host: github.com » |
| L'App se déploie depuis Git, pas depuis le dossier | `git_source` : `main`, `apps/databricks-ai-studio`, mode SNAPSHOT, sans déploiement automatique |
| Un second clone existe | `horizon_sources/github.com/haimensoussi__migration_ai`, HEAD `2eae14f`, contenu plus ancien, créé le 29/11 à 08:38 (origine à confirmer) ; à ne pas utiliser pour DISCOVERY |

Conséquences :
* un commit depuis `migration_ai` embarque les travaux de toutes les sessions présents dans le dossier ;
* deux sessions qui modifient le même fichier s'écrasent : la dernière écriture gagne, sans avertissement ;
* un déploiement déploie le dernier `main` poussé, quelle que soit la session qui l'a poussé ;
* tant que rien n'est poussé, l'App reste sur `cee4b2d` : les travaux du dossier ne peuvent pas être écrasés par un déploiement, mais ils ne sont sauvegardés nulle part ailleurs.

Sauvegarde réalisée : `/Users/phsi10251@commun.ad.sncf.fr/discovery_backups/databricks-ai-studio_2026-11-29_0905_avant_cloture_V0_1.zip.bak` (279 fichiers + manifeste SHA-256).

## 2. Sessions

| Session | Périmètre | Dossier Git | Branche |
| --- | --- | --- | --- |
| S0 Intégration (cette session) | R11, consolidation, tests, déploiements, plan de pilotage | `migration_ai` (référence) | `main` |
| S1 Runtime | Fin de R10, puis L0-B (OPT-01, 02, 07, 08, 10, 18) | `discovery_dev/runtime` | `feature/runtime-v02` |
| S2 RAG | Knowledge Center L7a puis L7b | `discovery_dev/rag` | `feature/rag-kc` |
| S3 Socle V1 | L1, puis L2, L3, L4, L5, L6 (piste A) | `discovery_dev/v1-ui` | `feature/v1-l1-design`, puis une branche par lot |

Quatre sessions au maximum. Les lots L8 à L10 dépendent de L2 et L4 et ne sont pas indépendants aujourd'hui. Au-delà de 4 sessions, les conflits sur les fichiers partagés et la charge de validation (environ 95 h) augmentent plus vite que le gain.

Ordre de lancement :
1. S1 termine R10 dans `migration_ai` ; S0 termine R11. Aucune autre session n'écrit dans `migration_ai`.
2. Consolidation V0.1 (section 4), commit et push par l'utilisateur, tag `v0.1`.
3. Création des trois dossiers Git depuis `main` (tag `v0.1`) et de leurs branches.
4. Lancement simultané de S1 (L0-B), S2 (L7a) et S3 (L1).

## 3. Règles d'isolation

* Une session n'écrit que dans son dossier Git. `migration_ai` est réservé à S0 après la clôture de V0.1.
* Propriété des fichiers partagés :

| Fichier | Propriétaire | Règle pour les autres sessions |
| --- | --- | --- |
| `backend/providers/factory.py`, `backend/config.py` | S1 | S2 ajoute ses fournisseurs dans de nouveaux modules et les enregistre par `register()` |
| `backend/tool_registry.py`, `backend/agent_runtime.py` | S1 | Modifications demandées à S1 |
| `tools/catalog.py` | S1 | S2 ajoute ses outils dans `tools/knowledge_tools.py` et un seul bloc d'enregistrement |
| `app.py`, `ui/theme.py`, `ui/layout.py`, `.streamlit/config.toml` | S3 | Aucune modification |
| `ui/state.py` | S3 | S1 et S2 passent par S0 |
| `views/hakim.py`, `ui/chat_panel.py` | S3 (L1) puis S2 (L7b) | Séquentiel : S2 après intégration de L1 |
| `backend/hakim.py` | S1 (OPT-01, 02) | S2 et S3 après intégration de L0-B |
| `backend/knowledge/`, `backend/providers/document*.py`, `embedding*.py`, `vector*.py` | S2 | Aucune modification |
| `docs/audit/DISCOVERY_V1_Development_Plan.xlsx` | S0 | Les sessions transmettent leur avancement |

## 4. Intégration (S0 uniquement)

Cycle pour chaque lot validé :
1. La session déclare son lot terminé (tests verts, rapport).
2. L'utilisateur commite et pousse la branche depuis son dossier (interface Git du dossier).
3. S0 met à jour `main` dans `migration_ai`, fusionne la branche (pull request GitHub ou fusion dans l'interface Git) et signale les conflits.
4. S0 vérifie l'absence de perte de code : manifeste SHA-256 avant et après fusion, aucun fichier supprimé sans justification.
5. S0 exécute sur une copie isolée : suite complète, garde-fous d'architecture, harnais hors ligne, intégration réelle (`DISCOVERY_IT=1`), scénarios de non-régression.
6. S0 présente les modifications, les résultats et la procédure de rollback, puis attend la validation.
7. Après validation : push de `main`, tag `vX.Y`, déploiement unique.
8. Les autres sessions récupèrent `main` dans leur branche (Pull) avant de poursuivre.

Synchronisation : au moins après chaque intégration, et avant toute modification d'un fichier partagé.

## 5. Déploiement

* Seule S0 déploie. Aucune autre session ne déploie l'App `databricks-ai-studio`.
* Déploiement par tag (`git_source.tag`) : la version déployée est identifiée et reproductible.
* Avant chaque déploiement : sauvegarde du dossier, liste des commits intégrés, résultats de tests, accord explicite.
* Rollback : redéployer le tag ou le commit précédent (aujourd'hui `cee4b2d`, déploiement `01f1ea9ed68011519cb7cd8cce007f23`).
* Le déploiement automatique sur push reste désactivé.

Limite : toutes les sessions s'exécutent avec votre identité, qui a le droit de déployer. L'interdiction des déploiements concurrents repose donc sur cette règle et sur les consignes données à chaque session, pas sur un blocage technique.

## 6. Consigne à donner à chaque session

> Tu travailles uniquement dans le dossier `<dossier>` sur la branche `<branche>`. Tu ne modifies pas les fichiers dont tu n'es pas propriétaire (docs/dev/DISCOVERY_Integration_Strategy.md, section 3). Tu ne commites pas, tu ne fusionnes pas et tu ne déploies pas : tu signales la fin du lot, la session d'intégration s'en charge.
