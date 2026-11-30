-- V1 L5 (OPT-13) : artefacts partagés entre espaces et Workspaces (tables, cartes, graphiques, rapports, découvertes).
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.shared_artifacts (
  artifact_id STRING NOT NULL COMMENT 'Identifiant (A-...)',
  kind STRING COMMENT 'decouverte | table | carte | graphique | rapport | skill',
  title STRING COMMENT 'Titre',
  workspace_key STRING COMMENT 'Workspace de partage (type:id) ; vide = privé',
  visibility STRING COMMENT 'prive | workspace | entreprise',
  owner STRING COMMENT 'Auteur (identité humaine)',
  nature STRING COMMENT 'reel | hypothese | mixte (FB16)',
  source_ref STRING COMMENT 'Origine (plan, conversation, page)',
  payload_json STRING COMMENT 'Contenu résumé (jamais de lignes de données brutes)',
  created_at TIMESTAMP COMMENT 'Instant UTC',
  CONSTRAINT shared_artifacts_pk PRIMARY KEY (artifact_id)
) COMMENT 'Artefacts partagés DISCOVERY (grain : 1 ligne par artefact)';
