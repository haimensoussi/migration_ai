-- V1 L8 : rattachement des agents (Workspace, collections du Knowledge Center) et suivi des réutilisations.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.agent_extensions (
  agent_id STRING NOT NULL, workspace_key STRING, collections STRING, updated_by STRING NOT NULL,
  updated_at TIMESTAMP NOT NULL);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.marketplace_reuse (
  reuse_id STRING NOT NULL, item_kind STRING NOT NULL, item_id STRING NOT NULL, used_by STRING NOT NULL,
  workspace_key STRING, target_id STRING, used_at TIMESTAMP NOT NULL);
