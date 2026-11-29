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

-- V0.3 : référentiel des connexions (Configurer -> Tester -> Valider -> Activer -> Superviser).
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.provider_connections (
  connection_id STRING NOT NULL COMMENT 'Identifiant de la connexion (cx_...)',
  workspace_id STRING COMMENT 'Workspace DISCOVERY associé (default = global)',
  technology STRING COMMENT 'Technologie : databricks, openai, azure_openai, nvidia_nim, power_automate, entra_id...',
  config_json STRING COMMENT 'Paramètres (endpoint, port, protocole, version API, auth, références de secrets, ressources, dernier test) ; aucune valeur secrète',
  status STRING COMMENT 'configuree | testee | en_echec | validee | activee | desactivee',
  enabled BOOLEAN COMMENT 'Connexion active (utilisée par les Providers)',
  updated_by STRING COMMENT 'Administrateur auteur de la dernière modification',
  updated_at TIMESTAMP COMMENT 'Instant UTC de la dernière modification',
  CONSTRAINT provider_connections_pk PRIMARY KEY (connection_id)
) COMMENT 'Référentiel des connexions DISCOVERY (grain : 1 ligne par connexion)';
