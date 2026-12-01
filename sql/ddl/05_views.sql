-- =============================================================================
-- 05_views.sql — Role-playing views (semantic layer for Power BI)
-- One physical table per dimension, one view per role: no loops, no ambiguous
-- filters, no extra storage. Power BI imports the views, not dim_date/dim_country.
-- =============================================================================

CREATE OR REPLACE VIEW mart.vue_date_publication AS
SELECT date_key       AS pub_date_key,
       year           AS pub_year,
       semester       AS pub_semester,
       quarter        AS pub_quarter,
       month          AS pub_month,
       month_name     AS pub_month_name,
       is_month_known AS pub_month_known
FROM   mart.dim_date;
COMMENT ON VIEW mart.vue_date_publication IS 'Role of dim_date: publication date (fact_article, fact_authorship)';

CREATE OR REPLACE VIEW mart.vue_date_creation AS
SELECT date_key       AS created_date_key,
       year           AS created_year,
       quarter        AS created_quarter,
       month          AS created_month,
       month_name     AS created_month_name,
       is_month_known AS created_month_known
FROM   mart.dim_date;
COMMENT ON VIEW mart.vue_date_creation IS 'Role of dim_date: date the record entered PubMed (fact_article)';

CREATE OR REPLACE VIEW mart.vue_country_journal AS
SELECT country_key  AS journal_country_key,
       iso2         AS journal_country_iso2,
       country_name AS journal_country,
       continent    AS journal_continent
FROM   mart.dim_country;
COMMENT ON VIEW mart.vue_country_journal IS 'Role of dim_country: journal country of publication (via dim_journal)';

CREATE OR REPLACE VIEW mart.vue_country_author AS
SELECT country_key  AS author_country_key,
       iso2         AS author_country_iso2,
       country_name AS author_country,
       continent    AS author_continent
FROM   mart.dim_country;
COMMENT ON VIEW mart.vue_country_author IS 'Role of dim_country: country of the author institution (via dim_affiliation)';
