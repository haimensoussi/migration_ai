# DISCOVERY — Experience & Navigation Framework (DENF) v0.1

Statut : PROPOSITION À VALIDER — aucun fichier applicatif modifié.
Date : 2026-12-03. Périmètre : App `databricks-ai-studio` (Streamlit 1.38, Databricks Apps), branche main.
Sources AS-IS : lecture du code (`app.py`, `ui/navigation.py`, `ui/layout.py`, `ui/hakim_panel.py`, `ui/workspace_header.py`, `views/*.py`) et scan automatique des liens (`st.page_link`, `st.switch_page`) et des onglets (`st.tabs`) des 32 pages (état du dépôt au 2026-12-03, incluant `views/factory_cockpit.py` ajouté en V1.1 L18).
Inspirations TO-BE : Microsoft Fabric (hubs, Workspace = conteneur d'items, galerie Créer, Monitor hub, OneLake catalog), Salesforce Agentforce (record page : highlights + related lists, Command Center, Agentforce panel), Microsoft Copilot / Copilot Studio (panneau Copilot persistant et contextuel, fiche agent à onglets Vue d'ensemble / Connaissances / Outils / Activité, Agent Store).

---

## 1. Inventaire AS-IS

### 1.1 Shell applicatif

| Zone | Implémentation | Constat |
| --- | --- | --- |
| Menu principal | `st.navigation` construit par `ui/navigation.py` (SPACES) | Position « top » seulement si Streamlit ≥ 1.46 ; l'App tourne en 1.38, donc menu **latéral** groupé |
| En-tête | `ui/layout.render_header` : nom, sous-titre, avatar, sélecteur Workspace (clé `workspace_id`, types Enterprise / Domain / Project), bouton « Nouveau Project » | Sélecteur n° 1 |
| Bandeau Workspace Factory | `ui/workspace_header.switcher/header` (clé `wf_workspace`) utilisé par Accueil Workspace | Sélecteur n° 2, notion de Workspace différente |
| HakimAI | `ui/hakim_panel.render` : formulaire dans la **sidebar** qui redirige vers la page HakimAI (`switch_page`) | Le copilote quitte la page courante ; partage la sidebar avec le menu |
| Profils | `build_pages(profile)` : le profil « metier » masque 4 pages (`tool_catalog`, `flux`, `monitoring`, `providers`) | Seul mécanisme de personnalisation |
| Commentaire `app.py` | « 6 espaces » | Obsolète : 7 espaces depuis V1.1 I5a |

### 1.2 Hiérarchie des menus (7 espaces, 32 pages)

| Espace | Pages (fichier) | Nb |
| --- | --- | --- |
| Accueil | Accueil (`accueil`), HakimAI (`hakim`), HakimAI Voix (`hakim_voix`) | 3 |
| Factory | Accueil Factory (`factory_home`), Accueil Workspace (`workspace_home`), Factory Portal (`factory_portal`), Business Portal (`business_portal`), Cockpits (`factory_cockpit`) | 5 |
| Transformer | Transformation (`transformation`) | 1 |
| Construire | Team Builder, Business Skills, Knowledge Center, Équipes, Agent Builder, Mes agents, Catalogue d'agents, Chat & Test, Tool Builder (`tool_catalog`), Flux Builder (`flux`), Marketplace | 11 |
| Piloter | Cockpit, Centre de décisions, Action Center, Missions, Notifications, Validation | 6 |
| Jumeaux | Agent Mesh | 1 |
| Gouverner | Assessment Center, Apprentissage, Monitoring, Paramètres, Providers | 5 |

### 1.3 Profondeur : onglets par page

| Page | Onglets |
| --- | --- |
| Knowledge Center | Collections, Documents, Recherche citée, Analyse documentaire, Évaluation, Knowledge Agent (6) |
| Marketplace | Agents, Business Skills, Team Blueprints, Sector Packs, Outils, Flux (6) |
| Team Builder | 1. Découverte, 2. Proposition d'architecture, 3. Déploiement, 4. Organigramme, Équipes conçues (5) |
| Flux Builder | Flux, Créer ou modifier, Banc de test, Configurer Power Automate, Historique (5) |
| Providers | Inventaire, Connexions, Santé, Métriques, Profil du Workspace (5) |
| Centre de décisions | À traiter, Historique, Décisions de politique, Classes d'écriture (4) |
| Factory Portal | Créer, Supervision et validation, Organisation (EIA Factory), Démonstrations (4) |
| Catalogue d'agents | Fiches, Modèles d'équipe, Garde-fous communs, Agents système (4) |
| Action Center | Actions, Nouvelle action, Missions (3) |
| Cockpits (Factory) | Business Cockpit, Enterprise Cockpit (2) |
| Équipes | Organigramme, Créer une équipe, Mes équipes (3) |
| Missions | Recommandations, Missions, Cycles (3) |
| Agent Mesh | Domaines et équipes, Carte du mesh, Rechercher une capacité (3) |
| Tool Builder | Catalogue, Créer avec l'IA, Mes outils (3) |
| Apprentissage | Bilans, Enseignements à valider, Mémoire (3) |
| Transformation | onglets dynamiques par étape (1 à 7) |

### 1.4 Navigation contextuelle (liens relevés dans le code)

| Page source | Cibles |
| --- | --- |
| Accueil | Agent Builder, Mes agents, Tool Builder, Marketplace, Monitoring |
| Mes agents | Chat & Test, Agent Builder |
| Marketplace | Chat & Test, Business Skills, Team Builder |
| Transformation | HakimAI, Team Builder |
| Knowledge Center | HakimAI |
| Centre de décisions | HakimAI |
| Action Center | Centre de décisions |
| Validation | Chat & Test |
| Catalogue d'agents | Team Builder |
| Business Portal | Team Builder |
| Bandeau Workspace (`workspace_header`) | Factory Portal |
| Bandeau Transformation Center (`transformation_center_ui`) | Centre de décisions |
| Team Builder (modes) | HakimAI |
| Panneau HakimAI (toutes pages) | HakimAI |
| Accueil Factory | services listés par `portal_model.factory_home` |

Pages dont le fichier ne contient aucun appel direct `page_link` / `switch_page` (20, scan du 2026-12-03 ; les liens portés par des composants partagés, ex. bandeau Workspace ou bandeau Transformation Center, ne sont pas comptés) : Accueil Workspace, Agent Builder, Agent Mesh, Apprentissage, Assessment Center, Business Skills, Chat & Test, Cockpit, Cockpits, Équipes, Factory Portal, Flux Builder, HakimAI Voix, Missions, Monitoring, Notifications, Paramètres, Providers, Team Builder, Tool Builder.

### 1.5 Ressources manipulées et relations

| Ressource | Où on la crée | Où on la voit | Où on la teste / valide |
| --- | --- | --- | --- |
| Agent | Agent Builder (7 étapes), Team Builder, Factory | Mes agents, Catalogue d'agents, Marketplace, Agent Mesh, Accueil | Chat & Test, Validation, Centre de décisions |
| Équipe | Équipes (onglet Créer), Team Builder | Équipes, Team Builder (Équipes conçues), Agent Mesh, Accueil Workspace (organigramme) | Team Builder (test), Validation |
| Business Skill | Business Skills (Find Skills) | Business Skills, Marketplace | Porte VR04 du Transformation Center |
| Connaissance (collection) | Knowledge Center | Knowledge Center | Knowledge Center (Évaluation) |
| Outil | Tool Builder | Tool Builder, Marketplace | — |
| Flux | Flux Builder | Flux Builder, Marketplace | Flux Builder (Banc de test) |
| Workspace (Enterprise/Domain/Project) | En-tête « Nouveau Project » | Sélecteur d'en-tête | — |
| Workspace (Factory) | Factory Portal (Créer), HakimAI | Accueil Factory, Accueil Workspace | Factory Portal (Supervision et validation) |
| Plan de transformation | Transformation | Transformation | Centre de décisions |
| Décision / validation | générée par les autres écrans | Centre de décisions, Validation, Factory Portal | idem |
| Mission / action | Action Center, Missions | Action Center (onglet Missions), Missions | Centre de décisions |
| KPI / alerte | config domaines | Cockpit, Business Portal, Notifications | — |

### 1.6 Diagnostic (frictions constatées)

| ID | Constat | Impact utilisateur | Gravité |
| --- | --- | --- | --- |
| F01 | Deux notions de « Workspace » avec deux sélecteurs (`workspace_id` en en-tête, `wf_workspace` dans la Factory) | L'utilisateur ne sait pas dans quel contexte il travaille ; HAKIM et les pages ne partagent pas le même contexte | Critique |
| F02 | Navigation par **fonction** (Construire, Piloter…) et non par **ressource** : un agent est dispersé sur 6 pages | Parcours en zigzag, pas de « fiche » unique d'une ressource | Critique |
| F03 | Trois accueils (Accueil, Accueil Factory, Accueil Workspace) + deux portails (Factory, Business) | Point d'entrée ambigu | Élevée |
| F04 | Doublons : deux cockpits (Cockpit dans Piloter, Cockpits dans Factory) ; Missions (page + onglet Action Center) ; création d'équipe (Équipes + Team Builder) ; validation (Validation + Centre de décisions + Factory Portal) ; catalogues (Catalogue d'agents + Marketplace + Agent Mesh « Rechercher une capacité ») | Charge cognitive, risque d'incohérence des données affichées | Élevée |
| F05 | 11 pages dans « Construire », 5 pages ayant 5 à 6 onglets (Knowledge Center, Marketplace, Team Builder, Flux Builder, Providers) | Menu long, profondeur élevée | Élevée |
| F06 | HakimAI redirige vers sa page au lieu de répondre dans le contexte | Perte du contexte de travail (contraire au modèle Copilot) | Élevée |
| F07 | 20 pages sur 32 sans lien sortant direct ; aucun fil d'Ariane ; aucun lien profond (paramètres d'URL) | Impasses, impossibilité de partager un lien vers une ressource | Moyenne |
| F08 | Espace « Jumeaux » ne contient qu'Agent Mesh (pas de jumeau) ; « Apprentissage » rangé dans Gouverner | Libellés trompeurs | Moyenne |
| F09 | Libellés mixtes FR/EN (Team Builder, Équipes, Action Center, Centre de décisions) ; nom de fichier ≠ titre (`tool_catalog` = Tool Builder) | Cohérence, maintenabilité | Faible |
| F10 | Assessment Center = page placeholder visible dans le menu | Promesse non tenue | Faible |
| F11 | Notifications = page, pas d'indicateur global ; tâches à traiter réparties sur 3 écrans | Pas de « boîte de réception » unique | Moyenne |
| F12 | Même icône `monitoring` pour Cockpit et Monitoring | Repérage visuel | Faible |

### 1.7 Parcours AS-IS (personae)

| Persona | Parcours | Ruptures |
| --- | --- | --- |
| P1 Utilisateur métier | Accueil -> Cockpit -> question HakimAI -> page HakimAI | F06 (sortie de contexte), F03 |
| P2 Créateur d'agent | Accueil -> Agent Builder -> Mes agents -> Chat & Test -> (soumission) -> attend Validation | F02, F07 : 4 pages pour une ressource |
| P3 Architecte / transformation | Transformation -> Team Builder -> Équipes -> Factory Portal -> Accueil Workspace | F01 (deux Workspaces), F04 |
| P4 Valideur (Data Office, responsable domaine) | Centre de décisions + Validation + Factory Portal Supervision + Apprentissage (enseignements) | F11 : 4 files d'attente |
| P5 Administrateur plateforme | Paramètres, Providers, Monitoring | Correct mais mêlé à Assessment et Apprentissage |

---

## 2. Principes du framework TO-BE

| N° | Principe | Inspiration |
| --- | --- | --- |
| PR1 | **Workspace d'abord** : tout objet appartient à un Workspace ; un seul sélecteur, un seul contexte partagé par pages et HAKIM | Fabric (Workspace = conteneur d'items) |
| PR2 | **Ressource d'abord** : chaque type d'objet a une fiche unique (en-tête + onglets standard + relations) | Salesforce record page, Copilot Studio fiche agent |
| PR3 | **Peu de hubs, stables** : 6 entrées de premier niveau, identiques pour toutes les futures fonctionnalités | Fabric (Accueil, Créer, Parcourir, Catalogue, Monitor) |
| PR4 | **Créer depuis un seul endroit** : galerie de types de ressources + modèles, qui ouvre le builder existant | Fabric « + New item » |
| PR5 | **Copilote persistant et contextuel** : HAKIM répond dans un panneau sans quitter la page, connaît Workspace + ressource + page, propose des invites | MS Copilot, Agentforce panel |
| PR6 | **Une boîte de réception** : décisions, validations, alertes, enseignements à valider dans une seule file, filtrable | Agentforce Command Center, Fabric Monitor hub |
| PR7 | **Humain dans la boucle visible** : statut de cycle de vie et portes de validation affichés de façon homogène sur chaque fiche | Copilot Studio (publish), DISCOVERY V1 L4 |
| PR8 | **Liens profonds** : toute ressource adressable par URL (`?ws=…&type=…&id=…`) | Fabric, Salesforce |
| PR9 | **Réutiliser avant de créer** : les builders et pages existants deviennent des onglets/actions ; aucune réécriture métier | Consigne projet |
| PR10 | **Progressivité par profil** : vue métier / technique / admin par masquage, jamais par duplication | V1 L2 FB22 existant |

Distinction : PR1-PR8 sont des choix d'expérience ; leur faisabilité Streamlit 1.38 est indiquée en section 6.

---

## 3. Architecture UX cible

### 3.1 Shell (5 zones)

```
┌────────────────────────────────────────────────────────────────────────────┐
│ Barre haute : Discovery | [Workspace ▾] | Rechercher… | + Créer | 🔔 n | HAKIM | Avatar │
├──────┬─────────────────────────────────────────────────────┬───────────────┤
│ Rail │ Fil d'Ariane : Workspace › Type › Ressource          │ Panneau HAKIM │
│ 6    │ En-tête ressource : icône, nom, statut, propriétaire,│ (rétractable) │
│ hubs │ version, actions (Tester, Soumettre, Partager)       │ contexte +    │
│      │ Onglets standard                                     │ invites       │
│      │ Contenu (page existante réutilisée)                  │ suggérées     │
│      │ Relations (related lists)                            │               │
└──────┴─────────────────────────────────────────────────────┴───────────────┘
```

### 3.2 Les 6 hubs (remplacent 7 espaces / 32 entrées de menu)

| Hub | Rôle | Contenu | Équivalent Fabric / Agentforce / Copilot |
| --- | --- | --- | --- |
| H1 Accueil | Personnel : reprendre, découvrir, agir | Récents, favoris, « À traiter » (extrait boîte de réception), KPI du Workspace actif, raccourcis Créer, suggestions HAKIM | Fabric Home, Copilot Home |
| H2 Workspaces | Parcourir et travailler dans un Workspace | Liste des Workspaces (arbre Enterprise › Domain › Project) ; page Workspace = Vue d'ensemble + liste d'items filtrable par type | Fabric Workspaces |
| H3 Créer | Galerie unique de création | Cartes par type (Agent, Équipe, Skill, Collection, Outil, Flux, Workspace, Plan de transformation) + modèles / démonstrations | Fabric « New item », Agentforce Builder |
| H4 Catalogue | Découvrir et réutiliser | Agents publiés, Agents système, Skills, Team Blueprints, Sector Packs, Outils, Flux, Carte du Mesh, recherche par capacité | OneLake catalog, Agent Store, AppExchange |
| H5 Pilotage | Superviser et décider | Boîte de réception unifiée, Cockpit KPI, Actions & missions, Alertes, Exécutions, Apprentissage | Fabric Monitor hub, Agentforce Command Center |
| H6 Administration | Paramétrer et gouverner | Paramètres, Connexions (Providers), Politiques (décisions de politique, classes d'écriture), Évaluation (quand livrée), Accès | Fabric Admin portal, Salesforce Setup |

HAKIM n'est pas un hub : bouton de barre haute + panneau latéral + mode plein écran (texte / voix).

### 3.3 Modèle de ressource (registre de types)

Chaque type est déclaré une seule fois dans un registre (extension de `ui/navigation.SPACES`) :

| Champ | Exemple (Agent) |
| --- | --- |
| type | `agent` |
| libellé / pluriel | Agent / Agents |
| icône, couleur | `smart_toy`, vert #76B900 |
| page liste | Workspace › Agents |
| builder (Créer) | `views/agent_builder.py` |
| onglets fiche | Vue d'ensemble, Configuration, Tester, Activité, Versions & validation, Relations |
| statuts | brouillon, en_validation, publie, archive (`STATUS_LABELS`) |
| relations | Workspace, Équipes, Skills, Outils, Flux, Collections, Décisions |
| visibilité profil | metier, technique, admin |

Onglets standard pour tous les types (Copilot Studio / Salesforce) :
1. Vue d'ensemble (en-tête highlights + indicateurs clés)
2. Configuration (builder existant en mode édition)
3. Tester (chat_panel, banc de test flux, évaluation collection)
4. Activité (journal, conversations, exécutions)
5. Versions & validation (cycle de vie, portes humaines, décisions liées)
6. Relations (related lists cliquables)

### 3.4 Graphe des relations cible

```
Enterprise ─┬─ Domain ─┬─ Project            (Workspaces, arbre unique)
            │          └─ Workspace Factory  (= Project typé « Factory », à valider D2)
Workspace ──┬─ Équipe ── Agent ──┬─ Skill
            │                    ├─ Outil
            │                    ├─ Flux
            │                    └─ Collection (connaissances)
            ├─ Plan de transformation ── Décision ── Mission ── Action
            ├─ KPI ── Alerte ── Recommandation
            └─ Organisation (organigramme AG10)
Toute ressource ── Décision / Validation ── Enseignement (Apprentissage)
```

### 3.5 Correspondance AS-IS -> TO-BE (32 pages)

| Page AS-IS | Destination TO-BE | Action |
| --- | --- | --- |
| Accueil | H1 Accueil (refondu personnel) | Adapter |
| HakimAI | Panneau HAKIM + mode plein écran (barre haute) | Déplacer |
| HakimAI Voix | Mode « Voix » du plein écran HAKIM | Fusionner |
| Accueil Factory | KPI dans H1 + liste dans H2 Workspaces | Fusionner |
| Accueil Workspace | H2 › Workspace › Vue d'ensemble | Réutiliser |
| Factory Portal | Créer → H3 (Workspace) ; Supervision et validation → H5 Boîte ; Organisation → Workspace › Organisation ; Démonstrations → H3 Modèles | Éclater en onglets |
| Business Portal | Workspace › Business (objectifs, KPI, alertes) | Réutiliser |
| Cockpits | Business Cockpit → Workspace › Business ; Enterprise Cockpit → H5 › Cockpit (vue transverse) | Fusionner avec Cockpit |
| Transformation | Workspace › Transformation ; création via H3 « Plan de transformation » | Réutiliser |
| Team Builder | H3 › Équipe (builder) ; « Équipes conçues » → Workspace › Équipes | Réutiliser |
| Business Skills | H4 › Skills + H3 › Skill | Réutiliser |
| Knowledge Center | Workspace › Connaissances (fiche Collection à onglets) ; Knowledge Agent → H3 modèle d'agent | Réutiliser |
| Équipes | Workspace › Équipes ; onglet « Créer une équipe » remplacé par lien vers H3 | Dédoublonner |
| Agent Builder | H3 › Agent ; onglet Configuration de la fiche Agent | Réutiliser |
| Mes agents | Workspace › Agents (filtre « Mes éléments ») + Récents H1 | Fusionner |
| Catalogue d'agents | H4 › Agents système & modèles | Déplacer |
| Chat & Test | Onglet « Tester » de la fiche Agent | Déplacer |
| Tool Builder | H3 › Outil ; H4 › Outils ; Workspace › Outils | Réutiliser |
| Flux Builder | H3 › Flux ; Workspace › Flux (fiche Flux à onglets) | Réutiliser |
| Marketplace | H4 Catalogue (socle) | Renommer |
| Cockpit | H5 › Cockpit (absorbe Enterprise Cockpit) | Fusionner |
| Centre de décisions | H5 › Boîte de réception ; politiques → H6 › Politiques | Fusionner |
| Action Center | H5 › Actions & missions | Fusionner |
| Missions | H5 › Actions & missions (onglets Recommandations, Missions, Cycles) | Fusionner |
| Notifications | Cloche globale + H5 › Alertes | Déplacer |
| Validation | H5 › Boîte de réception (type Publication) | Fusionner |
| Agent Mesh | H4 › Carte du Mesh ; Workspace › Organisation | Déplacer |
| Assessment Center | H6 › Évaluation, masqué tant que placeholder | Masquer |
| Apprentissage | H5 › Apprentissage ; « Enseignements à valider » alimente la Boîte | Déplacer |
| Monitoring | H5 › Exécutions (profil technique) | Déplacer |
| Paramètres | H6 › Paramètres | Garder |
| Providers | H6 › Connexions | Renommer |

Résultat : 6 hubs, environ 20 entrées de second niveau, 8 types de ressources à fiche standard ; aucune fonctionnalité supprimée.

### 3.6 Parcours TO-BE

| Persona | Parcours cible | Gain |
| --- | --- | --- |
| P1 Métier | Accueil (KPI du Workspace) -> question dans panneau HAKIM sans quitter la page -> lien profond vers l'alerte | Contexte conservé |
| P2 Créateur | + Créer › Agent -> fiche Agent créée -> onglet Tester -> bouton Soumettre -> statut visible dans l'en-tête | 1 fiche au lieu de 4 pages |
| P3 Architecte | Workspaces › Domaine › + Créer Plan de transformation -> onglet Organisation -> Équipes générées listées dans le même Workspace | Un seul contexte Workspace |
| P4 Valideur | Cloche / Pilotage › Boîte de réception filtrée « à moi » -> décision -> lien vers la ressource | 1 file au lieu de 4 |
| P5 Admin | Administration (Paramètres, Connexions, Politiques) | Gouvernance regroupée |

---

## 4. Composants du framework (réutilisation)

| ID | Composant | Base existante réutilisée | Nouveau code | Effort estimé (j-h, à valider) |
| --- | --- | --- | --- | --- |
| C01 | Registre de hubs et de types (`HUBS`, `RESOURCE_TYPES`) | `ui/navigation.SPACES`, `build_pages`, `TECHNICAL_PAGES` | structure de données + tests | 1,5 |
| C02 | Shell : barre haute + sélecteur Workspace unique | `ui/layout.render_header`, `ui/workspace_header.switcher` | fusion des clés `workspace_id` / `wf_workspace` (dépend D2) | 2 – 4 |
| C03 | Fil d'Ariane | `ui/components.esc` | petite fonction | 0,5 |
| C04 | En-tête de ressource (highlights) | `ui/workspace_header.header`, `components.badge`, `ui/wf_status` | généralisation par type | 1,5 |
| C05 | Fiche ressource à onglets standard | pages existantes appelées comme onglets ; `ui/chat_panel` pour Tester ; `ui/agent_sheet` | gabarit `resource_page(type, id)` | 3 – 5 |
| C06 | Listes de ressources / cartes | `ui/catalog_cards`, `components.agent_card` | filtres type / statut / « mes éléments » | 1,5 |
| C07 | Related lists (relations) | dépôts existants (`state.agents()`, contrats, équipes) | composant liste + liens profonds | 2 |
| C08 | Panneau HAKIM contextuel | `ui/hakim_panel`, `views/hakim` (moteur de chat) | réponse en place + invites suggérées par type de page | 2 – 3 |
| C09 | Boîte de réception unifiée | `views/decisions`, `views/validation`, `factory_portal` (supervision), `learning` (enseignements) | agrégateur en lecture + filtres | 3 |
| C10 | Galerie Créer | builders existants, `backend/factory/demos` | page de cartes + modèles | 1,5 |
| C11 | Liens profonds | `st.query_params` | lecture/écriture `ws`, `type`, `id`, `tab` | 1 |
| C12 | États vides et appels à l'action | messages `st.info` existants | gabarit commun | 0,5 |
| C13 | Jetons visuels (icône/couleur par type, libellés FR) | `backend/design_tokens`, `ui/theme` | table de correspondance | 0,5 |

Total indicatif : 21 à 29 j-h (estimation sur lecture du code, non mesurée).

### Règles d'usage pour toute future fonctionnalité

1. Déclarer son type dans `RESOURCE_TYPES` (ou s'attacher à un type existant comme onglet).
2. Se ranger dans un des 6 hubs ; aucun nouvel espace de premier niveau sans décision du comité produit.
3. Utiliser C04 + C05 pour la fiche, C06 pour les listes, C07 pour les relations.
4. Toute validation humaine alimente la Boîte de réception (C09) et affiche son statut dans C04.
5. Déclarer 3 invites HAKIM contextuelles (C08).
6. Exposer un lien profond (C11) et un état vide avec appel à l'action (C12).
7. Libellés en français ; noms de marque (HAKIM, Factory, Mesh) conservés.

---

## 5. Plan de mise en œuvre progressif

| Lot | Contenu | Composants | Risque | Effort (j-h, à valider) |
| --- | --- | --- | --- | --- |
| N0 Quick wins | Regrouper SPACES en 6 hubs, libellés FR, retirer du menu Missions / Validation / Notifications (accessibles par onglets), masquer Assessment, icônes distinctes, corriger le commentaire `app.py` | C01, C13 | Faible : tests `test_v1_l1_design` / `test_v1_l2_workspaces` (nombre d'espaces / pages) à mettre à jour | 2 – 3 |
| N1 Shell & contexte | Sélecteur Workspace unique, fil d'Ariane, liens profonds, panneau HAKIM en place | C02, C03, C08, C11 | Moyen : décision D2 | 6 – 9 |
| N2 Modèle ressource | Registre de types, en-tête, fiche à onglets pour Agent puis Équipe, Collection, Flux, Outil | C04, C05, C06, C07 | Moyen : non-régression harnais V1 18/18 | 8 – 12 |
| N3 Hubs Créer / Pilotage | Galerie Créer, Boîte de réception unifiée, Accueil personnel | C09, C10, C12 | Faible | 5 – 6 |

Pilote recommandé : type Agent (parcours P2) puis extension aux autres types.

---

## 6. Contraintes techniques et points à vérifier

| Sujet | Constat | Conséquence |
| --- | --- | --- |
| Streamlit 1.38 dans l'App | `nav_position` renvoie « sidebar » (< 1.46) | Rail = sidebar groupée par hub ; barre haute en HTML (`render_header`) |
| Panneau droit | Pas de panneau latéral droit natif Streamlit | Option A : colonnes `[3, 1]` avec bascule ; option B : `st.popover` ; option C : montée de version Streamlit (D1) |
| Pages cachées du menu (fiches ressources) | Une page non passée à `st.navigation` n'est pas ouvrable | Garder les fiches comme une page unique paramétrée par `st.query_params` ; support de pages masquées selon la version à vérifier |
| Deux modèles de Workspace | `backend/workspaces` (Enterprise/Domain/Project) et Workspace Factory (`wf_*`) | Unification = décision D2 avant N1 |
| Tests | AppTest ignorés sur le compute (Streamlit absent) | Rendu des écrans à valider dans l'App déployée |

---

## 7. Décisions à prendre avant développement

| ID | Décision | Options | Recommandation |
| --- | --- | --- | --- |
| D1 | Version Streamlit | rester 1.38 / monter ≥ 1.46 (menu haut) | Rester 1.38 pour N0-N2, réévaluer ensuite |
| D2 | Workspace unique | Factory Workspace = Project typé / deux arbres distincts | Workspace Factory rattaché comme Project d'un Domain |
| D3 | Placement HAKIM | colonne droite / popover / page | Colonne droite rétractable + plein écran |
| D4 | Hubs | 6 hubs proposés / variante 5 (Catalogue dans Créer) | 6 hubs |
| D5 | Profils | métier / technique / admin | Étendre `TECHNICAL_PAGES` à un mapping par profil |
| D6 | Pilote | type Agent / Workspace | Agent (P2) |

Aucun développement avant validation de ces décisions.
