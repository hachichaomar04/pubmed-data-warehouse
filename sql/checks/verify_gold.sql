-- =============================================================================
-- verify_gold.sql — Manual audit of the gold layer (schema mart)
-- Read-only: run each block on its own in pgAdmin (select it, then F5)
-- or the whole file with:  psql -U dwh_user -d pubmed_dwh -f sql/checks/verify_gold.sql
-- Each block says what result is EXPECTED. Any other result = something to investigate.
-- =============================================================================


-- ----------------------------------------------------------------- 1. Run history
-- EXPECTED: the last run has status 'success'
SELECT run_id, status, started_at,
       round(extract(epoch FROM finished_at - started_at)::numeric, 1) AS seconds,
       error_message
FROM   meta.etl_run
ORDER  BY run_id DESC
LIMIT  5;

-- EXPECTED: 18 rows, passed = true everywhere
SELECT check_name, layer, expected, actual, passed, details
FROM   meta.dq_check_result
WHERE  run_id = (SELECT max(run_id) FROM meta.etl_run WHERE status = 'success')
ORDER  BY passed, check_name;

-- EXPECTED: valid 3883 / repaired 103 / quarantined 50 (total 4036 files)
SELECT status, count(*) AS nb_files, sum(nb_articles) AS nb_articles
FROM   meta.etl_file_log
WHERE  run_id = (SELECT max(run_id) FROM meta.etl_run WHERE status = 'success')
GROUP  BY ROLLUP (status)
ORDER  BY status;


-- ----------------------------------------------------------------- 2. Layer by layer reconciliation
-- EXPECTED: articles 4015 (staging, duplicates included) -> 3984 (core) -> 3984 (mart)
--           signatures equal in core and mart
SELECT 'articles'   AS item,
       (SELECT count(*) FROM staging.stg_article)        AS staging,
       (SELECT count(*) FROM core.article)               AS core,
       (SELECT count(*) FROM mart.fact_article)          AS mart
UNION ALL
SELECT 'signatures',
       (SELECT count(*) FROM staging.stg_author),
       (SELECT count(*) FROM core.author_signature),
       (SELECT count(*) FROM mart.fact_authorship)
UNION ALL
SELECT 'distinct PMIDs',
       (SELECT count(DISTINCT pmid) FROM staging.stg_article),
       (SELECT count(DISTINCT pmid) FROM core.article),
       (SELECT count(DISTINCT pmid) FROM mart.fact_article);


-- ----------------------------------------------------------------- 3. Inventory of the gold layer
-- EXPECTED: 10 dim_*, 2 fact_*, 3 bridge_* tables and 4 vue_* views
SELECT c.relname AS object,
       CASE c.relkind WHEN 'r' THEN 'table' WHEN 'v' THEN 'view' END AS kind,
       CASE WHEN c.relname LIKE 'fact%'   THEN 'fact'
            WHEN c.relname LIKE 'dim%'    THEN 'dimension'
            WHEN c.relname LIKE 'bridge%' THEN 'bridge'
            ELSE 'role view' END AS role,
       c.reltuples::bigint AS approx_rows,
       obj_description(c.oid) AS comment
FROM   pg_class c
JOIN   pg_namespace n ON n.oid = c.relnamespace
WHERE  n.nspname = 'mart' AND c.relkind IN ('r', 'v')
ORDER  BY role, object;

-- Exact row counts
SELECT 'fact_article' AS t, count(*) FROM mart.fact_article
UNION ALL SELECT 'fact_authorship', count(*) FROM mart.fact_authorship
UNION ALL SELECT 'bridge_article_mesh', count(*) FROM mart.bridge_article_mesh
UNION ALL SELECT 'bridge_article_keyword', count(*) FROM mart.bridge_article_keyword
UNION ALL SELECT 'bridge_article_publication_type', count(*) FROM mart.bridge_article_publication_type
UNION ALL SELECT 'dim_date', count(*) FROM mart.dim_date
UNION ALL SELECT 'dim_country', count(*) FROM mart.dim_country
UNION ALL SELECT 'dim_journal', count(*) FROM mart.dim_journal
UNION ALL SELECT 'dim_affiliation', count(*) FROM mart.dim_affiliation
UNION ALL SELECT 'dim_author', count(*) FROM mart.dim_author
UNION ALL SELECT 'dim_language', count(*) FROM mart.dim_language
UNION ALL SELECT 'dim_article_status', count(*) FROM mart.dim_article_status
UNION ALL SELECT 'dim_mesh', count(*) FROM mart.dim_mesh
UNION ALL SELECT 'dim_keyword', count(*) FROM mart.dim_keyword
UNION ALL SELECT 'dim_publication_type', count(*) FROM mart.dim_publication_type;


-- ----------------------------------------------------------------- 4. Star-schema structure (keys)
-- EXPECTED: every fact/bridge column *_key points to a dimension;
--           fact_authorship has NO foreign key to fact_article (drill-across only);
--           dim_journal and dim_affiliation point to dim_country (snowflake)
SELECT con.conrelid::regclass  AS from_table,
       a.attname               AS from_column,
       con.confrelid::regclass AS to_table,
       con.conname             AS constraint_name
FROM   pg_constraint con
JOIN   pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = ANY (con.conkey)
WHERE  con.contype = 'f' AND con.connamespace = 'mart'::regnamespace
ORDER  BY 1, 2;

-- EXPECTED: one primary key per table; fact_authorship PK = (pmid, author_position)
SELECT con.conrelid::regclass AS table_name, pg_get_constraintdef(con.oid) AS primary_key
FROM   pg_constraint con
WHERE  con.contype = 'p' AND con.connamespace = 'mart'::regnamespace
ORDER  BY 1;


-- ----------------------------------------------------------------- 5. Grain (no duplicates)
-- EXPECTED: 0 rows for each query
SELECT pmid, count(*) FROM mart.fact_article GROUP BY pmid HAVING count(*) > 1;
SELECT pmid, author_position, count(*) FROM mart.fact_authorship GROUP BY 1, 2 HAVING count(*) > 1;
SELECT nlm_unique_id, count(*) FROM mart.dim_journal GROUP BY 1 HAVING count(*) > 1;
SELECT author_nk, count(*) FROM mart.dim_author GROUP BY 1 HAVING count(*) > 1;


-- ----------------------------------------------------------------- 6. Unknown members (-1)
-- EXPECTED: one -1 row in each of the 10 dimensions
SELECT 'dim_date' AS dim, date_key::text AS key, year::text AS label FROM mart.dim_date WHERE date_key = -1
UNION ALL SELECT 'dim_country', country_key::text, country_name FROM mart.dim_country WHERE country_key = -1
UNION ALL SELECT 'dim_journal', journal_key::text, title FROM mart.dim_journal WHERE journal_key = -1
UNION ALL SELECT 'dim_affiliation', affiliation_key::text, affiliation_clean FROM mart.dim_affiliation WHERE affiliation_key = -1
UNION ALL SELECT 'dim_author', author_key::text, last_name FROM mart.dim_author WHERE author_key = -1
UNION ALL SELECT 'dim_language', language_key::text, language_name FROM mart.dim_language WHERE language_key = -1
UNION ALL SELECT 'dim_article_status', status_key::text, medline_status FROM mart.dim_article_status WHERE status_key = -1
UNION ALL SELECT 'dim_mesh', mesh_key::text, descriptor_name FROM mart.dim_mesh WHERE mesh_key = -1
UNION ALL SELECT 'dim_keyword', keyword_key::text, keyword_display FROM mart.dim_keyword WHERE keyword_key = -1
UNION ALL SELECT 'dim_publication_type', publication_type_key::text, type_name FROM mart.dim_publication_type WHERE publication_type_key = -1;

-- How many fact rows point to Unknown? EXPECTED: 0 for journal, date, language, author;
-- affiliation -1 = signatures without affiliation in the XML (about 46 %)
SELECT 'fact_article.journal_key'      AS fk, count(*) FILTER (WHERE journal_key = -1)     AS unknown, count(*) AS total FROM mart.fact_article
UNION ALL SELECT 'fact_article.pub_date_key',   count(*) FILTER (WHERE pub_date_key = -1),  count(*) FROM mart.fact_article
UNION ALL SELECT 'fact_article.language_key',   count(*) FILTER (WHERE language_key = -1),  count(*) FROM mart.fact_article
UNION ALL SELECT 'fact_authorship.author_key',  count(*) FILTER (WHERE author_key = -1),    count(*) FROM mart.fact_authorship
UNION ALL SELECT 'fact_authorship.affiliation_key', count(*) FILTER (WHERE affiliation_key = -1), count(*) FROM mart.fact_authorship;


-- ----------------------------------------------------------------- 7. Business consistency
-- EXPECTED: every column "ok" = true
SELECT (SELECT sum(nb_authors) FROM mart.fact_article)
         = (SELECT count(*) FROM mart.fact_authorship)                          AS ok_nb_authors,
       (SELECT count(*) FROM mart.fact_authorship WHERE is_first_author)
         = (SELECT count(*) FROM mart.fact_article WHERE nb_authors > 0)        AS ok_one_first_author,
       (SELECT count(*) FROM mart.fact_authorship WHERE is_last_author)
         = (SELECT count(*) FROM mart.fact_article WHERE nb_authors > 0)        AS ok_one_last_author,
       (SELECT count(*) FROM mart.fact_article
         WHERE is_international <> (nb_countries >= 2))                    = 0 AS ok_is_international,
       (SELECT count(*) FROM mart.fact_article
         WHERE nb_major_mesh > nb_mesh OR nb_affiliated_authors > nb_authors) = 0 AS ok_measure_bounds,
       (SELECT count(*) FROM mart.fact_authorship s
         JOIN mart.fact_article a USING (pmid)
         WHERE s.journal_key <> a.journal_key OR s.pub_date_key <> a.pub_date_key) = 0 AS ok_shared_keys;


-- ----------------------------------------------------------------- 8. Follow one article end to end
-- Change the PMID to test another article. Source XML -> staging -> core -> gold
-- (pick any pmid: SELECT pmid FROM mart.fact_article ORDER BY random() LIMIT 1;)
SELECT 'staging' AS layer, source_file, article_title AS title FROM staging.stg_article
WHERE  pmid::bigint = (SELECT min(pmid) FROM mart.fact_article)
UNION ALL
SELECT 'core', source_file, title FROM core.article
WHERE  pmid = (SELECT min(pmid) FROM mart.fact_article)
UNION ALL
SELECT 'gold', source_file, title FROM mart.fact_article
WHERE  pmid = (SELECT min(pmid) FROM mart.fact_article);

-- The same article in the star: fact + its dimensions
SELECT f.pmid, f.title, d.year, d.month_name, j.title AS journal, cj.country_name AS journal_country,
       l.language_name, st.publication_status, st.date_precision,
       f.nb_authors, f.nb_countries, f.nb_mesh, f.is_international
FROM   mart.fact_article f
JOIN   mart.dim_date d            ON d.date_key = f.pub_date_key
JOIN   mart.dim_journal j         ON j.journal_key = f.journal_key
JOIN   mart.dim_country cj        ON cj.country_key = j.country_key
JOIN   mart.dim_language l        ON l.language_key = f.language_key
JOIN   mart.dim_article_status st ON st.status_key = f.status_key
WHERE  f.pmid = (SELECT min(pmid) FROM mart.fact_article);

-- Its authors (fact_authorship, joined to fact_article only through pmid)
SELECT s.author_position, au.last_name, au.fore_name, s.is_first_author, s.is_last_author,
       af.institution_name, af.city, c.country_name AS author_country
FROM   mart.fact_authorship s
JOIN   mart.dim_author au      ON au.author_key = s.author_key
JOIN   mart.dim_affiliation af ON af.affiliation_key = s.affiliation_key
JOIN   mart.dim_country c      ON c.country_key = af.country_key
WHERE  s.pmid = (SELECT min(pmid) FROM mart.fact_article)
ORDER  BY s.author_position;

-- Its MeSH topics (bridge)
SELECT m.descriptor_name, b.is_major_topic, b.nb_qualifiers
FROM   mart.bridge_article_mesh b
JOIN   mart.dim_mesh m ON m.mesh_key = b.mesh_key
WHERE  b.article_key = (SELECT article_key FROM mart.fact_article WHERE pmid = (SELECT min(pmid) FROM mart.fact_article))
ORDER  BY b.is_major_topic DESC, m.descriptor_name;


-- ----------------------------------------------------------------- 9. Bridge double counting (jury demo)
-- EXPECTED: rows (36 238) >> distinct articles (2 642): always COUNT(DISTINCT) through a bridge
SELECT count(*)                      AS rows_after_join,
       count(DISTINCT f.article_key) AS distinct_articles
FROM   mart.fact_article f
JOIN   mart.bridge_article_mesh b ON b.article_key = f.article_key;


-- ----------------------------------------------------------------- 10. Drill-across (two facts, one conformed dimension)
-- Each fact is aggregated on its own, then the results are joined on the shared journal_key
WITH a AS (SELECT journal_key, count(*) AS nb_articles FROM mart.fact_article GROUP BY 1),
     s AS (SELECT journal_key, count(DISTINCT author_key) AS nb_distinct_authors FROM mart.fact_authorship GROUP BY 1)
SELECT j.title, a.nb_articles, s.nb_distinct_authors
FROM   a JOIN s USING (journal_key) JOIN mart.dim_journal j USING (journal_key)
ORDER  BY a.nb_articles DESC
LIMIT  10;


-- ----------------------------------------------------------------- 11. Quick analyses through the role views
-- Articles per publication year
SELECT p.pub_year, count(*) AS nb_articles
FROM   mart.fact_article f
JOIN   mart.vue_date_publication p ON p.pub_date_key = f.pub_date_key
GROUP  BY 1 ORDER BY 1;

-- Top author countries (Unknown excluded)
SELECT ca.author_country, count(*) AS nb_signatures, count(DISTINCT s.pmid) AS nb_articles
FROM   mart.fact_authorship s
JOIN   mart.dim_affiliation af    ON af.affiliation_key = s.affiliation_key
JOIN   mart.vue_country_author ca ON ca.author_country_key = af.country_key
WHERE  ca.author_country_key <> -1
GROUP  BY 1 ORDER BY 2 DESC
LIMIT  10;

-- Top journal countries
SELECT cj.journal_country, count(*) AS nb_articles
FROM   mart.fact_article f
JOIN   mart.dim_journal j          ON j.journal_key = f.journal_key
JOIN   mart.vue_country_journal cj ON cj.journal_country_key = j.country_key
GROUP  BY 1 ORDER BY 2 DESC
LIMIT  10;
