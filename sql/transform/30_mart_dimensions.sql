-- =============================================================================
-- 30_mart_dimensions.sql — Full reload of the dimensions (model v1.2)
-- Each dimension gets an "Unknown" member with key -1 first.
-- =============================================================================

TRUNCATE mart.bridge_article_mesh, mart.bridge_article_keyword, mart.bridge_article_publication_type,
         mart.fact_authorship, mart.fact_article,
         mart.dim_journal, mart.dim_affiliation, mart.dim_country, mart.dim_author, mart.dim_date,
         mart.dim_language, mart.dim_article_status, mart.dim_mesh, mart.dim_keyword,
         mart.dim_publication_type
RESTART IDENTITY;

-- ----------------------------------------------------------------- dim_date
INSERT INTO mart.dim_date VALUES (-1, NULL, NULL, 'Unknown', NULL, NULL, false);

INSERT INTO mart.dim_date (date_key, year, month, month_name, quarter, semester, is_month_known)
SELECT y * 100 + m,
       y,
       m,
       CASE WHEN m = 0 THEN 'Unknown month' ELSE trim(to_char(make_date(y, m, 1), 'Month')) END,
       CASE WHEN m = 0 THEN NULL ELSE (m + 2) / 3 END,
       CASE WHEN m = 0 THEN NULL ELSE (m + 5) / 6 END,
       m > 0
FROM   generate_series((SELECT min(least(pub_date_key / 100, created_date_key / 100)) FROM core.article
                        WHERE pub_date_key > 0 AND created_date_key > 0),
                       (SELECT max(greatest(pub_date_key / 100, created_date_key / 100)) FROM core.article)) AS y,
       generate_series(0, 12) AS m;

-- ----------------------------------------------------------------- dim_country (shared reference)
INSERT INTO mart.dim_country (country_key, iso2, iso3, country_name, continent)
VALUES (-1, 'ZZ', 'ZZZ', 'Unknown', 'Unknown');

INSERT INTO mart.dim_country (iso2, iso3, country_name, continent)
SELECT iso2, iso3, country_name, continent
FROM   ref.country
ORDER  BY country_name;

-- ----------------------------------------------------------------- dim_journal (snowflake -> dim_country)
INSERT INTO mart.dim_journal (journal_key, nlm_unique_id, title, country_key)
VALUES (-1, 'UNKNOWN', 'Unknown', -1);

INSERT INTO mart.dim_journal (nlm_unique_id, title, iso_abbreviation, medline_ta,
                              issn_print, issn_electronic, issn_linking, country_key)
SELECT j.journal_nlm_id,
       mode() WITHIN GROUP (ORDER BY j.journal_title),          -- canonical title (Q7)
       mode() WITHIN GROUP (ORDER BY j.journal_iso_abbrev),
       mode() WITHIN GROUP (ORDER BY j.journal_medline_ta),
       max(j.issn_print),
       max(j.issn_electronic),
       max(j.issn_linking),
       coalesce(max(c.country_key), -1)
FROM   core.article j
LEFT   JOIN ref.country_alias al ON al.alias_norm = ref.norm_text(j.journal_country)
LEFT   JOIN mart.dim_country c   ON c.iso2 = al.iso2
WHERE  j.journal_nlm_id IS NOT NULL
GROUP  BY j.journal_nlm_id;

-- ----------------------------------------------------------------- dim_affiliation (snowflake -> dim_country)
INSERT INTO mart.dim_affiliation (affiliation_key, affiliation_hash, affiliation_clean, institution_name, city, country_key)
VALUES (-1, repeat('0', 32), 'Unknown (no affiliation)', NULL, NULL, -1);

INSERT INTO mart.dim_affiliation (affiliation_hash, affiliation_clean, institution_name, city, country_key)
SELECT DISTINCT ON (a.affiliation_hash)
       a.affiliation_hash, a.affiliation_clean, a.institution_name, a.city, coalesce(c.country_key, -1)
FROM   core.affiliation a
LEFT   JOIN mart.dim_country c ON c.iso2 = a.country_iso2
ORDER  BY a.affiliation_hash, a.affiliation_clean;

-- ----------------------------------------------------------------- dim_author
INSERT INTO mart.dim_author (author_key, author_nk, last_name, is_collective)
VALUES (-1, 'unknown', 'Unknown', false);

INSERT INTO mart.dim_author (author_nk, last_name, fore_name, initials, orcid, is_collective)
SELECT author_nk,
       mode() WITHIN GROUP (ORDER BY last_name),
       mode() WITHIN GROUP (ORDER BY fore_name),
       mode() WITHIN GROUP (ORDER BY initials),
       max(orcid),
       bool_or(is_collective)
FROM   core.author_signature
GROUP  BY author_nk;

-- ----------------------------------------------------------------- dim_language
INSERT INTO mart.dim_language (language_key, code, language_name) VALUES (-1, 'unk', 'Unknown');

INSERT INTO mart.dim_language (code, language_name)
SELECT DISTINCT a.language_code, coalesce(l.language_name, a.language_code)
FROM   core.article a
LEFT   JOIN ref.language l ON l.code = a.language_code
WHERE  a.language_code IS NOT NULL;

-- ----------------------------------------------------------------- dim_article_status (junk dimension)
INSERT INTO mart.dim_article_status (status_key, medline_status, publication_status, pub_model, date_precision)
VALUES (-1, 'Unknown', 'Unknown', 'Unknown', 'unknown');

INSERT INTO mart.dim_article_status (medline_status, publication_status, pub_model, date_precision)
SELECT DISTINCT medline_status, publication_status, pub_model, date_precision
FROM   core.article
ON CONFLICT DO NOTHING;

-- ----------------------------------------------------------------- dim_mesh
INSERT INTO mart.dim_mesh (mesh_key, descriptor_ui, descriptor_name) VALUES (-1, 'UNKNOWN', 'Unknown');

INSERT INTO mart.dim_mesh (descriptor_ui, descriptor_name)
SELECT descriptor_ui, mode() WITHIN GROUP (ORDER BY descriptor_name)
FROM   staging.stg_mesh_heading
WHERE  descriptor_ui IS NOT NULL
GROUP  BY descriptor_ui;

-- ----------------------------------------------------------------- dim_keyword
INSERT INTO mart.dim_keyword (keyword_key, keyword_norm, keyword_display) VALUES (-1, 'unknown', 'Unknown');

INSERT INTO mart.dim_keyword (keyword_norm, keyword_display)
SELECT lower(regexp_replace(trim(keyword), '\s+', ' ', 'g')),
       mode() WITHIN GROUP (ORDER BY keyword)
FROM   staging.stg_keyword
WHERE  nullif(trim(keyword), '') IS NOT NULL
GROUP  BY 1;

-- ----------------------------------------------------------------- dim_publication_type
INSERT INTO mart.dim_publication_type (publication_type_key, type_name, category)
VALUES (-1, 'Unknown', 'Other');

INSERT INTO mart.dim_publication_type (type_name, ui, category, is_funding_type)
SELECT type_name, ui, category, is_funding_type FROM ref.publication_type_category;

-- types present in the data but missing from the seed -> category "Other"
INSERT INTO mart.dim_publication_type (type_name, ui, category, is_funding_type)
SELECT DISTINCT ON (lower(p.type_name)) p.type_name, p.ui, 'Other', false
FROM   staging.stg_publication_type p
WHERE  p.type_name IS NOT NULL
  AND  NOT EXISTS (SELECT 1 FROM mart.dim_publication_type d WHERE lower(d.type_name) = lower(p.type_name))
ORDER  BY lower(p.type_name), p.ui NULLS LAST;
