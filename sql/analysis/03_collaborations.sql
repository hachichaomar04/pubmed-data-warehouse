-- =============================================================================
-- Axis 3 — Collaborations
-- An article is "international" when its authors come from >= 2 countries.
-- Caveat (limitation L2): 46 % of signatures have no affiliation and only the
-- first affiliation of an author is kept, so international work is underestimated.
-- =============================================================================

-- 3.1 Team size and international share per year
SELECT p.pub_year,
       count(*)                                                   AS nb_articles,
       round(avg(f.nb_authors), 1)                                AS avg_authors,
       percentile_cont(0.5) WITHIN GROUP (ORDER BY f.nb_authors)  AS median_authors,
       round(100.0 * avg(f.is_international::int)
             FILTER (WHERE f.nb_countries >= 1), 1)               AS pct_international
FROM   mart.fact_article f
JOIN   mart.vue_date_publication p ON p.pub_date_key = f.pub_date_key
GROUP  BY 1
ORDER  BY 1;

-- 3.2 Team-size bands
SELECT CASE WHEN nb_authors = 1  THEN '1 author'
            WHEN nb_authors <= 3 THEN '2-3'
            WHEN nb_authors <= 6 THEN '4-6'
            WHEN nb_authors <= 10 THEN '7-10'
            ELSE '11+' END AS team_size,
       count(*) AS nb_articles
FROM   mart.fact_article
WHERE  nb_authors > 0
GROUP  BY 1
ORDER  BY min(nb_authors);

-- 3.3 Most frequent country pairs (each article counted once per pair)
WITH article_country AS (
    SELECT DISTINCT s.pmid, c.country_name
    FROM   mart.fact_authorship s
    JOIN   mart.dim_affiliation af ON af.affiliation_key = s.affiliation_key
    JOIN   mart.dim_country c      ON c.country_key = af.country_key
    WHERE  c.country_key <> -1
)
SELECT a.country_name AS country_1, b.country_name AS country_2, count(*) AS nb_articles
FROM   article_country a
JOIN   article_country b ON b.pmid = a.pmid AND a.country_name < b.country_name
GROUP  BY 1, 2
ORDER  BY 3 DESC
LIMIT  15;

-- 3.4 Countries most open to international collaboration (>= 30 articles)
WITH article_country AS (
    SELECT DISTINCT s.pmid, c.country_name
    FROM   mart.fact_authorship s
    JOIN   mart.dim_affiliation af ON af.affiliation_key = s.affiliation_key
    JOIN   mart.dim_country c      ON c.country_key = af.country_key
    WHERE  c.country_key <> -1
)
SELECT ac.country_name,
       count(*)                                                   AS nb_articles,
       count(*) FILTER (WHERE f.is_international)                 AS nb_international,
       round(100.0 * avg(f.is_international::int), 1)            AS pct_international
FROM   article_country ac
JOIN   mart.fact_article f ON f.pmid = ac.pmid       -- drill-across on the degenerate pmid
GROUP  BY 1
HAVING count(*) >= 30
ORDER  BY pct_international DESC;

-- 3.5 Most frequent co-author pairs
SELECT a1.last_name || ' ' || coalesce(a1.initials, '') AS author_1,
       a2.last_name || ' ' || coalesce(a2.initials, '') AS author_2,
       count(*) AS nb_joint_articles
FROM   mart.fact_authorship s1
JOIN   mart.fact_authorship s2 ON s2.pmid = s1.pmid AND s1.author_key < s2.author_key
JOIN   mart.dim_author a1      ON a1.author_key = s1.author_key
JOIN   mart.dim_author a2      ON a2.author_key = s2.author_key
WHERE  NOT a1.is_collective AND NOT a2.is_collective
GROUP  BY s1.author_key, s2.author_key, 1, 2
ORDER  BY 3 DESC
LIMIT  15;
