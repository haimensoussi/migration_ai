-- V0.3 (lot V3-01) : profils de Providers par Workspace. Références de secrets seulement, jamais de valeurs.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.provider_profiles (
  workspace_id STRING NOT NULL COMMENT 'Workspace DISCOVERY (tenant, domaine ou projet)',
  providers_json STRING COMMENT 'Famille -> Provider retenu (JSON)',
  models_json STRING COMMENT 'llm | embedding -> fournisseur:modèle (JSON)',
  secrets_json STRING COMMENT 'Connexion -> référence de secret env:NOM ou secret:scope/clé (JSON, aucune valeur)',
  updated_by STRING COMMENT 'Administrateur auteur de la dernière modification',
  updated_at TIMESTAMP COMMENT 'Instant UTC de la dernière modification',
  CONSTRAINT provider_profiles_pk PRIMARY KEY (workspace_id)
) COMMENT 'Profils de Providers par Workspace (grain : 1 ligne par Workspace)';
