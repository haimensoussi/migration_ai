# Préparation du commit DISCOVERY — migration React / FastAPI

Statut : préparation uniquement. Aucun commit, push, changement de branche ou indexation effectué.
Branche observée : main. Avant cette fiche : 80 fichiers modifiés dans le dépôt.
Les chemins ci-dessous sont relatifs à apps/databricks-ai-studio/.

## Message proposé

feat(discovery): migrer les interfaces Streamlit vers React et FastAPI

* Exposer les services Python existants via les routes de migration FastAPI.
* Ajouter les interfaces Maker Studio, Team Builder / EIA Factory, Missions,
  Alertes, validation des publications, Politiques et Providers.
* Relier les routes React à la navigation dynamique et au hub Maker Studio.
* Conserver les décisions humaines explicites et les contrôles métier côté Python.
* Ajouter les tests API de migration et adapter les tests de navigation.
* Conserver les sources Streamlit ; ne pas présenter les capacités réservées
  ni Assessment comme des fonctionnalités implémentées.

Validation antérieure dans cette conversation : 1271 tests Python réussis,
37 ignorés, 10 avertissements. Build TypeScript/Vite et recette navigateur
non réalisés. La parité complète n'est pas certifiée.

## Lot final de migration : sélection explicite

* react_poc/api/migration_routes.py
* react_poc/api/main.py
* react_poc/api/navigation.py
* react_poc/api/platform_routes.py
* react_poc/web/src/App.tsx
* react_poc/web/src/components/common/kit.tsx
* react_poc/web/src/pages/MakerPages.tsx
* react_poc/web/src/pages/OpsPages.tsx
* react_poc/web/src/pages/TeamPages.tsx
* react_poc/web/src/pages/PlatformPages.tsx
* tests/test_discovery_migration_api.py
* tests/test_discovery_platform_api.py
* tests/test_discovery_web_static.py

Cette liste décrit le lot final, pas un commit autonome garanti : le diff Git
montre que react_poc/api/main.py est lui-même un fichier entièrement ajouté.
Il faut inclure le socle React/FastAPI ou le commiter auparavant.

## Prérequis du socle à examiner avant sélection définitive

* Sources et configuration de react_poc/ : API host/hakim, lanceur, point
  d'entrée frontend, composants, pages, utilitaires et configuration de build.
* requirements.txt : ajout de FastAPI et uvicorn, observé dans le diff.
* app.yaml : lanceur commun React/Streamlit, observé dans le diff.
* Modules ui.denf_pages et ui.denf_mesh utilisés par l'API : vérifier qu'ils
  sont déjà suivis ou inclus dans un commit préalable, avec leurs dépendances.
* Tests et documentation du socle React : sélectionner après revue des diffs.

Ne pas sélectionner aveuglément tout le dépôt. La liste complète des 80 fichiers
n'a pas été exposée par le résumé de statut ; la sélection du socle reste à revoir.
Ne pas inclure node_modules, caches, secrets ni sorties de build sans décision explicite.

## Hors périmètre par défaut

Les modifications suivantes, visibles dans le diff, concernent d'autres travaux :

* backend/factory/cockpits.py : agrégats de monitoring.
* backend/factory/workflows.py : instrumentation des exécutions.
* backend/runtime/metering.py : métriques de workflows.
* scripts/installer_discovery_local.ps1 : installation locale / POC Streamlit.

Ne pas les supprimer ni les réinitialiser. Vérifier néanmoins les dépendances
avant toute exclusion définitive. Les autres modifications antérieures de views/,
ui/ et tests/ ne sont pas automatiquement incluses dans ce lot.

## Contrôles avant création du commit

* Revoir les diffs exacts des fichiers sélectionnés et leurs dépendances.
* Construire TypeScript/Vite dans un environnement avec Node/npm.
* Faire une recette navigateur : droits, erreurs, confirmations, passage entre
  équipes/connexions, conception et test des équipes, publication et refus.
* Vérifier la charte visuelle, notamment les boutons variant="danger" : leur
  nom ne prouve pas leur couleur et aucune recette visuelle n'a été faite.
* Garder explicite l'écart connu : mentions @agent du chat de test non migrées.
* Relancer les tests sur le périmètre exact du commit, et non uniquement sur
  l'arbre de travail incluant les modifications hors périmètre.

## Limites de cette préparation

Le dossier est géré par les API Git Databricks ; le Git CLI est indisponible.
L'opération API de commit disponible publie également les changements. Elle n'a
pas été appelée : préparer le commit n'autorise ni à le créer ni à le pousser.
Cette fiche est un livrable de préparation ; son inclusion dans le commit est optionnelle.
