-- =============================================================================
-- 22_core_affiliation.sql — Parse each distinct affiliation text
--   country (Q12): segments are scanned from the END of the first institution
--     (text before ';'); the last segment containing a known alias wins.
--     Candidates per segment: whole segment, its last 1..4 words (US state
--     abbreviations only as the very last word) and its first 1..4 words
--     (country names only, e.g. "Canada V6H 3Z6").
--   institution (L3): first segment with an institution keyword that is not a
--     department/division/unit.
--   city: closest segment before the country segment that is not itself a
--     state/province.
-- =============================================================================

DROP TABLE IF EXISTS core.affiliation CASCADE;

CREATE TABLE core.affiliation AS
WITH aff AS (
    SELECT DISTINCT affiliation_clean
    FROM   core.author_signature
    WHERE  affiliation_clean IS NOT NULL
),
seg AS (
    -- part = position between ';' (several institutions, or ';' used as separator)
    -- ord  = global position of the segment in the text
    SELECT a.affiliation_clean,
           p.part::int                                                   AS part,
           (p.part * 100 + t.ord)::int                                   AS ord,
           trim(t.seg)                                                   AS seg,
           regexp_replace(ref.norm_text(regexp_replace(regexp_replace(t.seg, '\([^)]*\)', ' ', 'g'),
                                                       '\d+', ' ', 'g')),
                          '( and| etc| e mail)+$', '')                   AS n
    FROM   aff a,
           regexp_split_to_table(a.affiliation_clean, ';') WITH ORDINALITY AS p(txt, part),
           regexp_split_to_table(p.txt, ',') WITH ORDINALITY AS t(seg, ord)
),
words AS (
    SELECT s.*, string_to_array(s.n, ' ') AS w, cardinality(string_to_array(s.n, ' ')) AS nw
    FROM   seg s
    WHERE  s.n IS NOT NULL AND s.n <> ''
),
cand AS (
    SELECT w.affiliation_clean, w.part, w.ord, al.iso2, al.kind
    FROM   words w JOIN ref.country_alias al ON al.alias_norm = w.n
    UNION ALL
    SELECT w.affiliation_clean, w.part, w.ord, al.iso2, al.kind
    FROM   words w
    CROSS  JOIN generate_series(1, 4) k
    JOIN   ref.country_alias al
           ON  k < w.nw
           AND al.alias_norm = array_to_string(w.w[w.nw - k + 1:], ' ')
           AND (al.kind <> 'abbr' OR k = 1)
    UNION ALL
    SELECT w.affiliation_clean, w.part, w.ord, al.iso2, al.kind
    FROM   words w
    CROSS  JOIN generate_series(1, 4) k
    JOIN   ref.country_alias al
           ON  k < w.nw
           AND al.alias_norm = array_to_string(w.w[1:k], ' ')
           AND al.kind = 'name'
),
best AS (
    -- first institution part that contains a country, then its last matching segment
    SELECT DISTINCT ON (affiliation_clean) affiliation_clean, part AS country_part, ord AS country_ord, iso2, kind
    FROM   cand
    ORDER  BY affiliation_clean, part, ord DESC,
              CASE kind WHEN 'name' THEN 0 WHEN 'region' THEN 1 WHEN 'abbr' THEN 2 ELSE 3 END
),
inst AS (
    -- rank 0: university / hospital, rank 1: institute / centre / foundation...,
    -- rank 2: school / college / clinic... ; then the first segment in the text
    SELECT DISTINCT ON (affiliation_clean) affiliation_clean, seg AS institution_name
    FROM (
        SELECT s.*,
               CASE WHEN seg ~* '(univ|hospital|h[oô]pital|ospedale|klinikum|spital)' THEN 0
                    WHEN seg ~* '(institut|cent(er|re)\M|foundation|agency|\mnhs\M|consortium|council|ministry|\minc\M|\mltd\M)' THEN 1
                    ELSE 2 END AS rnk
        FROM seg s
        WHERE seg ~* '(univ|hospital|h[oô]pital|ospedale|klinik|spital|clinic|institut|cent(er|re)\M|college|school|agency|foundation|academy|council|ministry|consortium|\minc\M|\mltd\M|\mnhs\M)'
          AND seg !~* '^\s*(the\s+)?(department|dept|division|section|unit|service|laboratory|lab|program|programme|faculty|clinical|clinic of)\M'
    ) r
    ORDER  BY affiliation_clean, part, rnk, ord
),
seg_kind AS (
    SELECT s.*,
           al.kind,
           lead(al.kind) OVER (PARTITION BY s.affiliation_clean ORDER BY s.ord) AS next_kind
    FROM   seg s
    LEFT   JOIN ref.country_alias al ON al.alias_norm = s.n
),
city AS (
    -- closest segment before the country one; a state name counts as a city only
    -- when followed by a state abbreviation ("New York, NY", "Washington, DC")
    SELECT DISTINCT ON (s.affiliation_clean) s.affiliation_clean,
           nullif(trim(regexp_replace(s.seg, '[0-9-]+', '', 'g')), '') AS city
    FROM   seg_kind s
    JOIN   best b ON b.affiliation_clean = s.affiliation_clean
    WHERE  (s.ord < b.country_ord OR (s.ord = b.country_ord AND b.kind = 'city'))
      AND  s.part = b.country_part
      AND  coalesce(s.kind, '') NOT IN ('abbr', 'name')
      AND  NOT (coalesce(s.kind, '') = 'region' AND s.next_kind IS DISTINCT FROM 'abbr')
      AND  s.seg ~ '[A-Za-z]'
      AND  s.seg !~* '(univ|hospital|institut|cent(er|re)\M|department|school|college|clinic)'
    ORDER  BY s.affiliation_clean, s.ord DESC
)
SELECT a.affiliation_clean,
       md5(lower(a.affiliation_clean)) AS affiliation_hash,
       i.institution_name,
       c.city,
       b.iso2                          AS country_iso2,
       b.kind                          AS country_match_kind
FROM   aff a
LEFT   JOIN best b USING (affiliation_clean)
LEFT   JOIN inst i USING (affiliation_clean)
LEFT   JOIN city c USING (affiliation_clean);

-- md5 instead of the raw text: long affiliations can exceed the btree key size limit
CREATE INDEX ix_core_affiliation_hash ON core.affiliation (affiliation_hash);
