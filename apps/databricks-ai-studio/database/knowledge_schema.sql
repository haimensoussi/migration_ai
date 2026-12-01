-- V1 L7a : Knowledge Center (collections, documents, passages). Lus et écrits par le compte de service de l'App ;
-- chaque lecture filtre les collections visibles par l'utilisateur (KC5). kc_chunks : source Delta Sync de l'index.
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.kc_collections (
  collection_id STRING NOT NULL, name STRING NOT NULL, description STRING, workspace_key STRING,
  visibility STRING NOT NULL, owner STRING NOT NULL, status STRING NOT NULL,
  created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP NOT NULL);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.kc_documents (
  doc_id STRING NOT NULL, collection_id STRING NOT NULL, file_name STRING NOT NULL, path STRING NOT NULL,
  format STRING NOT NULL, size_bytes BIGINT, sha256 STRING, status STRING NOT NULL, chunks INT, error STRING,
  uploaded_by STRING NOT NULL, created_at TIMESTAMP NOT NULL, updated_at TIMESTAMP NOT NULL);
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.kc_chunks (
  chunk_id STRING NOT NULL, doc_id STRING NOT NULL, collection_id STRING NOT NULL, file_name STRING NOT NULL,
  location STRING, chunk_no INT NOT NULL, content STRING NOT NULL, updated_at TIMESTAMP NOT NULL)
  TBLPROPERTIES (delta.enableChangeDataFeed = true);

-- V1 L7b : évaluations du jeu de référence RAG (métriques et détail par cas).
CREATE TABLE IF NOT EXISTS dataops_dev.ai_studio.kc_evaluations (
  run_id STRING NOT NULL, set_name STRING NOT NULL, collections STRING, engine STRING, metrics STRING, cases STRING,
  run_by STRING NOT NULL, run_at TIMESTAMP NOT NULL);
