# DISCOVERY — Inventaire des parcours fonctionnels et métier, et propositions d'amélioration

Version : 12/12/2026 — état de `main` déployé (commit `a65925fa`, App `databricks-ai-studio`).
Périmètre : utilisation de la plateforme par utilisateur, **dans les Workspaces** et **dans la plateforme** (hors Workspace).

Sources : code réel (`react_poc/api/navigation.py`, `react_poc/web/src/App.tsx` — 40 routes, `backend/factory/workspace_dimensions.py` — 27 modules,
`backend/factory/workspace_factory.py`, `react_poc/api/main.py`, `transformation_routes.py`) et recette réelle du 12/12
(Workspaces « Sales (recette) » et « Description du réseau (recette) », exécutés avec le code de `main`).

Légende des constats : **[Vérifié]** = observé dans le code ou en recette ; **[Proposition]** = mon avis, non validé.

---

## 1. Les profils d'utilisateurs

| Profil | Comment il est reconnu dans le code | Ce qu'il peut faire |
| --- | --- | --- |
| Utilisateur métier (lecteur) | Identité Databricks transmise à l'App (`X-Forwarded-*`) ; droits Unity Catalog personnels | Consulter Accueil, HAKIM, Enterprise Cockpit, les Workspaces visibles ; lire les données qu'il a le droit de lire |
| Propriétaire de Workspace (owner) | `WorkspaceManifest.owner` ; propriétaire du plan technique (`_owned`) | Créer un Workspace, lancer Discovery, architecture, validation, build en brouillon, objectifs, livrables GROW |
| Décideur | Toute personne qui traite une décision dans le Decision Center | Valider ou refuser les actions N3 proposées par les AI Employees |
| Administrateur équipes / outils | `AI_STUDIO_TEAM_ADMINS`, `AI_STUDIO_TOOL_ADMINS` (app.yaml) | Publier les AI Teams et les outils qui écrivent ou envoient ; menu Administration |
| Service principal de l'App | `app_client()` | Lire et écrire les métadonnées de l'App (`dataops_dev.ai_studio`) ; jamais les données métier à la place de l'utilisateur |

**[Vérifié]** Il n'existe pas de notion de *membre* ou de *contributeur* d'un Workspace : seul le propriétaire modifie ; les autres lisent.

---

## 2. Carte de la plateforme (navigation actuelle)

**[Vérifié]** Menu principal (C01) : 6 entrées.

| Entrée | Route | Rôle |
| --- | --- | --- |
| Accueil | `/` | Vue d'ensemble de l'entreprise et accès aux Workspaces |
| HAKIM AI | `/hakim` | Copilote conversationnel ; peut ouvrir des pages (`PAGE_ROUTES`) et lancer des outils Workforce |
| Nouveau Workspace | `/workspaces/new` | Création guidée d'un Workspace autonome |
| Mes Workspaces | `/workspaces/{id}` | Un lien par Workspace non archivé ; 4 onglets BUILD / WORK / MANAGE / GROW |
| Enterprise Cockpit | `/run/cockpit` | Pilotage transverse |
| Administration | 9 entrées | Validations Factory, Validation des publications, Politiques, Capacités, Monitoring, Providers et connexions, Catalogues AI Employees / AI Teams, AI Tools Center |

**[Vérifié]** 25 entrées (sur 35) de l'ancien menu (RUN, TRANSFORM, GROW, Marketplace, Knowledge…) sont **masquées mais actives** : leurs routes restent accessibles par HAKIM, les favoris et les modules des onglets du Workspace.

---

## 3. Parcours dans la plateforme (hors Workspace)

### P1 — Découvrir la plateforme (tout utilisateur)
1. Accueil → vue d'ensemble, liste des Workspaces.
2. HAKIM AI → question en langage naturel ; HAKIM répond, ouvre une page ou propose un outil.
3. Enterprise Cockpit → indicateurs transverses.

### P2 — Interroger HAKIM (tout utilisateur)
1. Question métier (« Quel est le CA du dernier trimestre ? »).
2. HAKIM choisit les outils (lecture avec les droits de l'utilisateur), répond et cite ses sources.
3. Les outils Workforce (`workforce_routage`, `workforce_executer`, `workforce_evaluation`) n'exécutent que des AI Employees **publiés**.

### P3 — Administrer (administrateur)
1. Administration → Validations Factory (propositions de création de Workspace).
2. Validation des publications → publier AI Teams et outils.
3. Politiques, Capacités, Providers et connexions, Monitoring.

### P4 — Décider (décideur)
1. Decision Center (`/run/decisions`, masqué du menu, atteint depuis MANAGE04 ou HAKIM).
2. Valider ou refuser ; l'Action Center (`/run/actions`) exécute N3 après validation. N4 fermé, N5 désactivé.

---

## 4. Parcours dans un Workspace

### W1 — Créer un Workspace (propriétaire) **[Vérifié en recette]**

| Étape | Écran / API | Durée observée |
| --- | --- | --- |
| 1. Nom, domaine, objectifs | `/workspaces/new` | — |
| 2. Connexion | `GET /api/workspace-factory/connexions` (v1 : Unity Catalog seulement) | < 1 s |
| 3. Catalogues → schémas → tables (≤ 30, multi-schémas) | `/api/tc/catalogs/schemas/tables` | quelques s |
| 4. Proposition puis décision | `POST /api/workspaces` → `POST /api/proposals/{id}/decision` | ≈ 10 s |
| 5. Initialisation de l'EIA Factory (plan technique invisible) | `POST /api/workspaces/{wid}/factory/init` | ≈ 20 s |
| 6. Arrivée sur l'onglet BUILD | `/workspaces/{wid}?tab=BUILD` | — |

### W2 — BUILD : construire l'AI Workforce (propriétaire) **[Vérifié en recette]**

| Étape | Action | Résultat Sales (recette) |
| --- | --- | --- |
| 1. Discovery | Une découverte par schéma, fusionnée | 5 tables, 4 liens, 9 constats, 18 s |
| 2. AI Workforce Architecture | Data Mesh → validation → conception EIA → WorkforceSpec | 7 AI Employees, 1 AI Team, 14 missions, 0 écart |
| 3. Simulation & Validation | Évaluation (verdict), validation de l'organisation | verdict `a_valider` ; porte « Skills validées » en échec non bloquant |
| 4. Build & Deploy | Création des AI Employees en brouillon | 7 agents + 1 équipe en 74 s, 10 contrôles OK |
| 5. Publication de l'équipe | Administrateur, page Équipes | à faire |
| 6. Activation de la version | Build & Deploy | à faire (décision du propriétaire) |

Modules BUILD : EIA Factory, AI Employee Builder, AI Team Builder, Knowledge Center, Business Skills, AI Tools Center, Data Sources, Marketplace, Versions et activation.

### W3 — WORK : faire travailler l'AI Workforce (propriétaire, utilisateurs métier)
1. Organigramme (HAKIM → AI Manager → AI Employees) et fiche de poste de chaque AI Employee.
2. Missions (Mission Center), livrables, activité, Communication Hub (= HAKIM), Automation & Action Center.

### W4 — MANAGE : piloter (propriétaire, décideur)
1. Objectifs métier : saisie d'une cible, **validation humaine obligatoire**.
2. HAKIM Autopilot (tick) : n'agit que sur un objectif validé et une WorkforceSpec active.
3. Decision Center, Monitoring, Gouvernance & Sécurité, performance de la Workforce.

### W5 — GROW : stratégie et croissance (propriétaire, direction) **[Vérifié en recette]**
1. Choix du KPI et de l'horizon.
2. 7 livrables de l'AI Strategy & Growth Manager : Business Assessment, Growth Opportunities, Business Forecast, Strategic Scenarios, Growth Strategy, Business Development Plan, Business Impact Assessment.
3. Sales : CA HT 12 mois = 248 679 350,25 (−1,36 %), recoupé par SQL ; scénario « Reconquête » +4,09 % sur 6 mois (simulation).
4. Description du réseau : refus explicite (« historique insuffisant : 1 mois »).

---

## 5. Points de friction constatés

| # | Constat | Parcours | Gravité | Source |
| --- | --- | --- | --- | --- |
| F1 | 14 modules sur 27 des onglets renvoient vers des pages globales (`/run/missions`, `/run/decisions`, `/transform/maker/agents`, `/governance/...`) **non filtrées par Workspace** : l'utilisateur perd son contexte | W3, W4 | Haute | [Vérifié] workspace_dimensions.py |
| F2 | 5 modules sans écran : Data Sources (BUILD07), Business Deliverables (WORK04), Activity Center (WORK05), Business Cockpit (MANAGE01), Workforce Performance (MANAGE05) | W2–W4 | Moyenne | [Vérifié] |
| F3 | GROW01/02 pointent vers `/grow`, capacité réservée (« à venir »), alors que l'onglet GROW calcule déjà les 7 livrables : double entrée incohérente | W5 | Moyenne | [Vérifié] |
| F4 | Le propriétaire doit approuver **sa propre** proposition de création : étape sans valeur pour lui, mais tracée | W1 | Faible | [Vérifié] |
| F5 | Fin de BUILD en 4 gestes distincts (valider l'organisation, construire les brouillons, publier l'équipe par un admin, activer la version) sans tableau unique de « ce qui reste » | W2 | Haute | [Vérifié] |
| F6 | Les noms d'appel des AI Employees ne portent pas le Workspace : collision résolue par suffixe (`@ventes-analyse-2`) ; illisible dans HAKIM | W2, P2 | Moyenne | [Vérifié] |
| F7 | Le KPI choisi par défaut pour GROW est le premier montant trouvé (Sales : montant estimé des opportunités, pas le CA) | W5 | Haute | [Vérifié] |
| F8 | Opérations longues (Discovery 18–22 s, build 74 s) sans progression affichée | W1, W2 | Moyenne | [Vérifié] |
| F9 | Pas de rôle « membre » ni de partage d'un Workspace : un collègue ne peut pas contribuer | Tous W | Haute | [Vérifié] |
| F10 | Pages masquées atteintes par HAKIM sans fil d'Ariane vers le Workspace d'origine ; « Mes Workspaces » du fil d'Ariane n'est pas cliquable | P2, W* | Faible | [Vérifié] |
| F11 | Domaine sans historique (bronze, 1 mois) : GROW refuse sans dire quoi faire (choisir silver/gold, autre KPI) | W5 | Faible | [Vérifié] |
| F12 | Connexions autres qu'Unity Catalog affichées mais inutilisables (v1) | W1 | Faible | [Vérifié] (choix v1 assumé) |

---

## 6. Propositions d'amélioration **[Proposition — non validées]**

Principes : rien supprimer, réutiliser les moteurs existants, aucune activation automatique, N4 fermé / N5 désactivé.

### A. Garder l'utilisateur dans son Workspace (F1, F10)
* A1 — Passer `?workspace={wid}` aux pages globales ouvertes depuis un module et filtrer Missions, Decision Center, Action Center, Monitoring sur les AI Employees du Workspace.
* A2 — Fil d'Ariane « Accueil › Mes Workspaces › {Workspace} › {page} » sur toute page ouverte depuis un Workspace, avec retour à l'onglet d'origine.
* Charge estimée : 1,5 j-h.

### B. Une check-list unique « Mise en service » dans BUILD (F5)
* Tableau : organisation validée → brouillons construits → équipe publiée (admin) → version activée, avec qui doit agir et un bouton par ligne.
* Notification de l'administrateur quand une équipe attend sa publication (Decision Center existant).
* Charge : 1 j-h.

### C. Un KPI de croissance choisi et validé (F7, F11)
* À la création : proposer les KPI candidats (déjà calculés par `kpi_candidates`) et faire choisir le **KPI principal** ; l'enregistrer dans le registre KPI du Workspace (statut validé).
* GROW utilise ce KPI par défaut ; si l'historique manque, proposer les schémas silver / gold du même domaine.
* Charge : 1 j-h.

### D. Noms d'appel par Workspace (F6)
* Préfixer le nom d'appel par un code court du Workspace (`@sales-r-analyse`) au lieu d'un suffixe numérique ; noms techniques inchangés pour les agents existants.
* Charge : 0,5 j-h (+ test de non-régression MVP Sales).

### E. Partager un Workspace (F9)
* Rôles par Workspace : propriétaire, contributeur (missions, objectifs proposés), lecteur ; stockés dans le manifeste.
* L'accès aux données reste celui de chaque utilisateur (Unity Catalog), jamais celui du propriétaire.
* Charge : 2 j-h.

### F. Écrans manquants par réutilisation (F2, F3)
* Business Deliverables = registre `deliverables.py` filtré par Workspace ; Activity Center = historique `DecisionCenter` + exécutions ; Workforce Performance = `workforce_assessment` ; Business Cockpit = cockpit de domaine existant filtré.
* GROW01/02 : ouvrir l'onglet GROW du Workspace au lieu de `/grow`.
* Charge : 2 j-h.

### G. Confort (F4, F8, F12)
* Création : auto-approbation tracée quand le demandeur est aussi le propriétaire et qu'aucune politique ne l'interdit.
* Indicateur de progression (étapes + temps écoulé) pour Discovery et Build.
* Connexions non Unity Catalog : grisées avec la mention « v2 ».
* Charge : 1 j-h.

### Priorisation proposée

| Priorité | Lots | Gain attendu | Charge |
| --- | --- | --- | --- |
| 1 | B, C | Mise en service lisible ; livrables GROW sur le bon KPI | 2 j-h |
| 2 | A, D | Contexte conservé ; HAKIM lisible | 2 j-h |
| 3 | E | Travail à plusieurs sur un Workspace | 2 j-h |
| 4 | F, G | Couverture des 27 modules ; confort | 3 j-h |
| | **Total** | | **≈ 9 j-h** |

---

## 7. Indicateurs d'usage à suivre **[Proposition]**

* Délai création → première WorkforceSpec (cible < 10 min ; recette Sales ≈ 3 min hors saisie).
* Part des Workspaces dont la version est activée.
* Nombre de questions HAKIM traitées par un AI Employee publié.
* Délai moyen de traitement d'une décision N3.
* Part des livrables GROW consultés puis transformés en action validée (L2 → L3).

---

## 8. Limites de cet inventaire

* Les parcours W3–W4 n'ont pas été rejoués dans le navigateur : écrans vérifiés par le code et l'API seulement.
* Les durées viennent de l'exécution in-process du code de `main` (même code que l'App), pas de l'App déployée.
* Les charges sont des estimations à confirmer après lecture détaillée des écrans concernés.
