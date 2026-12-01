-- =============================================================================
-- 06_meta_views.sql — Audit views of the latest successful run (Power BI page
-- "Qualité des données"). Always point to the last run: no filter to maintain.
-- =============================================================================

CREATE OR REPLACE VIEW meta.vue_last_run AS
SELECT run_id, started_at, finished_at,
       round(extract(epoch FROM finished_at - started_at)::numeric, 1) AS duration_seconds,
       status
FROM   meta.etl_run
WHERE  run_id = (SELECT max(run_id) FROM meta.etl_run WHERE status = 'success');
COMMENT ON VIEW meta.vue_last_run IS 'Latest successful ETL run';

CREATE OR REPLACE VIEW meta.vue_dq_last_run AS
SELECT d.check_name, d.layer, d.expected, d.actual, d.passed,
       CASE WHEN d.passed THEN 'PASS' ELSE 'FAIL' END AS result,
       d.details
FROM   meta.dq_check_result d
WHERE  d.run_id = (SELECT run_id FROM meta.vue_last_run);
COMMENT ON VIEW meta.vue_dq_last_run IS 'Data-quality checks of the latest successful run';

CREATE OR REPLACE VIEW meta.vue_file_log_last_run AS
SELECT f.file_name, f.status, f.repair_rules, f.nb_articles, f.nb_skipped_book_articles, f.error_message
FROM   meta.etl_file_log f
WHERE  f.run_id = (SELECT run_id FROM meta.vue_last_run);
COMMENT ON VIEW meta.vue_file_log_last_run IS 'One row per XML file of the latest successful run';
