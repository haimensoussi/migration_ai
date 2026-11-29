-- V1 L2 (FB25) : Project Workspaces (Enterprise = organizations, Domain = domains).
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.project_workspaces (
  project_id STRING NOT NULL COMMENT 'Identifiant du Project Workspace (prj_...)',
  domain_id STRING NOT NULL COMMENT 'Domain Workspace parent (domains.domain_id)',
  name STRING NOT NULL COMMENT 'Nom du Project (unique dans le domaine)',
  description STRING COMMENT 'Objet du Project',
  owner STRING COMMENT 'Propriétaire (créateur) : accès au Project sans habilitation supplémentaire',
  status STRING COMMENT 'actif | archive',
  created_by STRING COMMENT 'Auteur de la création',
  created_at TIMESTAMP COMMENT 'Instant UTC de création',
  updated_at TIMESTAMP COMMENT 'Instant UTC de la dernière modification',
  CONSTRAINT project_workspaces_pk PRIMARY KEY (project_id)
) COMMENT 'Project Workspaces DISCOVERY (grain : 1 ligne par Project)';
