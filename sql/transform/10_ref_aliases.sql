-- =============================================================================
-- 10_ref_aliases.sql — Build ref.country_alias
-- Input: ref.country (seed) + tmp_alias (seeds/country_alias.csv, loaded by Python)
-- Priority: manual aliases first (e.g. "georgia" = US state in this corpus),
-- then ISO names, official names and ISO3 codes of every country.
-- =============================================================================

INSERT INTO ref.country_alias (alias_norm, iso2, kind)
SELECT DISTINCT ON (ref.norm_text(alias)) ref.norm_text(alias), iso2, kind
FROM   tmp_alias
WHERE  ref.norm_text(alias) IS NOT NULL
ORDER  BY ref.norm_text(alias), iso2
ON CONFLICT (alias_norm) DO NOTHING;

INSERT INTO ref.country_alias (alias_norm, iso2, kind)
SELECT DISTINCT ON (v) v, iso2, 'name'
FROM (
    SELECT ref.norm_text(country_name)  AS v, iso2 FROM ref.country
    UNION ALL
    SELECT ref.norm_text(official_name),       iso2 FROM ref.country
) s
WHERE  v IS NOT NULL
ORDER  BY v, iso2
ON CONFLICT (alias_norm) DO NOTHING;
