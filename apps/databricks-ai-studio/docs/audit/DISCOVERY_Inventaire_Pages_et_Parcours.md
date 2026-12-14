# DISCOVERY — Inventaire des pages et parcours utilisateurs

Version : 13/12/2026. App `databricks-ai-studio`, déploiement `01f1f68e573f12ee918ac9dd32f1e314` (commit `4ce525f`).

Sources (code réel, lu le 13/12) : `react_poc/web/src/App.tsx` (routes), `react_poc/api/navigation.py` (menu principal `menu()`,
menu complet `MENU`, `ADMIN_ENTRIES`, `PAGE_ROUTES`), `backend/factory/workspace_dimensions.py` (modules BUILD / WORK / MANAGE / GROW),
`react_poc/web/src/pages/*.tsx` (titres, onglets, appels `api.*`), registre `react_poc/api/coverage_registry.py` (131 M / 1 P / 0 X sur 132).

Légende : **[Vérifié]** = lu dans le code ou observé en recette ; **[Proposition]** = avis, non validé.
Écritures : *L* = lecture seule ; *B* = brouillon ou demande (aucun effet en production) ; *V* = écriture après validation humaine ; *A* = réservé administrateur.

> Limite : une autre session de développement avait, au moment de la rédaction, des modifications non commitées
> (`AiFactory.tsx`, `AiWorkforce.tsx`, `TeamPages.tsx`, `PartialPanels.tsx`, `WorkspaceHome.tsx`, `MakerPages.tsx`,
> `WorkspaceFactory.tsx`, `workspace_dimensions.py`). Les titres et sections de ces pages peuvent différer légèrement de la version déployée.

---

## 1. Profils d'utilisateurs [Vérifié]

| Profil | Reconnu par | Peut |
| --- | --- | --- |
| Utilisateur métier | Identité Databricks transmise à l'App ; droits Unity Catalog personnels | Consulter, interroger HAKIM et les agents publiés, lire ses données |
| Propriétaire (Workspace, agent, outil, équipe) | Champ `owner` | Créer et modifier en brouillon, tester, demander la publication |
| Décideur | Traite une décision du Decision Center | Valider ou refuser les actions N3 |
| Administrateur équipes / outils | `AI_STUDIO_TEAM_ADMINS`, `AI_STUDIO_TOOL_ADMINS` | Publier équipes et outils d'écriture, menu Administration |
| Service principal de l'App | `app_client()` | Métadonnées de l'App (`dataops_dev.ai_studio`) ; jamais les données métier à la place de l'utilisateur |

---

## 2. Menu principal [Vérifié]

`navigation.menu()` : 8 entrées. Le menu complet historique (`MENU`, 6 groupes, 36 entrées) est conservé : ses routes restent actives
(atteintes depuis les modules d'un Workspace, HAKIM, l'AI Factory ou un lien direct).

| # | Entrée | Route | Rôle |
| --- | --- | --- | --- |
| 1 | Accueil | `/` | Synthèse RUN / TRANSFORM / GROW, couverture V1.1 |
| 2 | HAKIM AI | `/hakim` | Copilote : répond, ouvre des pages, lance des outils, relaie vers un agent (`@`) |
| 3 | Chat | `/chat` | Conversation directe avec un agent, mentions `@agent` / `@équipe` |
| 4 | Nouveau Workspace | `/workspaces/new` | Création guidée d'un Workspace |
| 5 | AI Factory | `/ai-factory` | AI Employee Builder, AI Workforce Builder, test, publication, pilotage |
| 6 | Mes Workspaces | `/workspaces/{id}` | Un lien par Workspace non archivé ; onglets BUILD / WORK / MANAGE / GROW |
| 7 | Enterprise Cockpit | `/run/cockpit` | Pilotage transverse |
| 8 | Administration | 9 sous-entrées | Validations Factory, Validation des publications, Politiques, Capacités, Monitoring, Providers et connexions, Catalogues AI Employees / AI Teams, AI Tools Center |

---

## 3. Inventaire des pages (40 routes + redirection `/cockpit` + page 404) [Vérifié]

Accès : **M** = menu principal ; **Ad** = menu Administration ; **WS** = module d'un Workspace ; **H** = masquée du menu, route active.

### 3.1 Accueil, conversation, Workspaces

| # | Route | Page (fichier) | Accès | Contenu principal | API principales | Écritures |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `/` | Accueil (`EnterpriseHome.tsx`) | M | RUN performance globale, décisions prioritaires, actions en cours, Workspaces actifs, GROW, couverture V1.1 | `/api/home`, `/api/coverage` | L |
| 2 | `/hakim` | HAKIM AI (`HakimPage.tsx`, `HakimChat.tsx`) | M | Conversation, historique, visuels (SmartArt, graphiques, carte), mentions `@`, voix (désactivée) | `/api/hakim/*`, `/api/mentions` | L (outils d'écriture = demandes) |
| 3 | `/chat` | Chat (`ChatPage.tsx`) | M | Choix d'un agent, conversation, mentions `@` | `/api/maker/agents/{id}/chat`, `/api/mentions` | L |
| 4 | `/ai-factory` | AI Factory (`AiFactory.tsx`) | M | EIA Factory de vos Workspaces, AI Workforce par plan (historique) | `/api/transformation/plans` | L |
| 5 | `/workspaces/new` | Nouveau Workspace (`WorkspaceCreate.tsx`) | M | 1 Identité, 2 Connexion, 3 Domaine de données (catalogues → schémas → tables), 4 Création (validation humaine) | `/api/workspace-factory/connexions`, `/api/tc/catalogs/*`, `/api/workspaces`, `/api/proposals/{id}/decision` | V |
| 6 | `/workspaces/:id` | Workspace (`WorkspaceHome.tsx`) | M | 4 onglets BUILD / WORK / MANAGE / GROW, 27 modules (§ 4) | `/api/workspaces/{id}/*` | B / V selon module |
| 7 | `/workspaces/:id/portal` | Portail du Workspace (`WorkspacePortal.tsx`) | WS | Organisation des agents (AG10), objectifs, alertes, KPI du Workspace | `/api/workspaces/{id}/portal` | L |

### 3.2 RUN — piloter l'entreprise

| # | Route | Page | Accès | Contenu principal | API principales | Écritures |
| --- | --- | --- | --- | --- | --- | --- |
| 8 | `/run/cockpit` | Enterprise Cockpit (`EnterpriseCockpit.tsx`) | M | KPI transverses, Workspaces, alertes | `/api/enterprise-cockpit` | L |
| 9 | `/run/domain-cockpit` | Cockpit de domaine (`DomainCockpit.tsx`) | H | Indicateurs d'un domaine (équipe, horizon), cache 5 min | `/api/eia/cockpit` | L |
| 10 | `/run/business-cockpits` | Business Cockpits (`RunPages.tsx`) | H / WS | Cockpits par Workspace | `/api/business-cockpits` | L |
| 11 | `/run/decisions` | Decision Center (`RunPages.tsx`, `RunLot2.tsx`) | WS (MANAGE04) | Décisions à traiter, historique, décisions de politique, traitement par lot | `/api/decisions`, `decisions-batch`, `decisions-policy` | V |
| 12 | `/run/actions` | Action Center (`RunPages.tsx`, `RunLot2.tsx`) | WS (WORK07) | Préparer, valider, exécuter, vérifier ; classes d'écriture ; nouvelle action | `/api/actions`, `actions-form`, `write-classes` | V (N3 seulement ; N4 fermé, N5 désactivé) |
| 13 | `/run/learning` | Suivi et apprentissage (`RunPages.tsx`) | H | Enseignements proposés / validés / réutilisés, mémoire, bilans | `/api/learning`, `learning-bilans`, `learning-propose` | B |
| 14 | `/run/business-portal` | Business Portal (`RunPages.tsx`) | H | Portail métier des Workspaces | `/api/business-cockpits` | L |
| 15 | `/run/missions` | Missions et prédictions (`OpsPages.tsx`) | WS (WORK03) | Missions, cycles, recommandations, nouvelle mission | `/api/eia/missions`, `/api/eia/cycle` | B |
| 16 | `/run/alertes` | Alertes intelligentes (`OpsPages.tsx`) | H | Alertes, canal d'envoi | `/api/eia/alerts` | B |

### 3.3 TRANSFORM — transformer l'entreprise

| # | Route | Page | Accès | Contenu principal | API principales | Écritures |
| --- | --- | --- | --- | --- | --- | --- |
| 17 | `/transform/factory` | Factory Portal (`FactoryPortal.tsx`) | H | Synthèse entreprise, services Factory, démonstrations, découverte | `/api/factory/*` | B / A |
| 18 | `/transform/plans` | Transformation Center (`PlatformPages.tsx`) | H | Liste des plans, nouveau plan | `/api/transformation/plans`, `/api/tc/plans` | B |
| 19 | `/transform/plans/:id` | Plan de transformation (`TransformationPlan.tsx`) | WS (BUILD01) | Cadrage, AS IS, informations métier, découverte des données, opportunités IA, Data Mesh Architecture, Skills | `/api/tc/plans/{id}/*`, `/api/tc/catalogs`, `/api/tc/skills` | B (portes de validation) |
| 20 | `/transform/plans/:id/workforce` | AI Workforce du plan (`AiWorkforce.tsx`) | WS (WORK01/02, MANAGE02/03) | Objectifs, organigramme, missions et livrables, couverture RUN/TRANSFORM/GROW, simulation, autopilot | `/api/tc/plans/{id}/*`, `/api/tc/workforce/simulate`, `/api/tc/autopilot/tick` | B / V (objectif validé requis) |
| 21 | `/transform/mesh` | Agent Mesh (`PlatformPages.tsx`, `PartialPanels.tsx`) | H | Workspaces et leur mesh, **carte du mesh**, annuaire domaine → équipes → agents, recherche par capacité | `/api/business-cockpits`, `/api/mesh/map`, `/api/mesh/directory`, `/api/mesh/search` | L |
| 22 | `/transform/maker` | Maker Studio (`PlatformPages.tsx`) | H | Concevoir, tester, valider et publier agents, équipes, outils et flux | `/api/maker` | L |
| 23 | `/transform/skills` | Business Skills (`PlatformPages.tsx`) | WS (BUILD05) | Catalogue SkillLLM / SkillCompute | `/api/skills` | L |
| 24 | `/transform/maker/agents` | AI Employee Builder (`MakerPages.tsx`) | WS (BUILD02) | Mes agents, copilote de création, création | `/api/maker/agents`, `/api/maker/agents/design` | B |
| 25 | `/transform/maker/agents/:id` | Éditeur d'agent (`MakerPages.tsx`) | H | Onglets Configuration / Test, mentions, persona, contrat | `/api/maker/agents/{id}/*` | B (publication = demande de validation) |
| 26 | `/transform/maker/tools` | Tool Builder (`MakerPages.tsx`) | WS (BUILD06) | Catalogue, création IA, test, mes outils, restauration de version | `/api/maker/tools/*` | B / A (outils d'écriture) |
| 27 | `/transform/maker/flux` | Flux Builder (`MakerPages.tsx`, `PartialPanels.tsx`) | H | Liste, banc de test, création / modification, configuration Power Automate, **historique des flux** | `/api/maker/flux/*` | B (demandes en attente) |
| 28 | `/transform/eia-factory` | AI Workforce — assemblage (`TeamPages.tsx`, `PartialPanels.tsx`) | WS (BUILD03) | Onglets 1 Découverte, 2 Architecture, 3 Déploiement, 4 Organigramme, Équipes conçues, Team Designer, **Organigramme des équipes**, **Créer une équipe**, **Mes équipes** | `/api/eia/factory/*`, `/api/maker/teams/*`, `/api/teams/org`, `/api/teams`, `/api/teams/mine` | B / A (publication) |

### 3.4 GROW, Marketplace, ressources partagées

| # | Route | Page | Accès | Contenu principal | API principales | Écritures |
| --- | --- | --- | --- | --- | --- | --- |
| 29 | `/grow` | Strategy & Growth Center (`PlatformPages.tsx`) | WS (GROW01-04) | Assessment, opportunités, prévision, simulation | `/api/grow` | L (livrables) |
| 30 | `/marketplace` | Marketplace (`PlatformPages.tsx`) | WS (BUILD08) | Packs, blueprints, recherche | `/api/marketplace` | L |
| 31 | `/marketplace/packs` | Sector Packs (`PlatformPages.tsx`) | H | Packs sectoriels | `/api/sector-packs` | L |
| 32 | `/resources/knowledge` | Knowledge Center (`KnowledgeCenter.tsx`) | WS (BUILD04) | Collections, documents, recherche citée, analyse, évaluation, Knowledge Agent | `/api/kc/*` | B |
| 33 | `/resources/agents` | Catalogue des AI Employees (`Resources.tsx`) | Ad | Agents, statut, soumission | `/api/resources/{kind}` (agents), `/api/maker/validation` | B / A |
| 34 | `/resources/teams` | Catalogue des AI Teams (`Resources.tsx`) | Ad | Équipes, statut | `/api/resources/{kind}` (teams) | A |
| 35 | `/resources/tools` | AI Tools Center (`Resources.tsx`) | Ad | Outils, statut | `/api/resources/{kind}` (tools) | A |

### 3.5 Gouvernance (menu Administration)

| # | Route | Page | Accès | Contenu principal | API principales | Écritures |
| --- | --- | --- | --- | --- | --- | --- |
| 36 | `/governance` | Validations Factory (`Governance.tsx`) | Ad | Propositions avec badge et **frise d'état**, exécutions avec frise des étapes, tables, profils, appels, consommation, audit d'identité | `/api/proposals`, `/api/governance/*` | V / A |
| 37 | `/governance/capabilities` | Capacités (`PlatformPages.tsx`) | Ad | Capacités activées / réservées | `/api/capabilities` | L |
| 38 | `/governance/monitoring` | Monitoring (`PlatformPages.tsx`) | Ad, WS (MANAGE06) | Services, exécutions, erreurs | `/api/monitoring` | L |
| 39 | `/governance/validation` | Validation des publications (`MakerPages.tsx`) | Ad | Demandes de publication, historique | `/api/maker/validation/*` | A |
| 40 | `/governance/policies` / `/governance/providers` | Politiques ; Providers et connexions (`OpsPages.tsx`) | Ad, WS (MANAGE07) | Politiques et journal ; providers, profils, connexions | `/api/governance/policies`, `/api/governance/providers` | A |
| — | `/etat/:id` | Page d'état (`PlatformPages.tsx`) | H | Capacité « à venir » : Jumeaux numériques, Enterprise Twin Factory, Physical Twin Factory, Assessment | — | L |

---

## 4. Modules d'un Workspace (27) [Vérifié]

`workspace_dimensions.py` ; état calculé par Workspace : *disponible*, *partiel* ou *à configurer*.

| Onglet | Modules (code → page cible) |
| --- | --- |
| BUILD — Construire mon organisation intelligente (9) | BUILD01 EIA Factory → plan / AI Workforce ; BUILD02 AI Employee Builder → `/transform/maker/agents` ; BUILD03 AI Workforce → `/transform/eia-factory` ; BUILD04 Knowledge Center ; BUILD05 Business Skills ; BUILD06 AI Tools Center ; BUILD07 Data Sources (dans le Workspace) ; BUILD08 Marketplace ; BUILD09 Versions et activation |
| WORK — Travailler avec mon AI Workforce (7) | WORK01 AI Workforce (organigramme) ; WORK02 AI Employee Profile ; WORK03 Mission Center → `/run/missions` ; WORK04 Business Deliverables (dans le Workspace) ; WORK05 Activity Center (dans le Workspace) ; WORK06 Communication Hub → `/hakim` (partiel) ; WORK07 Automation & Action Center → `/run/actions` |
| MANAGE — Piloter mon activité (7) | MANAGE01 Business Cockpit ; MANAGE02 Business Objectives ; MANAGE03 HAKIM Autopilot ; MANAGE04 Decision Center → `/run/decisions` ; MANAGE05 Workforce Performance ; MANAGE06 Monitoring Center ; MANAGE07 Governance & Security → `/governance/policies` |
| GROW — Développer mon activité (4) | GROW01 Business Assessment ; GROW02 Growth Opportunities ; GROW03 Prediction Center ; GROW04 Simulation Center |

---

## 5. Parcours utilisateurs (pipeline par profil)

### 5.1 Vue d'ensemble

```mermaid
flowchart LR
  A[Accueil /] --> H[HAKIM AI /hakim]
  A --> C[Chat /chat]
  A --> N[Nouveau Workspace /workspaces/new]
  N -->|validation humaine| W[Workspace /workspaces/:id]
  W --> B[BUILD]
  B --> WK[WORK]
  WK --> MG[MANAGE]
  MG --> G[GROW]
  B -.-> F[AI Factory /ai-factory]
  B -.-> EF[AI Workforce /transform/eia-factory]
  B -.-> AB[AI Employee Builder]
  AB -->|demande| VP[Validation des publications]
  EF -->|brouillon, test| VP
  MG --> DC[Decision Center]
  DC -->|N3 validé| AC[Action Center]
  A --> EC[Enterprise Cockpit]
  A --> AD[Administration]
  AD --> VF[Validations Factory]
  AD --> VP
```

### 5.2 Parcours détaillés

| ID | Profil | Objectif | Étapes (pages) | Garde-fous | État |
| --- | --- | --- | --- | --- | --- |
| P1 | Tout utilisateur | Découvrir la plateforme | Accueil → HAKIM AI → Enterprise Cockpit → un Workspace (lecture) | Lecture avec ses droits UC | [Vérifié] |
| P2 | Tout utilisateur | Interroger HAKIM | HAKIM AI → question → outils de lecture → visuel (graphique, SmartArt, carte) → page ouverte ou relais `@agent` | Agents publiés seulement ; texte du LLM ≠ preuve d'exécution | [Vérifié] |
| P3 | Tout utilisateur | Parler à un agent | Chat → choix de l'agent ou mention `@` → réponse | Agents publiés ou à moi | [Vérifié] |
| W1 | Propriétaire | Créer un Workspace | Nouveau Workspace (identité → connexion UC → tables ≤ 30) → proposition → décision → initialisation EIA Factory → onglet BUILD | Validation humaine de la proposition | [Vérifié en recette] |
| W2 | Propriétaire | Construire l'AI Workforce (BUILD) | BUILD01 plan (découverte → Data Mesh → conception EIA) → BUILD03 AI Workforce (architecture → déploiement en brouillon) → BUILD02 ajustement des agents → BUILD04/05/06 connaissances, skills, outils → BUILD09 activation | Tout en brouillon ; portes AG08 ; activation = décision du propriétaire | [Vérifié en recette] |
| T1 | Propriétaire | Créer une équipe à la main | AI Workforce → Créer une équipe (nom, filière, mission, membres, chef prérempli) → Mes équipes → Team Designer (test multi-agents) → demande de publication | Brouillon ; chef = l'un de mes agents (hors administrateur) ; publication administrateur après test réussi | [Vérifié 13/12 : équipe « Test F103 brouillon »] |
| T2 | Propriétaire | Suivre mes équipes | Mes équipes → historique → retour en brouillon / archiver ; Organigramme des équipes ; Agent Mesh → carte du mesh | Archivage = statut, aucune suppression | [Vérifié en lecture ; changement de statut non exécuté] |
| M1 | Propriétaire | Créer un agent ou un outil | AI Employee Builder → éditeur (Configuration / Test) → soumission ; Tool Builder → test → soumission | Publication par validation ; outils d'écriture = administrateur | [Vérifié] |
| M2 | Propriétaire | Créer et suivre un flux | Flux Builder → création / configuration Power Automate → banc de test (demande) → historique des flux | Demandes en attente, aucun envoi direct depuis l'interface | [Vérifié en lecture ; enregistrement réel non exécuté] |
| W3 | Propriétaire, métier | Faire travailler l'AI Workforce (WORK) | WORK01 organigramme → WORK02 fiche de poste → WORK03 missions → WORK04 livrables → WORK05 activité → WORK06 HAKIM → WORK07 actions | Actions N3 après validation | [Vérifié partiellement] |
| W4 | Propriétaire, décideur | Piloter (MANAGE) | MANAGE02 objectif → validation humaine → MANAGE03 Autopilot (tick) → MANAGE04 Decision Center → Action Center → MANAGE05/06 performance, monitoring | Autopilot inactif sans objectif validé et WorkforceSpec active ; aucun job créé | [Partiel : objectif +15 % non validé] |
| W5 | Propriétaire, direction | Développer (GROW) | GROW01 assessment → GROW02 opportunités → GROW03 prévision → GROW04 simulation | Pas de lien causal affirmé ; refus si historique insuffisant | [Vérifié en recette] |
| D1 | Décideur | Décider | Decision Center → valider / refuser (motif) → Action Center exécute N3 → Suivi et apprentissage | N4 fermé, N5 désactivé | [Vérifié] |
| A1 | Administrateur | Valider la Factory | Administration → Validations Factory (frise d'état) → valider / refuser → exécution (frise des étapes, rollback si échec) | Blocages affichés ; motif de refus | [Vérifié ; aucune proposition en cours le 12/12] |
| A2 | Administrateur | Publier | Validation des publications → agents, outils ; Catalogue des AI Teams → publication d'équipe | Test réussi exigé pour une équipe | [Vérifié] |
| A3 | Administrateur | Gouverner | Politiques, Capacités, Providers et connexions, Monitoring, tables, consommation, audit d'identité | Écritures administrateur confirmées | [Vérifié en lecture] |

---

## 6. Points d'attention [Proposition]

1. 26 entrées sur 36 du menu historique ne sont plus dans le menu principal (22 avec une route active, 4 « à venir ») : sans lien depuis un Workspace ou HAKIM, elles sont difficiles à trouver (Sector Packs, Alertes, Business Portal, Cockpit de domaine, Factory Portal, Maker Studio, Flux Builder).
2. Trois pages portent un « organigramme » (AI Workforce du plan, onglet 4 de l'assemblage, Organigramme des équipes) : préciser les libellés.
3. Les parcours T2 (changement de statut), M2 (enregistrement d'un flux) et W4 (objectif validé, Autopilot) n'ont pas encore été exécutés en réel.
4. HakimAI Voix (F17) reste désactivée : secret `openai-api-key` absent, accord sécurité et flux réseau à obtenir.

---

## 7. Workspaces : composition des pages, missions, livrables et fonctionnalités

Sources : `WorkspaceHome.tsx`, `components/workspace/WorkspaceFactory.tsx`, `workspace_dimensions.dimensions()` et lecture
réelle du 13/12 (`GET /api/business-cockpits`, `/api/workspaces/{wid}/dimensions`, `/api/workspaces/{wid}/views`, en lecture seule).

### 7.1 Composition de la page d'un Workspace (`/workspaces/:id`) [Vérifié]

| Zone | Contenu | Fonctionnalités utilisateur |
| --- | --- | --- |
| En-tête | Fil d'Ariane Accueil → Mes Workspaces → Workspace → onglet ; boutons Workspace précédent / suivant | Naviguer entre Workspaces |
| Onglets | BUILD, WORK, MANAGE, GROW ; chaque onglet affiche ses modules avec un état (*disponible*, *partiel*, *à configurer*) et le détail calculé | Ouvrir un module dans l'onglet qui le porte ou dans sa page (§ 4) |
| BUILD | **EIA Factory du Workspace** : 4 étapes (Discovery, AI Workforce Architecture, Simulation & Validation, Build & Deploy), progression réelle des opérations longues (étape en cours, temps écoulé, sans pourcentage inventé), « Prochaine action » ; **Mise en service** : étapes restantes, responsable, validation requise, lien « Où agir » ; **Ressources** : sources de données, AI Employees, AI Teams, capacités activées | Lancer chaque étape (confirmation = décision humaine), suivre la mise en service, ouvrir les catalogues filtrés sur le Workspace |
| WORK | **Organigramme** (HAKIM → AI Manager → AI Employees) avec fiche du nœud sélectionné ; **Mission Center** (missions des AI Teams de ce Workspace uniquement) ; **WORK04 Business Deliverables** : livrables réellement produits (registre) et catalogue des livrables possibles (WorkforceSpec) ; **WORK05 Activity Center** (journal, événements EIA, filtrable) ; Ressources, Activités | Consulter une fiche de poste, **confier une mission**, suivre les livrables et l'activité |
| MANAGE | **Business Cockpit** (KPI réels calculés avec vos droits, bouton Recalculer) ; **Indicateurs du Workspace** ; **Décisions** demandées par les AI Employees du Workspace ; **Actions** issues de ces décisions ; **MANAGE05 Workforce Performance** (performance métier : livrables, validations, preuves ; performance technique : exécutions, outils, latence) | Recalculer les KPI, saisir et faire valider un objectif, traiter les décisions (Decision Center), suivre les actions |
| GROW | **AI Strategy & Growth Manager** : KPI principal validé, parcours en 7 étapes (Business Assessment, Growth Opportunities, Business Forecast, Strategic Scenarios, Growth Strategy, Business Development Plan, Business Impact Assessment) | « Produire les 7 livrables » puis « Recalculer » ; ouvrir chaque étape |
| Membres du Workspace | Rôles propriétaire, contributeur, lecteur ; ajout par e-mail, changement de rôle | Le propriétaire ajoute un membre ou change son rôle *(code de l'autre session, peut-être non encore commité ni déployé : à vérifier)* |

### 7.2 État réel des 8 Workspaces (13/12, lecture seule) [Vérifié]

Modules disponibles / total par onglet (BUILD 9, WORK 7, MANAGE 7, GROW 4).

| Workspace | BUILD | WORK | MANAGE | GROW | AI Workforce | Missions | Version | Objectifs |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Sales (recette) | 9/9 | 6/7 | 5/7 | 4/4 | 7 AI Employees, 1 équipe, 1 AI Manager | 14 | 2.0 v1 · **active** | 0 saisi, 0 validé |
| Description du réseau (recette) | 9/9 | 6/7 | 5/7 | 4/4 | 16 AI Employees, 3 équipes, 3 AI Managers | 25 | 2.0 v1 · brouillon | 0 saisi, 0 validé |
| Finance Intelligence | 8/9 | 4/7 | 4/7 | 2/4 | non construite | — | — | — |
| HR Intelligence | 7/9 | 4/7 | 4/7 | 2/4 | non construite | — | — | — |
| Project Intelligence | 7/9 | 4/7 | 4/7 | 2/4 | non construite | — | — | — |
| SNCF Network Intelligence | 7/9 | 4/7 | 4/7 | 2/4 | non construite | — | — | — |
| Map Analytics | 7/9 | 3/7 | 3/7 | 2/4 | non construite | — | — | — |
| Business Analytics | 6/9 | 3/7 | 3/7 | 2/4 | non construite | — | — | — |

Constats :
* Seuls Sales et Description du réseau ont une AI Workforce construite ; les 6 autres affichent « AI Workforce non construite : onglet BUILD (Discovery puis AI Workforce Architecture) ».
* WORK06 Communication Hub est *partiel* partout (HAKIM et notifications internes ; aucun envoi externe prouvé).
* MANAGE03 HAKIM Autopilot est *partiel* sur les 2 Workspaces construits : aucun objectif validé (et WorkforceSpec en brouillon pour Description du réseau).
* MANAGE01 Business Cockpit est *à configurer* sur Sales et Description du réseau (organisation non liée) mais disponible sur Finance, HR, Project et SNCF Network Intelligence.
* **Aucun livrable n'a encore été produit** dans le registre (0 produit, 0 version, 0 validé) : seul le catalogue des livrables possibles existe.

### 7.3 Missions et livrables possibles (catalogue WorkforceSpec) [Vérifié]

Chaque mission produit un livrable ; colonne « Produit » = **non** pour toutes les lignes ci-dessous.

**Sales (recette)** — 14 missions / 14 livrables possibles

| Livrable | Capacité | Producteur | Mission | Format |
| --- | --- | --- | --- | --- |
| Diagnostic du périmètre — Ventes (×2 : capter, comprendre) | analytics | Analyse Ventes | `m-ag01-ventes-ventes-capter`, `m-ag01-ventes-ventes-comprendre` | rapport analytique |
| Prévisions des KPI — Ventes | prediction | Prévision Ventes | `m-ag02-ventes-ventes-predire` | prévision avec fiabilité mesurée (backtest) |
| Recommandations priorisées — Ventes | strategy | AI Strategy & Growth Manager | `m-ag03-ventes-ventes-arbitrer` | rapport stratégique |
| Plan d'action — Ventes | action | Exécution Ventes | `m-ag04-ventes-ventes-executer` | plan d'action |
| Bilan prévu / réalisé — Ventes | evaluation | Amélioration Ventes | `m-ag05-ventes-ventes-apprendre` | bilan prévu / réalisé |
| Plan de mission de l'équipe — Ventes | planning | Chef Équipe Ventes | `m-chef-equipe-ventes-plan` | planning |
| 7 livrables GROW : Business Assessment, Growth Opportunities, Business Forecast, Strategic Scenarios, Growth Strategy, Business Development Plan, Business Impact Assessment | analytics, growth, prediction, simulation, strategy, planning, evaluation | AI Strategy & Growth Manager | `m-ag03-ventes-sg-*` | livrable calculé (strategy_growth) |

**Description du réseau (recette)** — 25 missions / 25 livrables possibles, sur 3 périmètres (Declivite, Dq, Rapport)

| Livrable (par périmètre X = Declivite, Dq, Rapport) | Capacité | Producteur | Missions | Format |
| --- | --- | --- | --- | --- |
| Diagnostic du périmètre — X (×2 : capter, comprendre) | analytics | Analyse X | `m-ag01-x-x-capter`, `m-ag01-x-x-comprendre` | rapport analytique |
| Recommandations priorisées — X | strategy | AI Strategy & Growth Manager | `m-ag03-x-arbitrer` | rapport stratégique |
| Plan d'action — X | action | Exécution X | `m-ag04-x-x-executer` | plan d'action |
| Bilan prévu / réalisé — X | evaluation | Amélioration X | `m-ag05-x-x-apprendre` | bilan prévu / réalisé |
| Plan de mission de l'équipe — X | planning | Chef Équipe X | `m-chef-equipe-x-plan` | planning |
| 7 livrables GROW (mêmes que Sales) | — | AI Strategy & Growth Manager | `m-ag03-sg-*` | livrable calculé (strategy_growth) |

6 livrables × 3 périmètres + 7 GROW = 25. À la différence de Sales, aucune mission de prévision (AG02) n'est présente par périmètre.
Sources du Workspace : 7 tables de `dataops_dev.description_du_reseau_bronze` (déclivité et ses anomalies, `dq_anomalies_detail`, `dq_criteres_qualite`, `dq_resultats_controles`, `rapport_fraicheur_donnees`, `vitesse_limite_ligne_v`).

### 7.4 Fonctionnalités utilisateur disponibles dans un Workspace

| Profil | Disponible | Conditions |
| --- | --- | --- |
| Lecteur | Consulter les 4 onglets, l'organigramme, les fiches de poste, les missions, le catalogue des livrables, l'activité, les KPI calculés avec ses droits | Droits Unity Catalog personnels sur les sources |
| Propriétaire | Lancer Discovery, Architecture, Simulation & Validation, Build & Deploy ; activer une version ; confier une mission ; saisir un objectif ; produire et recalculer les 7 livrables GROW ; gérer les membres | Chaque étape confirmée ; agents et équipes créés en brouillon ; publication par un administrateur |
| Décideur | Valider ou refuser les décisions demandées par les AI Employees ; suivre les actions | N3 après validation ; N4 fermé ; N5 désactivé |
| Non disponible | Envoi externe (Communication Hub), Autopilot sans objectif validé ni version active, mesure du temps économisé et de la valeur métier (affichée « non mesurée ») | — |

---

## 8. Documents liés

* `docs/audit/DISCOVERY_Parcours_Utilisateurs.md` — parcours détaillés et frictions (12/12).
* `docs/audit/DISCOVERY_Experience_Navigation_Framework.md` — cadre de navigation cible.
* `react_poc/api/coverage_registry.py` — registre des 132 fonctionnalités.
