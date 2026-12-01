"""Full ETL run: extract -> transform -> data-quality checks, in one transaction.

    python -m pubmed_dwh.pipeline

The run is logged in meta.etl_run. If any step raises, all changes are rolled
back and the run is marked 'failed'. If a data-quality check fails, the data is
kept for investigation but the run is marked 'failed' and the exit code is 1.
"""

from __future__ import annotations

import sys
import time
from json import dumps

from .db import connect
from .extract import run_extract
from .quality import run_checks
from .transform import run_transform

MART_TABLES = [
    "fact_article", "fact_authorship", "bridge_article_mesh", "bridge_article_keyword",
    "bridge_article_publication_type", "dim_date", "dim_journal", "dim_country", "dim_affiliation",
    "dim_author", "dim_language", "dim_article_status", "dim_mesh", "dim_keyword", "dim_publication_type",
]


def main() -> int:
    t0 = time.perf_counter()
    with connect() as conn:
        run_id = conn.execute("INSERT INTO meta.etl_run DEFAULT VALUES RETURNING run_id").fetchone()[0]
        conn.commit()
        try:
            extract_counts = run_extract(conn, run_id)
            print(f"[ok] extract   {extract_counts['files']} files {extract_counts['files_by_status']}")
            for step in run_transform(conn):
                print(f"[ok] transform {step}")
            mart_counts = {t: conn.execute(f"SELECT count(*) FROM mart.{t}").fetchone()[0] for t in MART_TABLES}
            checks = run_checks(conn, run_id)
            failed = [c for c in checks if not c[4]]
            conn.execute(
                "UPDATE meta.etl_run SET finished_at = clock_timestamp(), status = %s, row_counts = %s, error_message = %s "
                "WHERE run_id = %s",
                ("failed" if failed else "success",
                 dumps({"extract": extract_counts, "mart": mart_counts}),
                 f"{len(failed)} data-quality check(s) failed" if failed else None,
                 run_id))
            conn.commit()
        except Exception as exc:
            conn.rollback()
            conn.execute("UPDATE meta.etl_run SET finished_at = clock_timestamp(), status = 'failed', error_message = %s "
                         "WHERE run_id = %s", (str(exc)[:2000], run_id))
            conn.commit()
            raise

    print(f"\nRun {run_id} finished in {time.perf_counter() - t0:.1f}s")
    print("\nMart row counts:")
    for t, n in mart_counts.items():
        print(f"  {t:<34} {n:>7}")
    print("\nData-quality checks:")
    for name, kind, expected, actual, passed in checks:
        op = ">=" if kind == "min" else "=="
        print(f"  [{'PASS' if passed else 'FAIL'}] {name:<42} actual {actual} {op} expected {expected}")
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
