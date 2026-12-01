"""Integration tests of the gold layer (schema mart).

They read the loaded warehouse, so run the pipeline first:
    python -m pubmed_dwh.pipeline
They are skipped automatically when PostgreSQL is not reachable.
"""

from __future__ import annotations

import pytest

psycopg = pytest.importorskip("psycopg")

from pubmed_dwh.db import connect  # noqa: E402

DIMENSIONS = {
    "dim_date": "date_key", "dim_country": "country_key", "dim_journal": "journal_key",
    "dim_affiliation": "affiliation_key", "dim_author": "author_key", "dim_language": "language_key",
    "dim_article_status": "status_key", "dim_mesh": "mesh_key", "dim_keyword": "keyword_key",
    "dim_publication_type": "publication_type_key",
}
FACTS = ["fact_article", "fact_authorship"]
BRIDGES = ["bridge_article_mesh", "bridge_article_keyword", "bridge_article_publication_type"]
ROLE_VIEWS = ["vue_date_publication", "vue_date_creation", "vue_country_journal", "vue_country_author"]


@pytest.fixture(scope="module")
def conn():
    try:
        c = connect()
    except psycopg.OperationalError as exc:
        pytest.skip(f"PostgreSQL not reachable: {exc}")
    if c.execute("SELECT count(*) FROM mart.fact_article").fetchone()[0] == 0:
        pytest.skip("mart is empty: run python -m pubmed_dwh.pipeline first")
    yield c
    c.close()


def scalar(conn, sql: str):
    return conn.execute(sql).fetchone()[0]


# ----------------------------------------------------------------- structure
def test_all_gold_objects_exist(conn):
    rows = conn.execute(
        "SELECT relname FROM pg_class WHERE relnamespace = 'mart'::regnamespace AND relkind IN ('r','v')"
    ).fetchall()
    names = {r[0] for r in rows}
    assert set(DIMENSIONS) | set(FACTS) | set(BRIDGES) | set(ROLE_VIEWS) <= names


def test_no_foreign_key_between_facts(conn):
    n = scalar(conn, "SELECT count(*) FROM pg_constraint WHERE contype = 'f' "
                     "AND conrelid = 'mart.fact_authorship'::regclass "
                     "AND confrelid = 'mart.fact_article'::regclass")
    assert n == 0, "the two facts must be combined by drill-across, not by a FK"


def test_snowflake_links_to_country(conn):
    targets = {r[0] for r in conn.execute(
        "SELECT conrelid::regclass::text FROM pg_constraint WHERE contype = 'f' "
        "AND confrelid = 'mart.dim_country'::regclass").fetchall()}
    assert targets == {"mart.dim_journal", "mart.dim_affiliation"}


def test_fact_keys_have_foreign_keys(conn):
    """Every *_key column of a fact or bridge (except the fact_article surrogate key) is a FK."""
    # information_schema gives bare table names, regclass gives schema-qualified ones -> normalise
    fk_cols = {(t.split(".")[-1], c) for t, c in conn.execute("""
        SELECT con.conrelid::regclass::text, a.attname
        FROM   pg_constraint con
        JOIN   pg_attribute a ON a.attrelid = con.conrelid AND a.attnum = ANY (con.conkey)
        WHERE  con.contype = 'f' AND con.connamespace = 'mart'::regnamespace""").fetchall()}
    key_cols = {(t, c) for t, c in conn.execute("""
        SELECT table_name, column_name FROM information_schema.columns
        WHERE  table_schema = 'mart' AND column_name LIKE '%key'
          AND  (table_name LIKE 'bridge%'
                OR (table_name LIKE 'fact%' AND column_name <> 'article_key'))""").fetchall()}
    assert key_cols - fk_cols == set()


# ----------------------------------------------------------------- grain
def test_fact_article_one_row_per_pmid(conn):
    assert scalar(conn, "SELECT count(*) - count(DISTINCT pmid) FROM mart.fact_article") == 0
    assert scalar(conn, "SELECT count(*) FROM mart.fact_article") == \
        scalar(conn, "SELECT count(DISTINCT pmid) FROM staging.stg_article")


def test_fact_authorship_one_row_per_signature(conn):
    assert scalar(conn, "SELECT count(*) FROM (SELECT pmid, author_position FROM mart.fact_authorship "
                        "GROUP BY 1, 2 HAVING count(*) > 1) d") == 0


# ----------------------------------------------------------------- unknown members
@pytest.mark.parametrize("table,key", DIMENSIONS.items())
def test_unknown_member_present(conn, table, key):
    assert scalar(conn, f"SELECT count(*) FROM mart.{table} WHERE {key} = -1") == 1


def test_no_null_foreign_key(conn):
    for table in FACTS + BRIDGES:
        cols = [r[0] for r in conn.execute(
            "SELECT column_name FROM information_schema.columns "
            "WHERE table_schema = 'mart' AND table_name = %s AND column_name LIKE '%%key'", (table,))]
        for col in cols:
            assert scalar(conn, f"SELECT count(*) FROM mart.{table} WHERE {col} IS NULL") == 0, f"{table}.{col}"


# ----------------------------------------------------------------- business consistency
def test_nb_authors_matches_authorship(conn):
    assert scalar(conn, "SELECT sum(nb_authors) FROM mart.fact_article") == \
        scalar(conn, "SELECT count(*) FROM mart.fact_authorship")


def test_one_first_and_one_last_author_per_article(conn):
    with_authors = scalar(conn, "SELECT count(*) FROM mart.fact_article WHERE nb_authors > 0")
    assert scalar(conn, "SELECT count(*) FROM mart.fact_authorship WHERE is_first_author") == with_authors
    assert scalar(conn, "SELECT count(*) FROM mart.fact_authorship WHERE is_last_author") == with_authors


def test_is_international_flag(conn):
    assert scalar(conn, "SELECT count(*) FROM mart.fact_article "
                        "WHERE is_international <> (nb_countries >= 2)") == 0


def test_shared_keys_identical_in_both_facts(conn):
    assert scalar(conn, """
        SELECT count(*) FROM mart.fact_authorship s JOIN mart.fact_article a USING (pmid)
        WHERE s.journal_key <> a.journal_key OR s.pub_date_key <> a.pub_date_key""") == 0


def test_last_run_all_checks_passed(conn):
    run_id = scalar(conn, "SELECT max(run_id) FROM meta.etl_run WHERE finished_at IS NOT NULL")
    assert scalar(conn, f"SELECT status FROM meta.etl_run WHERE run_id = {run_id}") == "success"
    assert scalar(conn, f"SELECT count(*) FROM meta.dq_check_result WHERE run_id = {run_id} AND NOT passed") == 0
