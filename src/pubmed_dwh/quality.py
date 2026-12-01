"""Data-quality checks, stored in meta.dq_check_result for every run.

Each check compares an expected value (computed from the source or a fixed
rule) with the actual value in the warehouse. Kinds:
  "eq"  -> actual must equal expected
  "min" -> actual must be >= expected (coverage thresholds, in %)
"""

from __future__ import annotations

from dataclasses import dataclass

import psycopg

from .config import settings


@dataclass(frozen=True)
class Check:
    name: str
    layer: str
    expected_sql: str
    actual_sql: str
    kind: str = "eq"
    details: str = ""


CHECKS: list[Check] = [
    # --- reconciliation source -> staging
    Check("files_all_logged", "staging",
          "SELECT %(nb_files)s",
          "SELECT count(*) FROM meta.etl_file_log WHERE run_id = %(run_id)s",
          details="every XML file has a load-log row"),
    Check("files_valid_repaired_quarantined", "staging",
          "SELECT %(nb_files)s",
          "SELECT count(*) FILTER (WHERE status IN ('valid','repaired','quarantined')) "
          "FROM meta.etl_file_log WHERE run_id = %(run_id)s",
          details="valid + repaired + quarantined = files"),
    Check("staging_articles_vs_file_log", "staging",
          "SELECT sum(nb_articles) FROM meta.etl_file_log WHERE run_id = %(run_id)s",
          "SELECT count(*) FROM staging.stg_article"),
    # --- staging -> mart completeness
    Check("fact_article_one_row_per_pmid", "mart",
          "SELECT count(DISTINCT pmid) FROM staging.stg_article",
          "SELECT count(*) FROM mart.fact_article"),
    Check("fact_article_pmid_unique", "mart",
          "SELECT count(*) FROM mart.fact_article",
          "SELECT count(DISTINCT pmid) FROM mart.fact_article"),
    Check("fact_authorship_one_row_per_signature", "mart",
          "SELECT count(*) FROM (SELECT DISTINCT pmid, author_position FROM staging.stg_author) s",
          "SELECT count(*) FROM mart.fact_authorship"),
    Check("nb_authors_matches_authorship", "mart",
          "SELECT sum(nb_authors) FROM mart.fact_article",
          "SELECT count(*) FROM mart.fact_authorship",
          details="article measure consistent with the authorship fact"),
    Check("authorship_pmids_exist_in_fact_article", "mart",
          "SELECT 0",
          "SELECT count(*) FROM mart.fact_authorship s "
          "WHERE NOT EXISTS (SELECT 1 FROM mart.fact_article a WHERE a.pmid = s.pmid)",
          details="drill-across consistency on the degenerate dimension pmid"),
    Check("bridge_mesh_complete", "mart",
          "SELECT count(*) FROM (SELECT DISTINCT pmid, descriptor_ui FROM staging.stg_mesh_heading) s",
          "SELECT count(*) FROM mart.bridge_article_mesh"),
    Check("bridge_publication_type_complete", "mart",
          "SELECT count(*) FROM (SELECT DISTINCT pmid, lower(type_name) FROM staging.stg_publication_type) s",
          "SELECT count(*) FROM mart.bridge_article_publication_type"),
    Check("bridge_keyword_complete", "mart",
          "SELECT count(*) FROM (SELECT DISTINCT pmid, lower(regexp_replace(trim(keyword), '\\s+', ' ', 'g')) "
          "FROM staging.stg_keyword WHERE nullif(trim(keyword), '') IS NOT NULL) s",
          "SELECT count(*) FROM mart.bridge_article_keyword"),
    # --- no unknown member where the source is always filled
    Check("no_unknown_journal", "mart", "SELECT 0",
          "SELECT count(*) FROM mart.fact_article WHERE journal_key = -1"),
    Check("no_unknown_pub_date", "mart", "SELECT 0",
          "SELECT count(*) FROM mart.fact_article WHERE pub_date_key = -1"),
    Check("no_unknown_language", "mart", "SELECT 0",
          "SELECT count(*) FROM mart.fact_article WHERE language_key = -1"),
    Check("no_unknown_author", "mart", "SELECT 0",
          "SELECT count(*) FROM mart.fact_authorship WHERE author_key = -1"),
    Check("unknown_members_present", "mart", "SELECT 10",
          "SELECT (SELECT count(*) FROM mart.dim_date WHERE date_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_country WHERE country_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_journal WHERE journal_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_affiliation WHERE affiliation_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_author WHERE author_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_language WHERE language_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_article_status WHERE status_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_mesh WHERE mesh_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_keyword WHERE keyword_key = -1) "
          "+ (SELECT count(*) FROM mart.dim_publication_type WHERE publication_type_key = -1)"),
    # --- coverage thresholds (%)
    Check("author_country_coverage_pct", "mart", "SELECT 95",
          "SELECT round(100.0 * count(*) FILTER (WHERE af.country_key <> -1) / nullif(count(*), 0), 1) "
          "FROM mart.fact_authorship s JOIN mart.dim_affiliation af USING (affiliation_key) "
          "WHERE s.affiliation_key <> -1",
          kind="min", details="% of signatures with an affiliation whose country was identified"),
    Check("journal_country_coverage_pct", "mart", "SELECT 90",
          "SELECT round(100.0 * count(*) FILTER (WHERE country_key <> -1) / nullif(count(*), 0), 1) "
          "FROM mart.dim_journal WHERE journal_key <> -1",
          kind="min", details="% of journals whose country is known (publisher records have none)"),
]


def run_checks(conn: psycopg.Connection, run_id: int) -> list[tuple]:
    params = {"run_id": run_id, "nb_files": len(list(settings.data_dir.glob("*.xml")))}
    results = []
    for c in CHECKS:
        expected = conn.execute(c.expected_sql, params).fetchone()[0]
        actual = conn.execute(c.actual_sql, params).fetchone()[0]
        passed = (actual is not None and expected is not None and
                  (actual >= expected if c.kind == "min" else actual == expected))
        conn.execute(
            "INSERT INTO meta.dq_check_result (run_id, check_name, layer, expected, actual, passed, details) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (run_id, c.name, c.layer, expected, actual, passed, c.details or None))
        results.append((c.name, c.kind, expected, actual, passed))
    return results
