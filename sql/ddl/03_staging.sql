-- =============================================================================
-- 03_staging.sql — Raw landing tables (one per XML entity)
-- Text columns only: typing and business rules happen in core/mart.
-- Tables are truncated and reloaded on each run (full load, V1).
-- =============================================================================

CREATE TABLE IF NOT EXISTS staging.stg_article (
    run_id               integer NOT NULL,
    source_file          text    NOT NULL,
    pmid                 text    NOT NULL,
    medline_status       text,
    publication_status   text,
    pub_model            text,
    article_title        text,
    abstract_text        text,
    abstract_is_structured text,
    doi                  text,
    pub_year             text,
    pub_month            text,
    pub_day              text,
    pub_season           text,
    medline_date         text,
    created_year         text,
    created_month        text,
    created_day          text,
    journal_nlm_id       text,
    journal_title        text,
    journal_iso_abbrev   text,
    journal_medline_ta   text,
    issn_print           text,
    issn_electronic      text,
    issn_linking         text,
    journal_country      text
);

CREATE TABLE IF NOT EXISTS staging.stg_author (
    run_id           integer  NOT NULL,
    pmid             text     NOT NULL,
    author_position  integer  NOT NULL,
    last_name        text,
    fore_name        text,
    initials         text,
    suffix           text,
    collective_name  text,
    orcid            text,
    valid_yn         text,
    affiliation      text,      -- first affiliation only (limitation L2)
    nb_affiliations  integer
);

CREATE TABLE IF NOT EXISTS staging.stg_mesh_heading (
    run_id              integer NOT NULL,
    pmid                text    NOT NULL,
    descriptor_ui       text,
    descriptor_name     text,
    descriptor_major_yn text,
    nb_qualifiers       integer,
    any_qualifier_major boolean
);

CREATE TABLE IF NOT EXISTS staging.stg_keyword (
    run_id    integer NOT NULL,
    pmid      text    NOT NULL,
    keyword   text,
    major_yn  text
);

CREATE TABLE IF NOT EXISTS staging.stg_publication_type (
    run_id    integer NOT NULL,
    pmid      text    NOT NULL,
    ui        text,
    type_name text
);

CREATE TABLE IF NOT EXISTS staging.stg_language (
    run_id   integer NOT NULL,
    pmid     text    NOT NULL,
    position integer NOT NULL,
    code     text
);
