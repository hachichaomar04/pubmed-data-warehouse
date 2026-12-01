-- =============================================================================
-- 01_meta.sql — ETL audit and data-quality log
-- =============================================================================

CREATE TABLE IF NOT EXISTS meta.etl_run (
    run_id        integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    started_at    timestamptz NOT NULL DEFAULT now(),
    finished_at   timestamptz,
    status        text        NOT NULL DEFAULT 'running'
                  CHECK (status IN ('running', 'success', 'failed')),
    row_counts    jsonb,
    error_message text
);
COMMENT ON TABLE meta.etl_run IS 'One row per ETL execution';

CREATE TABLE IF NOT EXISTS meta.etl_file_log (
    run_id        integer NOT NULL REFERENCES meta.etl_run (run_id) ON DELETE CASCADE,
    file_name     text    NOT NULL,
    status        text    NOT NULL CHECK (status IN ('valid', 'repaired', 'quarantined')),
    repair_rules  text,
    nb_articles   integer NOT NULL DEFAULT 0,
    nb_skipped_book_articles integer NOT NULL DEFAULT 0,   -- <PubmedBookArticle>, out of V1 scope
    pmids         text,
    error_message text,
    PRIMARY KEY (run_id, file_name)
);
-- Upgrade path for databases created before this column existed
ALTER TABLE meta.etl_file_log ADD COLUMN IF NOT EXISTS nb_skipped_book_articles integer NOT NULL DEFAULT 0;

COMMENT ON TABLE meta.etl_file_log IS 'One row per source file per run: valid / repaired / quarantined';

CREATE TABLE IF NOT EXISTS meta.dq_check_result (
    run_id      integer NOT NULL REFERENCES meta.etl_run (run_id) ON DELETE CASCADE,
    check_name  text    NOT NULL,
    layer       text    NOT NULL,
    expected    numeric,
    actual      numeric,
    passed      boolean NOT NULL,
    details     text,
    checked_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (run_id, check_name)
);
COMMENT ON TABLE meta.dq_check_result IS 'Data-quality checks (reconciliation, uniqueness, referential integrity)';
