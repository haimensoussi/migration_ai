-- V1.1 L11 : Workspace Factory — manifestes versionnés, état courant et journal. Données techniques uniquement
-- (Zero Data Ingestion : aucun contenu métier). Script NON exécuté par le développement : création à valider.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.wf_manifests (
  workspace_id STRING NOT NULL COMMENT 'Workspace V1.1 (ws-...)',
  revision INT NOT NULL COMMENT 'Révision du manifeste (1, 2, ...) ; chaque révision est un snapshot',
  manifest_json STRING COMMENT 'Manifeste complet (JSON)',
  fingerprint STRING COMMENT 'Empreinte du contenu hors révision',
  created_by STRING COMMENT 'Auteur ou validateur',
  created_at TIMESTAMP COMMENT 'Instant UTC',
  CONSTRAINT wf_manifests_pk PRIMARY KEY (workspace_id, revision)
) COMMENT 'Manifestes de Workspace versionnés (grain : 1 ligne par Workspace et révision)';

CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.wf_workspaces (
  workspace_id STRING NOT NULL COMMENT 'Workspace V1.1',
  name STRING COMMENT 'Nom du Workspace',
  domain STRING COMMENT 'Domaine métier',
  current_revision INT COMMENT 'Révision courante du manifeste',
  status STRING COMMENT 'actif | archive',
  updated_at TIMESTAMP COMMENT 'Instant UTC de la dernière modification',
  CONSTRAINT wf_workspaces_pk PRIMARY KEY (workspace_id)
) COMMENT 'État courant des Workspaces V1.1 (grain : 1 ligne par Workspace)';

CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.wf_journal (
  event_id STRING NOT NULL COMMENT 'Identifiant d''événement',
  workspace_id STRING COMMENT 'Workspace concerné',
  revision INT COMMENT 'Révision résultante',
  action STRING COMMENT 'create | activate | deactivate | archive | restore | repair | upgrade | rollback | ...',
  detail STRING COMMENT 'Détail (capacité, validateur, motif)',
  at TIMESTAMP COMMENT 'Instant UTC',
  CONSTRAINT wf_journal_pk PRIMARY KEY (event_id)
) COMMENT 'Journal du cycle de vie des Workspaces V1.1 (grain : 1 ligne par événement)';

-- V1.1 I5c (S64) : registre des KPI. Définitions seules (aucune valeur métier stockée : calcul à la lecture,
-- avec les droits de l'utilisateur). Aucun seuil : un seuil n'existe qu'après validation métier.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.wf_kpi_registry (
  workspace_id STRING NOT NULL COMMENT 'Workspace V1.1',
  kpi_id STRING NOT NULL COMMENT 'Identifiant du KPI candidat (nb_<table>, ...)',
  org_ref STRING COMMENT 'Organisation liée ayant proposé le KPI (eia_architectures.arch_id)',
  label STRING COMMENT 'Libellé',
  unit STRING COMMENT 'Unité',
  direction STRING COMMENT 'Sens favorable proposé (à valider)',
  table_name STRING COMMENT 'Table source (catalogue.schéma.table)',
  formula STRING COMMENT 'Définition en langage naturel',
  sql_text STRING COMMENT 'Requête de la série mensuelle ({alias} = table source)',
  grain STRING COMMENT 'Grain temporel (mois)',
  previsible BOOLEAN COMMENT 'Historique suffisant pour une prévision',
  status STRING NOT NULL COMMENT 'a_valider | valide | retire (décision du responsable métier)',
  created_by STRING COMMENT 'Utilisateur ayant lié l''organisation',
  created_at TIMESTAMP COMMENT 'Instant UTC',
  updated_at TIMESTAMP COMMENT 'Instant UTC de la dernière mise à jour de la définition',
  validated_by STRING COMMENT 'Responsable métier ayant validé',
  validated_at TIMESTAMP,
  CONSTRAINT wf_kpi_registry_pk PRIMARY KEY (workspace_id, kpi_id)
) COMMENT 'Registre des KPI des Workspaces V1.1 (grain : 1 ligne par Workspace et KPI)';
