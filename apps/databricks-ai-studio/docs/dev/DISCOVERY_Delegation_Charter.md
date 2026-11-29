# DISCOVERY — Charte de délégation à Genie Code

Statut : PROPOSITION du 29/11/2026, à valider par le Product Owner (l'utilisateur). Tant qu'elle n'est pas validée, la règle actuelle s'applique : validation avant chaque lot.

Documents liés : `docs/dev/DISCOVERY_Integration_Strategy.md` (sessions, isolation, intégration, déploiement), plans xlsx de `docs/audit/` (référentiel unique des lots).

## 1. Objet

Permettre à Genie Code d'enchaîner les lots d'une version sans validation intermédiaire, tant que des règles définies à l'avance sont respectées, et de ne solliciter le Product Owner que pour les décisions qui lui reviennent.

La délégation porte sur l'exécution (code, tests, documentation, suivi). Elle ne transfère ni les arbitrages fonctionnels, ni les commits, ni les déploiements, ni l'acceptation finale d'une version.

## 2. Périmètre de la délégation

| Version | Niveau délégué | Condition |
| --- | --- | --- |
| V0.2 Runtime Optimization | Clôture complète (dév + tests + rapport) | Backlog OPT-01..OPT-18 tel que validé |
| V0.3 Dynamic Provider Framework | Recette technique + rapport + préparation du commit | Code déjà livré, non commité |
| V1 Enterprise Intelligence Platform | Développement lot par lot L0-A..L11 | Plan `DISCOVERY_V1_Development_Plan.xlsx` et décisions validées |
| V2 Enterprise Intelligence Framework | Cadrage seulement (plan, lots, charges, questions) | Développement après validation du cadrage |
| V3 Enterprise Digital Twin | Cadrage seulement | Périmètre non défini par le Product Owner |
| V4 Physical Digital Twin, V5 Synchronisation, V6 NVIDIA | Cadrage actualisé seulement | Étude `DISCOVERY_AI_3D_Simulation_Study.xlsx` v2, questions ouvertes Q3, Q5-Q16 |
| V7 Azure Deployment & SaaS | Cadrage seulement | Contrats seulement ; aucun SDK cloud dans le Core |

Une extension de périmètre (par exemple « GO développement V2 ») fait l'objet d'un avenant daté en section 10.

## 3. Conditions pour enchaîner un lot sans validation

Toutes les conditions suivantes doivent être vraies à la fin du lot :

| ID | Condition | Preuve attendue dans le rapport |
| --- | --- | --- |
| C1 | Suite unitaire complète verte, aucune régression par rapport au lot précédent | Nombre réussis / ignorés avant et après ; tout nouveau test ignoré justifié |
| C2 | Garde-fous d'architecture verts (`tests/test_architecture.py`, sonde sans SDK) | Résultat de la suite + sonde |
| C3 | Tests d'intégration réels verts quand le lot touche une couche 4 Databricks (`DISCOVERY_IT=1`) | Résultat IT |
| C4 | Critères d'acceptation du lot (plan xlsx) tous atteints | Tableau critère -> preuve |
| C5 | Aucun changement de périmètre fonctionnel ni de décision UX/sécurité non déjà validée | Mention explicite « aucune décision ouverte » |
| C6 | Aucune suppression de fichier, de fonctionnalité ou de donnée ; `backend/saas` et `policy_engine` conservés | Liste des fichiers ajoutés / modifiés, aucun supprimé |
| C7 | Aucun nouveau service Databricks, endpoint, secret, job ou provider externe hors décisions validées | Mention explicite |
| C8 | Aucune écriture sur des données réelles hors schéma de test, sauf écriture prévue par le lot et réversible | Tables touchées + compteurs avant/après |
| C9 | Écart de charge du lot <= 30 % par rapport à l'estimation du plan | Estimé / réel |
| C10 | Core EIA indépendant : aucun import SDK Databricks/cloud hors couche 4 | Garde-fou AST |

## 4. Conditions d'arrêt (sollicitation obligatoire)

Genie Code s'arrête, décrit la situation et attend une réponse dans les cas suivants :

| ID | Déclencheur | Ce que Genie Code fournit |
| --- | --- | --- |
| A1 | Une des conditions C1-C10 est fausse et non corrigée après 2 tentatives | Diagnostic, options, recommandation |
| A2 | Arbitrage fonctionnel, UX, sécurité, coût ou question ouverte du plan | Question fermée avec options et impact |
| A3 | Besoin d'un commit / push (interface Git, par le Product Owner) | Diff, liste des fichiers, tests, aperçu du commit, rollback |
| A4 | Besoin d'un déploiement de l'App (session S0 uniquement) | Sauvegarde, commits intégrés, tests, procédure de rollback |
| A5 | Recette dans l'interface de l'App | Scénarios de recette pas à pas |
| A6 | Fin de version | Rapport consolidé + demande d'acceptation |
| A7 | Action destructive ou irréversible envisagée (DROP, DELETE, TRUNCATE, suppression de fichier, changement de droits) | Justification + demande d'accord explicite |
| A8 | Conflit avec une autre session sur un fichier partagé | Fichiers, versions, proposition de fusion |
| A9 | Incohérence entre plan xlsx et état réel du dépôt | Constat + proposition de mise à jour du plan |

## 5. Interdits permanents

Même sous délégation, Genie Code ne fait jamais :

* de commit, push, merge ou tag (non disponible et réservé au Product Owner) ;
* de déploiement concurrent ni depuis une autre session que S0 ;
* de suppression de code, de données ou de fonctionnalités sans accord explicite ;
* d'ajout de provider externe, de SDK cloud dans le Core, de nouveau service Databricks hors décisions validées ;
* de modification des fichiers dont il n'est pas propriétaire (stratégie d'intégration, section 3) ;
* de manipulation ou d'affichage de secrets ; de changement d'habilitations ;
* de seuil, règle ou décision métier présentée comme validée sans validation.

## 6. Décisions prises par Genie Code sous délégation

Genie Code peut trancher seul les choix techniques réversibles internes à un lot (nommage interne, découpage de modules, structure des tests, ordre des tâches dans le lot). Chaque choix est inscrit au journal de décisions :

| Champ | Contenu |
| --- | --- |
| ID | DD-<version>-<n> |
| Lot | ex. L1 |
| Décision | description courte |
| Alternatives écartées | 1 ligne |
| Réversibilité | coût estimé du retour arrière |
| Contestable jusqu'au | fin de la version |

Le journal est tenu dans `docs/dev/DISCOVERY_Decision_Log.md` et repris dans le rapport de version. Le Product Owner peut annuler une décision ; Genie Code applique alors le retour arrière.

## 7. Rapports

* Fin de lot : ligne de suivi dans le plan xlsx (statut, estimé / réel, tests, écarts) + court rapport dans `docs/dev/` ; pas de sollicitation si C1-C10 sont vrais.
* Fin de version : rapport consolidé (lots, preuves C1-C10, journal de décisions, risques, diff, aperçu du commit, rollback, scénarios de recette UI) puis arrêt A6.
* À tout moment, le Product Owner peut demander « état » : Genie Code répond avec le lot en cours, le dernier résultat de tests et les arrêts en attente.

## 8. Points de contrôle obligatoires (non délégables)

| Point | Responsable | Moment |
| --- | --- | --- |
| Validation du cadrage V2, V3, V4-V6, V7 | Product Owner | Avant tout développement de la version |
| Commit / push / tag | Product Owner | A3, au minimum en fin de version |
| Déploiement | Session S0 après accord | A4 |
| Recette UI | Product Owner | A5, en fin de version |
| Acceptation de version | Product Owner | A6 |

## 9. Suspension et révocation

* Le Product Owner peut suspendre la délégation à tout moment par « STOP » : Genie Code termine l'opération atomique en cours, ne lance rien d'autre et fait un état.
* La délégation est suspendue automatiquement après 2 arrêts A1 consécutifs sur une même version, ou si une régression est découverte après coup sur un lot déjà enchaîné.
* Reprise par « REPRISE » ou par un nouvel avenant.

## 10. Validation et avenants

| Date | Version de la charte | Périmètre délégué | Seuils modifiés | Validé par |
| --- | --- | --- | --- | --- |
| 29/11/2026 | 1.0 (proposition) | Section 2 | — | à valider |

Formule de validation proposée : « Charte de délégation 1.0 validée, GO global selon section 2. »
