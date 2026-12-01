-- =============================================================================
-- Axis 2 — Authors, institutions and countries
-- Grain of fact_authorship = one signature (author x article):
--   count(*)               -> signatures
--   count(DISTINCT pmid)   -> articles
-- Caveat (limitation L1): authors are identified by name, homonyms are merged.
-- =============================================================================

-- 2.1 Key figures
SELECT count(*)                                                    AS nb_signatures,
       count(DISTINCT author_key)                                  AS nb_distinct_authors,
       count(DISTINCT affiliation_key) FILTER (WHERE affiliation_key <> -1) AS nb_affiliations,
       round(100.0 * avg((affiliation_key <> -1)::int), 1)         AS pct_signatures_with_affiliation
FROM   mart.fact_authorship;

-- 2.2 Most productive authors (distinct articles)
SELECT au.last_name, au.fore_name, count(DISTINCT s.pmid) AS nb_articles,
       count(*) FILTER (WHERE s.is_first_author) AS as_first_author,
       count(*) FILTER (WHERE s.is_last_author)  AS as_last_author
FROM   mart.fact_authorship s
JOIN   mart.dim_author au ON au.author_key = s.author_key
WHERE  NOT au.is_collective
GROUP  BY au.author_key, 1, 2
ORDER  BY nb_articles DESC
LIMIT  15;

-- 2.3 Top institutions
SELECT af.institution_name, c.country_name, count(DISTINCT s.pmid) AS nb_articles
FROM   mart.fact_authorship s
JOIN   mart.dim_affiliation af ON af.affiliation_key = s.affiliation_key
JOIN   mart.dim_country c      ON c.country_key = af.country_key
WHERE  af.institution_name IS NOT NULL
GROUP  BY 1, 2
ORDER  BY 3 DESC
LIMIT  15;

-- 2.4 Author countries (Unknown = no affiliation in the XML, shown apart)
SELECT ca.author_country, ca.author_continent,
       count(*)               AS nb_signatures,
       count(DISTINCT s.pmid) AS nb_articles
FROM   mart.fact_authorship s
JOIN   mart.dim_affiliation af    ON af.affiliation_key = s.affiliation_key
JOIN   mart.vue_country_author ca ON ca.author_country_key = af.country_key
GROUP  BY 1, 2
ORDER  BY 3 DESC;

-- 2.5 Continents of the first author (one row per article)
SELECT ca.author_continent, count(*) AS nb_articles
FROM   mart.fact_authorship s
JOIN   mart.dim_affiliation af    ON af.affiliation_key = s.affiliation_key
JOIN   mart.vue_country_author ca ON ca.author_country_key = af.country_key
WHERE  s.is_first_author AND ca.author_country_key <> -1
GROUP  BY 1
ORDER  BY 2 DESC;

-- 2.6 Author country vs journal country (two roles of dim_country in one query)
SELECT ca.author_country, cj.journal_country, count(DISTINCT s.pmid) AS nb_articles
FROM   mart.fact_authorship s
JOIN   mart.dim_affiliation af     ON af.affiliation_key = s.affiliation_key
JOIN   mart.vue_country_author ca  ON ca.author_country_key = af.country_key
JOIN   mart.dim_journal j          ON j.journal_key = s.journal_key
JOIN   mart.vue_country_journal cj ON cj.journal_country_key = j.country_key
WHERE  s.is_first_author AND ca.author_country_key <> -1 AND cj.journal_country_key <> -1
GROUP  BY 1, 2
ORDER  BY 3 DESC
LIMIT  15;
