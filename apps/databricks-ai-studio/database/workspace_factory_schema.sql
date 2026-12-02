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
