-- =============================================================================
-- Axis 1 — Publication volume and trends
-- Reference figures for the Power BI page "Vue d'ensemble"
-- =============================================================================

-- 1.1 Key figures
SELECT count(*)                                         AS nb_articles,
       count(DISTINCT journal_key)                      AS nb_journals,
       round(avg(nb_authors), 1)                        AS avg_authors_per_article,
       round(100.0 * avg(has_abstract::int), 1)         AS pct_with_abstract,
       round(100.0 * avg(has_mesh::int), 1)             AS pct_with_mesh
FROM   mart.fact_article;

-- 1.2 Articles per publication year and month (month 0 = month unknown in PubMed)
SELECT p.pub_year, p.pub_month, p.pub_month_name, count(*) AS nb_articles
FROM   mart.fact_article f
JOIN   mart.vue_date_publication p ON p.pub_date_key = f.pub_date_key
GROUP  BY 1, 2, 3
ORDER  BY 1, 2;

-- 1.3 Articles per year with year-over-year change
SELECT pub_year, nb_articles,
       nb_articles - lag(nb_articles) OVER (ORDER BY pub_year) AS change_vs_previous_year
FROM  (SELECT p.pub_year, count(*) AS nb_articles
       FROM   mart.fact_article f
       JOIN   mart.vue_date_publication p ON p.pub_date_key = f.pub_date_key
       GROUP  BY 1) y
ORDER  BY pub_year;

-- 1.4 Top 10 journals
SELECT j.title AS journal, count(*) AS nb_articles,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS pct_of_articles
FROM   mart.fact_article f
JOIN   mart.dim_journal j ON j.journal_key = f.journal_key
GROUP  BY 1
ORDER  BY 2 DESC
LIMIT  10;

-- 1.5 Publication type categories (bridge: count DISTINCT articles)
SELECT pt.category, count(DISTINCT b.article_key) AS nb_articles
FROM   mart.bridge_article_publication_type b
JOIN   mart.dim_publication_type pt ON pt.publication_type_key = b.publication_type_key
GROUP  BY 1
ORDER  BY 2 DESC;

-- 1.6 Languages
SELECT l.language_name, count(*) AS nb_articles
FROM   mart.fact_article f
JOIN   mart.dim_language l ON l.language_key = f.language_key
GROUP  BY 1
ORDER  BY 2 DESC;

-- 1.7 Precision of publication dates (junk dimension)
SELECT st.date_precision, count(*) AS nb_articles
FROM   mart.fact_article f
JOIN   mart.dim_article_status st ON st.status_key = f.status_key
GROUP  BY 1
ORDER  BY 2 DESC;
