# DISCOVERY — Conception du Digital Twin dans la plateforme

Version 0.1 du 2026-11-30 · Statut : **proposition à valider** · Aucun code applicatif modifié.
Références : étude `docs/audit/DISCOVERY_AI_3D_Simulation_Study.xlsx` (v2, décisions D01-D10), maquettes `docs/maquette/DISCOVERY_Digital_Twin_Studio_maquette.html` et `DISCOVERY_Interactive_Physical_Digital_Twin.html`, option A (composants HTML/Three.js dans Streamlit).

---

## 1. Idée directrice

Le Digital Twin de DISCOVERY repose sur une séparation stricte des rôles :

| Acteur | Fait | Ne fait jamais |
|---|---|---|
| **IA** (HAKIM + équipe @jumeau-physique) | comprend l'intention, propose des modifications de scène sous forme de **commandes typées**, choisit les scénarios, explique les résultats | calculer elle-même un résultat de simulation, écrire dans la scène de référence, publier |
| **Moteur** (Twin Core, Python) | valide et applique les commandes, simule de façon **déterministe** (graine fixée), calcule les KPI | inventer des données, décider |
| **Rendu 3D** (Three.js, navigateur) | affiche la scène, les différences, la lecture des simulations ; capte la sélection et les gestes | porter de la logique métier |
| **Humain** | valide les modifications, les hypothèses, les décisions | — |

Trois principes en découlent :

1. **La scène est la source de vérité** : un Scene Graph JSON versionné. La 3D n'est qu'une projection de ce JSON.
2. **L'IA agit uniquement par commandes** : chaque action de l'IA est une commande typée, validée, journalisée et réversible. On peut donc rejouer, annuler, auditer.
3. **Les chiffres viennent du moteur, les mots viennent de l'IA** : l'IA cite les résultats du moteur (run, graine, version de calibration), elle ne les produit pas.

---

## 2. Vue d'ensemble

```
┌──────────────────────────── Navigateur (composant Three.js dans Streamlit) ────────────────────────────┐
│  Viewport 3D (≥ 75 %)   │ Arborescence scène │ Propriétés / KPI │ Timeline simulation │ Panneau HAKIM │
│  sélection · gestes · lecture des runs · diff visuel · vue éclatée · couches (état, flux, chaleur)      │
└───────────────▲───────────────────────────────────────────────────────────────────────┬────────────────┘
                │ état de scène, diff, trames de simulation (JSON)                       │ événements UI
                │                                                                       ▼ (sélection, commande, geste)
┌───────────────┴──────────────────────────── Application Streamlit (Python) ───────────────────────────┐
│  views/jumeaux.py  ──  bus d'événements Twin  ──  HAKIM (orchestrateur)                                │
│                                         │ demander_a_equipe                                            │
│                                         ▼                                                              │
│      Équipe @jumeau-physique : @chef-jumeau-physique · @scene · @simulation · @optimiseur ·            │
│                                 @analyste-impact · @sync          (+ agents système AG01/AG08/AG09/AG10)│
│                                         │ outils scene.* sim.* scenario.* optimize.* twin.* knowledge.* │
│                                         ▼                                                              │
│  Twin Core (générique) : Scene Graph · Command Engine · Validator · Generator · Kernel (flux + états)  │
│                          · KPI Engine · Calibration · Scenario Manager · Optimizer                      │
│                                         │ Providers                                                    │
│  SceneStore (Delta) · SimRunner (local / Job serverless) · RenderProvider (Three.js ; Omniverse V6)    │
│  · KnowledgeProvider (Knowledge Center RAG) · Sector Packs (ferroviaire, …)                            │
└─────────────────────────────────────────┬──────────────────────────────────────────────────────────────┘
                                          ▼
       Unity Catalog : twin_scenes, twin_nodes, twin_commands, twin_runs, twin_kpi, twin_calibrations, données métier
```

---

## 3. La boucle d'interaction IA ↔ conception 3D ↔ simulation

Une demande suit toujours la même boucle en huit temps. Chaque temps a un **artefact** visible dans le Studio.

| # | Temps | Qui | Artefact | Ce que l'utilisateur voit en 3D |
|---|---|---|---|---|
| 1 | Intention | utilisateur → HAKIM | demande en langage naturel, éventuellement avec une sélection 3D | objets sélectionnés en surbrillance mauve |
| 2 | Plan | HAKIM → @chef-jumeau-physique | plan d'actions (étapes, agents, outils) | carte de plan dans le panneau HAKIM |
| 3 | Conception | @scene | **branche de scène** + liste de commandes | objets ajoutés en vert translucide, modifiés en orange, supprimés en rouge barré (« diff 3D ») |
| 4 | Contrôle | Validator + @gouvernance | rapport de validation (collisions, connexions, capacités, provenance) | erreurs ancrées sur les objets fautifs |
| 5 | Validation | humain | accepter / modifier / refuser la branche | bascule avant / après |
| 6 | Simulation | @simulation → SimRunner | runs (scénarios × graines), KPI, événements | lecture animée : flux, files, densités, états, alertes |
| 7 | Analyse | @analyste-impact (+ @optimiseur) | comparaison, recommandation **brouillon** avec preuves | vue côte à côte A/B, carte de chaleur des écarts |
| 8 | Décision | humain via HAKIM | décision tracée (Centre de décisions V3) | scène de référence mise à jour, lien vers la décision |

La boucle peut s'arrêter à n'importe quel temps (simple question, simple conception, simple simulation).

### 3.1 Séquence type

```mermaid
sequenceDiagram
  actor U as Utilisateur
  participant UI as Studio 3D
  participant H as HAKIM
  participant C as @chef-jumeau-physique
  participant S as @scene
  participant M as @simulation
  participant A as @analyste-impact
  participant K as Twin Core
  U->>UI: sélectionne l'escalier E2 + "que se passe-t-il s'il tombe en panne à 8h ?"
  UI->>H: event {select:[E2], text}
  H->>C: demander_a_equipe(plan)
  C->>M: scenario.create(base=S0, perturbation=panne(E2, 08:00))
  M->>K: sim.run(scénarios=[S0,S1], graines=20)
  K-->>M: run_id, KPI, événements
  M-->>UI: trames de lecture (via HAKIM)
  C->>A: expliquer(run_id)
  A-->>H: synthèse + chiffres cités (run, graine, calibration)
  H-->>U: réponse + "voulez-vous tester les leviers ?"
```

---

## 4. Quatre façons d'interagir

| Mode | Exemple | Mécanisme |
|---|---|---|
| **Conversation** | « Ajoute un deuxième escalier côté quai B » | HAKIM → @scene → commandes `scene.add_node` + `scene.connect` dans une branche |
| **Manipulation directe** | l'utilisateur déplace un objet à la souris, modifie une propriété dans le panneau | l'UI émet la **même commande typée** que l'IA ; aucune différence de traitement |
| **Mixte (sélection + langage)** | sélection d'une zone + « pourquoi c'est rouge ? » | la sélection est passée en contexte à l'agent (ids des nœuds, état, mesures) |
| **Guidé** | après un run, HAKIM propose « Tester l'unité multiple ? » | suggestions calculées à partir des leviers du Sector Pack |

Point clé : **l'IA et l'humain parlent le même langage de commandes**. Le journal `twin_commands` mélange donc les deux, avec l'auteur (agent ou personne) et la demande d'origine.

---

## 5. Le Scene Graph (générique)

Le noyau ne connaît que des concepts génériques ; le vocabulaire métier vient du Sector Pack (D04, D07).

| Concept générique | Rôle | Exemple ferroviaire (pack SP-F) | Exemple POC aiguillage |
|---|---|---|---|
| `zone` | espace avec capacité / surface | quai, hall, passerelle | — |
| `connector` | lien entre zones avec débit | escalier, couloir, escalier mécanique | — |
| `source` / `sink` | génère / absorbe des entités | entrée de gare, train au départ | — |
| `transporter` | ressource planifiée qui embarque / débarque | train, unité multiple | — |
| `equipment` | objet physique avec état et dégradation | valideur, escalier mécanique | moteur, réducteur, lames |
| `sensor` | mesure liée à un équipement | compteur, caméra de comptage | TT-01, VT-01 |
| `mechanism` | liaison cinématique entre équipements | — | pignon → roue → crémaillère → lames |

Extrait (simplifié) :

```json
{
  "scene_id": "aig-01", "version": 7, "branch": "main", "pack": "ferroviaire@1.0",
  "nodes": [
    {"id": "motor", "type": "equipment", "template": "electric_motor",
     "transform": {"p": [-0.36, 0.185, -0.12], "r": [0, 0, 0]},
     "props": {"rated_power_kw": {"v": 0.75, "src": {"doc": "FT-MCE-01.pdf", "page": 3, "conf": 0.92, "status": "à valider"}}},
     "behaviors": ["thermal_first_order", "wear_per_cycle"]},
    {"id": "TT-01", "type": "sensor", "attached_to": "motor", "measure": "temperature", "unit": "°C", "binding": "uc:iot.measures?sensor=TT-01"}
  ],
  "links": [{"from": "p1", "to": "g2", "kind": "gear_mesh", "ratio": 3.0}],
  "rules": ["no_collision", "connected_graph", "capacity_positive"]
}
```

Chaque propriété porte sa **provenance** (document, page, confiance, statut) : c'est la préparation du Knowledge Center RAG (D06).

---

## 6. Le contrat de commandes typées

Toute modification passe par le Command Engine. Une commande est **validée** (schéma + règles), **appliquée dans une branche**, **journalisée** et possède une **commande inverse**.

| Famille | Commandes | Écrit ? | Qui peut l'émettre |
|---|---|---|---|
| Scène | `scene.add_node`, `scene.update_prop`, `scene.move`, `scene.connect`, `scene.delete`, `scene.apply_template` | branche | @scene, humain |
| Versions | `scene.branch`, `scene.diff`, `scene.merge`, `scene.revert` | branche / référence | merge : **HAKIM après confirmation humaine** |
| Simulation | `scenario.create`, `sim.run`, `sim.compare` | résultats de runs | @simulation, humain |
| Optimisation | `optimize.grid`, `optimize.pareto` | résultats | @optimiseur |
| Calibration | `calib.propose`, `calib.validate` | brouillon / validée | propose : @simulation ; validate : humain |
| Synchronisation | `twin.link`, `twin.drift`, `twin.publish` (V5) | liens / publication | publish : HAKIM après confirmation |
| Connaissance | `knowledge.search`, `knowledge.extract` | non (propositions) | @scene |

Exemple d'une commande émise par l'IA :

```json
{"cmd": "scene.add_node", "branch": "demande-1842", "author": "agent:@scene", "request_id": "req-1842",
 "args": {"type": "connector", "template": "stair_fixed", "between": ["hall", "quai_B"], "props": {"width_m": 2.4}},
 "justification": "réduire la densité du quai B à l'arrivée du train de 8h04"}
```

Réponse du moteur : `ok` + diff, ou `rejected` + motifs (ex. « collision avec l'abri A3 », « largeur hors gabarit du pack »). L'agent doit corriger sa proposition ; il ne peut pas contourner le Validator.

---

## 7. La simulation et son affichage

### 7.1 Deux familles de comportements dans un même noyau

| Famille | Utilité | Moteur | Exemple |
|---|---|---|---|
| **Flux** (événements discrets) | voyageurs, marchandises, véhicules, files | Kernel flux (prototype v1 validé : JS = Python, 0 écart) | gare d'Argenteuil, scénarios S0-S6 |
| **États et dégradation** | santé des équipements, maintenance prédictive | Kernel états (modèles thermiques, usure par cycle, risque) | POC aiguillage : santé, risque 30 j, durée de vie résiduelle |

Les deux familles partagent le même Scene Graph, les mêmes runs et le même affichage. Une perturbation d'équipement (panne d'escalier) peut ainsi alimenter une simulation de flux.

### 7.2 Exécution

* `sim.run` reçoit : branche de scène, scénario, liste de graines, version de calibration.
* SimRunner local pour les runs courts (prototype : 2,3 ms par run), **Job serverless** asynchrone pour les campagnes longues (limite de délégation de 6 échanges / 120 s de l'Orchestrator).
* Sorties : séries temporelles, événements, KPI, journal ; stockés dans `twin_runs` / `twin_kpi`.

### 7.3 Lecture en 3D (côté navigateur)

Python n'envoie **pas** l'animation image par image : il envoie une fois les trames compactes du run (pas de temps, états, positions agrégées), et le navigateur les rejoue à 60 images/s. Les échanges Streamlit restent ainsi rares.

Couches activables : états (vert / orange / rouge), flux (particules), densité (carte de chaleur au sol), files d'attente, alertes, différence A/B.

---

## 8. Rôle de chaque agent, illustré

| Agent | Exemple de demande traitée | Outils |
|---|---|---|
| HAKIM | point d'entrée, plan, confirmation, synthèse | `demander_a_equipe`, écritures confirmées |
| @chef-jumeau-physique | découpe « tester la panne + proposer des leviers » en 3 tâches | délégation |
| @scene | « génère la gare à partir du référentiel et du plan PDF » | `scene.*`, `knowledge.*` |
| @simulation | « compare S0 et S1 sur 20 graines » | `scenario.*`, `sim.*`, `calib.propose` |
| @optimiseur | « meilleur compromis densité / coût » | `optimize.*` |
| @analyste-impact | « explique pourquoi le quai B dépasse 3 pers./m² » | lecture runs, rapports, `decision.draft` |
| @sync | « l'escalier E2 réel est-il en panne ? » (V5) | `twin.link`, `twin.drift` |
| @decouverte · @architecte · @builder · @gouvernance | données sources, rattachement au domaine, déploiement de l'équipe, contrôles | agents système permanents (inchangés) |

Exemple de réponse attendue de l'IA (forme imposée) :

> Sur 20 graines, la panne de l'escalier E2 à 8h00 fait passer la densité maximale du quai B de 2,1 à **3,4 pers./m²** (run `r-5521`, calibration `c-03` *non validée*). 1 297 voyageurs restent à quai. Je vous propose de tester deux leviers : information de report (S2) et unité multiple (S4). Les seuils de densité sont des hypothèses à valider.

---

## 9. Écrans du Digital Twin Studio (option A)

| Zone | Contenu |
|---|---|
| Viewport 3D (≥ 75 % de l'écran) | scène, sélection, vue éclatée, couches, diff, lecture des runs |
| Arborescence (gauche, repliable) | nœuds par type, recherche, filtre par état |
| Propriétés / KPI (droite, repliable) | propriétés avec provenance, mesures, santé, KPI du run |
| Timeline (bas) | lecture, vitesse, marqueurs d'événements, comparaison A/B |
| Panneau HAKIM (ancré) | conversation, plan, cartes de validation (accepter / refuser une branche) |
| Barre de branches | référence, branches en cours, auteur, statut |

---

## 10. Garde-fous

1. L'IA n'écrit que dans des **branches** ; la fusion vers la référence exige une confirmation humaine (règle du 27/11 : écritures confirmées par HAKIM).
2. **Validator obligatoire** : schéma, règles du pack (gabarits, capacités, connexions, collisions).
3. **Traçabilité** : chaque commande et chaque run sont liés à la demande, à l'agent, à la personne, à la version de scène et de calibration.
4. **Hypothèses visibles** : toute valeur non validée est affichée comme telle dans la 3D et dans les réponses.
5. **Provenance documentaire** : aucune propriété extraite d'un document n'entre dans la référence sans validation.
6. **Pas de recalibrage automatique** : une calibration reste un brouillon jusqu'à validation (D08).
7. **Autonomie** : N2 maximum pour l'équipe, N3 pour HAKIM ; contrôles @gouvernance avant mise en service de l'équipe.
8. **Sécurité** : plans et données sensibles soumis aux droits Unity Catalog ; filtrage par habilitation.

---

## 11. Données (Unity Catalog, `dataops_dev.ai_studio`, préfixe `twin_` — à valider, Q3)

| Table | Grain | Contenu principal |
|---|---|---|
| `twin_scenes` | 1 ligne par version de scène | scene_id, branche, version, pack, JSON, auteur, statut |
| `twin_nodes` | 1 ligne par nœud et version | id, type, template, transform, propriétés, provenance |
| `twin_commands` | 1 ligne par commande | commande, arguments, auteur (agent / personne), demande, résultat, inverse |
| `twin_runs` | 1 ligne par run | scénario, graine, branche, calibration, durée, statut |
| `twin_kpi` | 1 ligne par run × KPI | valeur, unité, seuil appliqué |
| `twin_calibrations` | 1 ligne par calibration | paramètres, jeu de données, erreur, run MLflow, statut |
| `twin_links` (V5) | 1 ligne par lien jumeau ↔ réel | nœud, source de données, fréquence, dernière valeur |

---

## 12. Deux cas de démonstration

| | POC aiguillage (équipement) | Gare d'Argenteuil (flux) |
|---|---|---|
| Échelle | un actif et son mécanisme | un site et ses voyageurs |
| Comportements | thermique, vibrations, usure, risque, durée de vie | arrivées, transits, embarquement, densités |
| Interaction IA type | « pourquoi la santé baisse ? » → explication par les règles + action de maintenance | « tester la panne d'escalier » → scénarios, comparaison, leviers |
| Données | synthétiques | réelles (UIC 87381848, 16,8 M voyageurs 2025) + hypothèses |
| Statut | maquette HTML livrée | prototype de moteur v1 vérifié |

---

## 13. Mise en œuvre (rappel de l'étude v2)

| Version | Contenu | Charge |
|---|---|---|
| V3 | P0 spike 3D (composant Three.js dans Streamlit, échanges Python ↔ JS, lecture de trames) | 6 j-h |
| V4 | P1 Scene Graph · P2 générateur + KnowledgeProvider · P3 équipe Team Builder + outils · P4 moteur + calibrage · P5 scénarios · P6 Studio · SP-F pack ferroviaire | 103 j-h |
| V5 | P7 synchronisation et apprentissage continu | 14 j-h |
| V6 | P8 NVIDIA (OpenUSD, Omniverse) | 10 j-h |

Premier incrément proposé (option A) : socle de composant riche + page `views/jumeaux.py` avec la maquette d'aiguillage branchée sur un état Python et sur HAKIM (3 à 5 j-h, inclus dans P0/P6).

---

## 14. Questions ouvertes

1. Valider la séparation « l'IA propose des commandes, le moteur calcule » comme principe non négociable.
2. Valider le modèle de branches (l'IA ne touche jamais la référence).
3. Choisir le premier cas pour la page Studio : aiguillage (équipement) ou gare d'Argenteuil (flux).
4. Source des mesures IoT réelles pour l'aiguillage (table, fréquence) — sinon données synthétiques.
5. Validation des tables `twin_*` dans `dataops_dev.ai_studio` (Q3 de l'étude).
6. Dépôt de Three.js r160 dans le dépôt (le calcul n'a pas d'accès internet).
