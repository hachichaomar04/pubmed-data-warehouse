-- =============================================================================
-- 20_core_article.sql — One clean, typed row per distinct PMID
--   * dedup (Q1): duplicated PMIDs have identical content -> keep first source file
--   * partial dates (Q3/Q4): year always, month when known, precision flag
--   * DOI prefix "DOI:" stripped (Q14)
-- =============================================================================

DROP TABLE IF EXISTS core.article CASCADE;

CREATE TABLE core.article AS
WITH dedup AS (
    SELECT DISTINCT ON (pmid) *
    FROM   staging.stg_article
    ORDER  BY pmid, source_file
),
parsed AS (
    SELECT d.*,
           coalesce(d.pub_year, substring(d.medline_date FROM '(\d{4})'))::int AS y,
           CASE
               WHEN d.pub_month ~ '^\d{1,2}$' THEN d.pub_month::int
               WHEN d.pub_month IS NOT NULL
                    THEN (position(lower(left(d.pub_month, 3)) IN 'janfebmaraprmayjunjulaugsepoctnovdec') + 2) / 3
               WHEN d.pub_season IS NOT NULL THEN
                    CASE lower(d.pub_season) WHEN 'winter' THEN 1 WHEN 'spring' THEN 3
                                             WHEN 'summer' THEN 6 WHEN 'fall' THEN 9 WHEN 'autumn' THEN 9 END
               WHEN d.medline_date ~* '\d{4}\s+[a-z]{3}'
                    THEN (position(lower(substring(d.medline_date FROM '\d{4}\s+([A-Za-z]{3})'))
                                   IN 'janfebmaraprmayjunjulaugsepoctnovdec') + 2) / 3
           END AS m,
           CASE
               WHEN d.pub_day IS NOT NULL AND d.pub_month IS NOT NULL THEN 'day'
               WHEN d.pub_month IS NOT NULL                          THEN 'month'
               WHEN d.pub_season IS NOT NULL                         THEN 'season'
               WHEN d.medline_date ~* '\d{4}\s+[a-z]{3}'             THEN 'month'
               WHEN coalesce(d.pub_year, d.medline_date) IS NOT NULL THEN 'year'
               ELSE 'unknown'
           END AS date_precision
    FROM dedup d
)
SELECT p.pmid::bigint                                        AS pmid,
       p.source_file,
       coalesce(p.medline_status, 'Unknown')                 AS medline_status,
       coalesce(p.publication_status, 'Unknown')             AS publication_status,
       coalesce(p.pub_model, 'Unknown')                      AS pub_model,
       p.date_precision,
       p.article_title                                       AS title,
       p.abstract_text,
       nullif(trim(regexp_replace(p.doi, '^\s*doi:\s*', '', 'i')), '') AS doi,
       p.y                                                   AS pub_year,
       nullif(p.m, 0)                                        AS pub_month,
       CASE WHEN p.y IS NULL THEN -1 ELSE p.y * 100 + coalesce(nullif(p.m, 0), 0) END AS pub_date_key,
       CASE WHEN p.created_year ~ '^\d{4}$' AND p.created_month ~ '^\d{1,2}$'
            THEN p.created_year::int * 100 + p.created_month::int ELSE -1 END       AS created_date_key,
       p.journal_nlm_id,
       p.journal_title,
       p.journal_iso_abbrev,
       p.journal_medline_ta,
       p.issn_print,
       p.issn_electronic,
       p.issn_linking,
       p.journal_country,
       (SELECT lower(l.code) FROM staging.stg_language l
        WHERE  l.pmid = p.pmid AND l.position = 1 LIMIT 1)    AS language_code
FROM parsed p;

ALTER TABLE core.article ADD PRIMARY KEY (pmid);
