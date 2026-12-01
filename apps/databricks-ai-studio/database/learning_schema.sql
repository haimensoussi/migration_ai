-- V1 L10 (FB18) : Learning Center — enseignements (prévu / réalisé), validation, mémoire par Workspace, réutilisations.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.lessons (
  lesson_id STRING NOT NULL, source_kind STRING NOT NULL, source_id STRING NOT NULL, title STRING NOT NULL,
  constat STRING, enseignement STRING NOT NULL, kind STRING NOT NULL, scope STRING NOT NULL, workspace_key STRING,
  status STRING NOT NULL, bilan_json STRING, proposed_by STRING NOT NULL, validated_by STRING, decision_comment STRING,
  version INT, created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP, validated_at TIMESTAMP);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.lesson_reuse (
  reuse_id STRING NOT NULL, lesson_id STRING NOT NULL, used_by STRING NOT NULL, context STRING, workspace_key STRING,
  used_at TIMESTAMP NOT NULL);
