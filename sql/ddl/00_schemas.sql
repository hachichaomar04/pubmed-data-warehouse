-- =============================================================================
-- 00_schemas.sql — Layers of the PubMed data warehouse
-- staging : raw landing (1 table per XML entity, text columns)
-- core    : cleaned, typed, deduplicated entities (built by transformations)
-- mart    : dimensional model exposed to Power BI
-- meta    : ETL audit and data-quality log
-- ref     : static reference data (seeds versioned in Git)
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS staging;
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS mart;
CREATE SCHEMA IF NOT EXISTS meta;
CREATE SCHEMA IF NOT EXISTS ref;

COMMENT ON SCHEMA staging IS 'Raw landing zone: one table per PubMed XML entity, no business rules';
COMMENT ON SCHEMA core    IS 'Cleaned, typed and deduplicated entities (3NF)';
COMMENT ON SCHEMA mart    IS 'Dimensional model (fact constellation) and role-playing views for BI';
COMMENT ON SCHEMA meta    IS 'ETL runs, file-level load log and data-quality checks';
COMMENT ON SCHEMA ref     IS 'Static reference data loaded from versioned seed files';
