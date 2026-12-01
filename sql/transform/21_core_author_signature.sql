-- =============================================================================
-- 21_core_author_signature.sql — One row per (PMID, author position)
--   * duplicates of the same PMID (identical files) collapse on (pmid, position)
--   * author natural key: normalised "last|fore" or "group:<name>" (Q9, Q10)
--   * affiliation cleaned: e-mails and "Electronic address:" removed (Q11)
-- =============================================================================

DROP TABLE IF EXISTS core.author_signature CASCADE;

CREATE TABLE core.author_signature AS
WITH dedup AS (
    SELECT DISTINCT ON (pmid, author_position) *
    FROM   staging.stg_author
    ORDER  BY pmid, author_position
)
SELECT d.pmid::bigint                                  AS pmid,
       d.author_position,
       max(d.author_position) OVER (PARTITION BY d.pmid) AS last_position,
       d.collective_name IS NOT NULL                   AS is_collective,
       CASE WHEN d.collective_name IS NOT NULL
            THEN 'group:' || coalesce(ref.norm_text(d.collective_name), '?')
            ELSE coalesce(ref.norm_text(d.last_name), '') || '|' || coalesce(ref.norm_text(d.fore_name), '')
       END                                             AS author_nk,
       coalesce(d.last_name, d.collective_name)        AS last_name,
       d.fore_name,
       d.initials,
       d.orcid,
       d.affiliation                                   AS affiliation_raw,
       nullif(trim(BOTH ' .,;' FROM regexp_replace(
                regexp_replace(
                    regexp_replace(d.affiliation, '\s*Electronic address:\s*\S*', '', 'gi'),
                    '\S+@\S+', '', 'g'),
                '\s+', ' ', 'g')), '')                 AS affiliation_clean
FROM dedup d;

ALTER TABLE core.author_signature ADD PRIMARY KEY (pmid, author_position);
