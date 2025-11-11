-- Suggested DB Structure for Ontology Storage (Schemas, Tables, Columns)
-- This structure supports saving multiple tables (with columns, keys, etc.) for a schema in one go.
-- Removes versioning for now, focuses on upsert and queryability.

-- Option 1: Keep as single JSONB per schema (current approach, but clarify usage)
CREATE TABLE kue.t_data_source_ontology (
    id SERIAL PRIMARY KEY,
    data_source_code VARCHAR(64) NOT NULL,
    schema_name VARCHAR(128) NOT NULL,
    tables JSONB NOT NULL, -- stores list of tables with columns, keys, etc.
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    schema_description VARCHAR(256),
    version INT NOT NULL DEFAULT 1,
    is_active BOOLEAN DEFAULT TRUE,
    CONSTRAINT t_data_source_ontology_unique_code_schema UNIQUE (data_source_code, schema_name)
);

-- Option 2: Normalize tables and columns for better queryability (recommended for analytics, filtering, etc.)
-- This approach allows direct querying/filtering on tables/columns, but requires more joins and upserts.

-- Table for schemas
CREATE TABLE kue.t_data_source_ontology_schema (
    id SERIAL PRIMARY KEY,
    data_source_code VARCHAR(64) NOT NULL,
    schema_name VARCHAR(128) NOT NULL,
    description VARCHAR(256),
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    is_active BOOLEAN DEFAULT TRUE,
    is_deleted_json BOOLEAN DEFAULT FALSE,
    CONSTRAINT t_data_source_ontology_schema_unique UNIQUE (data_source_code, schema_name)
);

-- Table for tables
CREATE TABLE kue.t_data_source_ontology_table (
    id SERIAL PRIMARY KEY,
    schema_id INT NOT NULL REFERENCES kue.t_data_source_ontology_schema(id) ON DELETE CASCADE,
    table_name VARCHAR(128) NOT NULL,
    description VARCHAR(256),
    is_new BOOLEAN DEFAULT TRUE,
    is_deleted BOOLEAN DEFAULT FALSE
);

-- Table for columns
CREATE TABLE kue.t_data_source_ontology_column (
    id SERIAL PRIMARY KEY,
    table_id INT NOT NULL REFERENCES kue.t_data_source_ontology_table(id) ON DELETE CASCADE,
    column_name VARCHAR(128) NOT NULL,
    data_type VARCHAR(64),
    description VARCHAR(256),
    is_new BOOLEAN DEFAULT TRUE,
    is_deleted BOOLEAN DEFAULT FALSE
);

-- Table for keys (primary, unique, foreign, indexes)
CREATE TABLE kue.t_data_source_ontology_key (
    id SERIAL PRIMARY KEY,
    table_id INT NOT NULL REFERENCES kue.t_data_source_ontology_table(id) ON DELETE CASCADE,
    key_type VARCHAR(32), -- 'primary', 'unique', 'foreign', 'index'
    key_name VARCHAR(128),
    columns JSONB, -- list of column names
    foreign_table_schema VARCHAR(128),
    foreign_table_name VARCHAR(128),
    foreign_column_name VARCHAR(128)
);

-- Foreign key for data_source_code
ALTER TABLE kue.t_data_source_ontology_schema
    ADD CONSTRAINT t_data_source_ontology_schema_data_source_code_fkey
    FOREIGN KEY (data_source_code) REFERENCES kue.t_db_data_source(data_source_code) ON DELETE CASCADE;

-- Notes:
-- - Option 1 (single JSONB) is simple, fast for upserts, but harder to query/filter individual tables/columns.
-- - Option 2 (normalized) is best for analytics, filtering, and future extensibility, but requires more complex upsert logic.
-- - You can choose Option 1 for MVP, and migrate to Option 2 if you need more query power.
-- - For Option 1, keep the JSON structure as you have, and upsert the full list of tables for a schema.
-- - For Option 2, upsert schemas, then tables, then columns/keys as needed.

-- Please review and choose the structure that best fits your needs.
