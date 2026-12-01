-- =============================================================================
-- 02_ref.sql — Static reference data (filled from seeds/*.csv by the transform step)
-- =============================================================================

-- Text normalisation shared by seeds and data: lower case, no accents,
-- non-letters -> space, single spaces. ("P.R. China" -> "p r china", "España" -> "espana")
-- unaccent() is STABLE; wrapping it with an explicit dictionary is the usual way
-- to expose it as IMMUTABLE for use in indexes and joins.
CREATE OR REPLACE FUNCTION ref.norm_text(t text) RETURNS text
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS
$$ SELECT nullif(trim(regexp_replace(lower(public.unaccent('public.unaccent'::regdictionary, t)),
                                     '[^a-z]+', ' ', 'g')), '') $$;

CREATE TABLE IF NOT EXISTS ref.country (
    iso2          char(2) PRIMARY KEY,
    iso3          char(3) NOT NULL UNIQUE,
    country_name  text    NOT NULL,
    official_name text,
    continent     text    NOT NULL
);
ALTER TABLE ref.country ADD COLUMN IF NOT EXISTS official_name text;
COMMENT ON TABLE ref.country IS 'ISO 3166 country list (seeds/country.csv)';

CREATE TABLE IF NOT EXISTS ref.country_alias (
    alias_norm text    PRIMARY KEY,   -- ref.norm_text() of the raw value
    iso2       char(2) NOT NULL REFERENCES ref.country (iso2),
    kind       text    NOT NULL DEFAULT 'name'
);
ALTER TABLE ref.country_alias ADD COLUMN IF NOT EXISTS kind text NOT NULL DEFAULT 'name';
COMMENT ON TABLE ref.country_alias IS
  'Raw country variants -> ISO country. kind: name | region (US state...) | abbr (TX, ON...) | city';

CREATE TABLE IF NOT EXISTS ref.language (
    code          varchar(3) PRIMARY KEY,   -- ISO 639-2, lower case
    language_name text       NOT NULL
);
COMMENT ON TABLE ref.language IS 'ISO 639-2 language codes used by PubMed (seeds/language.csv)';

CREATE TABLE IF NOT EXISTS ref.publication_type_category (
    type_name       text    PRIMARY KEY,   -- official PubMed spelling
    ui              text,
    category        text    NOT NULL,
    is_funding_type boolean NOT NULL DEFAULT false
);
COMMENT ON TABLE ref.publication_type_category IS 'PubMed publication types grouped into analysis categories';
