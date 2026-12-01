-- V1 L9 (FB17, FB62) : Action Center — actions rattachées à une décision, niveaux N0-N3, missions.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.actions (
  action_id STRING NOT NULL, mission_id STRING, decision_id STRING, kind STRING NOT NULL, level STRING NOT NULL,
  title STRING NOT NULL, status STRING NOT NULL, payload_json STRING, result_json STRING, error STRING,
  requested_by STRING NOT NULL, workspace_key STRING, created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP,
  executed_at TIMESTAMP, trace_json STRING);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.action_missions (
  mission_id STRING NOT NULL, decision_id STRING NOT NULL, title STRING NOT NULL, objective STRING,
  status STRING NOT NULL, owner STRING NOT NULL, workspace_key STRING, created_at TIMESTAMP NOT NULL,
  updated_at TIMESTAMP);
