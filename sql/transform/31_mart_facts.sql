-- =============================================================================
-- 31_mart_facts.sql — Facts and bridges (model v1.2)
--   * fact_article: one row per PMID, measures computed here
--   * fact_authorship: one row per (PMID, position); pmid = degenerate dimension,
--     no FK to fact_article (combine the two facts by drill-across only)
--   * bridges: one row per (article, value), duplicates collapsed
-- Unknown references always point to the -1 members (no NULL foreign keys).
-- =============================================================================

-- ----------------------------------------------------------------- per-article measures
-- Each source is aggregated once per PMID, then joined (set-based, no correlated subqueries)
CREATE TEMP TABLE tmp_article_measures ON COMMIT DROP AS
WITH authors AS (
    SELECT s.pmid,
           count(*)                                  AS nb_authors,
           count(s.affiliation_clean)                AS nb_affiliated_authors,
           count(DISTINCT f.country_iso2)            AS nb_countries
    FROM   core.author_signature s
    LEFT   JOIN core.affiliation f USING (affiliation_clean)
    GROUP  BY s.pmid
),
mesh AS (
    SELECT pmid::bigint AS pmid,
           count(DISTINCT descriptor_ui)                                                            AS nb_mesh,
           count(DISTINCT descriptor_ui) FILTER (WHERE descriptor_major_yn = 'Y' OR any_qualifier_major) AS nb_major_mesh
    FROM   staging.stg_mesh_heading
    GROUP  BY 1
),
keywords AS (
    SELECT pmid::bigint AS pmid,
           count(DISTINCT lower(regexp_replace(trim(keyword), '\s+', ' ', 'g'))) AS nb_keywords
    FROM   staging.stg_keyword
    WHERE  nullif(trim(keyword), '') IS NOT NULL
    GROUP  BY 1
)
SELECT a.pmid,
       coalesce(au.nb_authors, 0)            AS nb_authors,
       coalesce(au.nb_affiliated_authors, 0) AS nb_affiliated_authors,
       coalesce(au.nb_countries, 0)          AS nb_countries,
       coalesce(me.nb_mesh, 0)               AS nb_mesh,
       coalesce(me.nb_major_mesh, 0)         AS nb_major_mesh,
       coalesce(kw.nb_keywords, 0)           AS nb_keywords
FROM   core.article a
LEFT   JOIN authors  au ON au.pmid = a.pmid
LEFT   JOIN mesh     me ON me.pmid = a.pmid
LEFT   JOIN keywords kw ON kw.pmid = a.pmid;

-- ----------------------------------------------------------------- fact_article
INSERT INTO mart.fact_article (
    pmid, pub_date_key, created_date_key, journal_key, language_key, status_key,
    title, doi, has_abstract, abstract_length,
    nb_authors, nb_affiliated_authors, nb_countries, nb_mesh, nb_major_mesh, nb_keywords,
    has_mesh, is_international, source_file)
SELECT a.pmid,
       coalesce(dp.date_key, -1),
       coalesce(dc.date_key, -1),
       coalesce(j.journal_key, -1),
       coalesce(l.language_key, -1),
       coalesce(st.status_key, -1),
       a.title,
       a.doi,
       a.abstract_text IS NOT NULL,
       coalesce(length(a.abstract_text), 0),
       m.nb_authors, m.nb_affiliated_authors, m.nb_countries, m.nb_mesh, m.nb_major_mesh, m.nb_keywords,
       m.nb_mesh > 0,
       m.nb_countries >= 2,
       a.source_file
FROM   core.article a
JOIN   tmp_article_measures m       ON m.pmid = a.pmid
LEFT   JOIN mart.dim_date dp        ON dp.date_key = a.pub_date_key
LEFT   JOIN mart.dim_date dc        ON dc.date_key = a.created_date_key
LEFT   JOIN mart.dim_journal j      ON j.nlm_unique_id = a.journal_nlm_id
LEFT   JOIN mart.dim_language l     ON l.code = a.language_code
LEFT   JOIN mart.dim_article_status st
       ON  st.medline_status = a.medline_status AND st.publication_status = a.publication_status
       AND st.pub_model = a.pub_model AND st.date_precision = a.date_precision;

-- ----------------------------------------------------------------- fact_authorship
INSERT INTO mart.fact_authorship (pmid, author_position, author_key, affiliation_key, journal_key,
                                  pub_date_key, is_first_author, is_last_author)
SELECT s.pmid,
       s.author_position,
       coalesce(au.author_key, -1),
       coalesce(af.affiliation_key, -1),
       fa.journal_key,
       fa.pub_date_key,
       s.author_position = 1,
       s.author_position = s.last_position
FROM   core.author_signature s
JOIN   mart.fact_article fa      ON fa.pmid = s.pmid      -- only to copy the shared keys
LEFT   JOIN mart.dim_author au   ON au.author_nk = s.author_nk
LEFT   JOIN mart.dim_affiliation af ON af.affiliation_hash = md5(lower(s.affiliation_clean));

-- ----------------------------------------------------------------- bridges
INSERT INTO mart.bridge_article_mesh (article_key, mesh_key, is_major_topic, nb_qualifiers)
SELECT fa.article_key,
       d.mesh_key,
       bool_or(m.descriptor_major_yn = 'Y' OR m.any_qualifier_major),
       max(m.nb_qualifiers)
FROM   staging.stg_mesh_heading m
JOIN   mart.fact_article fa ON fa.pmid = m.pmid::bigint
JOIN   mart.dim_mesh d      ON d.descriptor_ui = m.descriptor_ui
GROUP  BY fa.article_key, d.mesh_key;

INSERT INTO mart.bridge_article_keyword (article_key, keyword_key)
SELECT DISTINCT fa.article_key, d.keyword_key
FROM   staging.stg_keyword k
JOIN   mart.fact_article fa ON fa.pmid = k.pmid::bigint
JOIN   mart.dim_keyword d   ON d.keyword_norm = lower(regexp_replace(trim(k.keyword), '\s+', ' ', 'g'));

INSERT INTO mart.bridge_article_publication_type (article_key, publication_type_key)
SELECT DISTINCT fa.article_key, d.publication_type_key
FROM   staging.stg_publication_type p
JOIN   mart.fact_article fa         ON fa.pmid = p.pmid::bigint
JOIN   mart.dim_publication_type d  ON lower(d.type_name) = lower(p.type_name);

ANALYZE mart.fact_article;
ANALYZE mart.fact_authorship;
ANALYZE mart.bridge_article_mesh;
ANALYZE mart.bridge_article_keyword;
ANALYZE mart.bridge_article_publication_type;
