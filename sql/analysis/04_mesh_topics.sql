-- =============================================================================
-- Axis 4 — Research topics (MeSH and keywords)
-- Through a bridge, always count DISTINCT articles: one article has ~14 MeSH terms.
-- =============================================================================

-- 4.1 Top major MeSH topics
SELECT m.descriptor_name, count(DISTINCT b.article_key) AS nb_articles
FROM   mart.bridge_article_mesh b
JOIN   mart.dim_mesh m ON m.mesh_key = b.mesh_key
WHERE  b.is_major_topic
GROUP  BY 1
ORDER  BY 2 DESC
LIMIT  15;

-- 4.2 Evolution of the top 5 major topics per year
WITH top5 AS (
    SELECT b.mesh_key
    FROM   mart.bridge_article_mesh b
    WHERE  b.is_major_topic
    GROUP  BY 1
    ORDER  BY count(DISTINCT b.article_key) DESC
    LIMIT  5
)
SELECT m.descriptor_name, p.pub_year, count(DISTINCT b.article_key) AS nb_articles
FROM   mart.bridge_article_mesh b
JOIN   top5 USING (mesh_key)
JOIN   mart.dim_mesh m             ON m.mesh_key = b.mesh_key
JOIN   mart.fact_article f         ON f.article_key = b.article_key
JOIN   mart.vue_date_publication p ON p.pub_date_key = f.pub_date_key
WHERE  b.is_major_topic
GROUP  BY 1, 2
ORDER  BY 1, 2;

-- 4.3 Topics most often studied together (major topics, pairs)
SELECT m1.descriptor_name AS topic_1, m2.descriptor_name AS topic_2, count(*) AS nb_articles
FROM   mart.bridge_article_mesh b1
JOIN   mart.bridge_article_mesh b2 ON b2.article_key = b1.article_key AND b1.mesh_key < b2.mesh_key
JOIN   mart.dim_mesh m1 ON m1.mesh_key = b1.mesh_key
JOIN   mart.dim_mesh m2 ON m2.mesh_key = b2.mesh_key
WHERE  b1.is_major_topic AND b2.is_major_topic
GROUP  BY 1, 2
ORDER  BY 3 DESC
LIMIT  15;

-- 4.4 Top author keywords
SELECT k.keyword_display, count(DISTINCT b.article_key) AS nb_articles
FROM   mart.bridge_article_keyword b
JOIN   mart.dim_keyword k ON k.keyword_key = b.keyword_key
GROUP  BY 1
ORDER  BY 2 DESC
LIMIT  15;

-- 4.5 Leading author countries for the top topic (drill-across: bridge -> fact_article -> pmid -> fact_authorship)
WITH topic_articles AS (
    SELECT f.pmid
    FROM   mart.bridge_article_mesh b
    JOIN   mart.fact_article f ON f.article_key = b.article_key
    WHERE  b.is_major_topic
      AND  b.mesh_key = (SELECT mesh_key FROM mart.bridge_article_mesh WHERE is_major_topic
                         GROUP BY 1 ORDER BY count(*) DESC LIMIT 1)
)
SELECT ca.author_country, count(DISTINCT s.pmid) AS nb_articles
FROM   topic_articles t
JOIN   mart.fact_authorship s     ON s.pmid = t.pmid
JOIN   mart.dim_affiliation af    ON af.affiliation_key = s.affiliation_key
JOIN   mart.vue_country_author ca ON ca.author_country_key = af.country_key
WHERE  ca.author_country_key <> -1
GROUP  BY 1
ORDER  BY 2 DESC
LIMIT  10;

-- 4.6 The double-counting trap (why DISTINCT is mandatory)
SELECT count(*)                      AS wrong_count_rows,
       count(DISTINCT f.article_key) AS right_count_articles
FROM   mart.fact_article f
JOIN   mart.bridge_article_mesh b ON b.article_key = f.article_key;
