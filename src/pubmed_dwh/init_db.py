"""Create (or update) all warehouse objects from sql/ddl/*.sql, in file order.

    python -m pubmed_dwh.init_db

Runs as the application user, in a single transaction: either every script
succeeds or nothing is changed. All scripts are idempotent (IF NOT EXISTS /
CREATE OR REPLACE), so the command can be re-run safely.
"""

from __future__ import annotations

import sys

from .config import SQL_DIR, settings
from .db import connect, run_sql_file


def main() -> int:
    scripts = sorted((SQL_DIR / "ddl").glob("*.sql"))
    with connect() as conn:
        for path in scripts:
            run_sql_file(conn, path)
            print(f"[ok] {path.name}")
        conn.commit()

        rows = conn.execute(
            """
            SELECT table_schema, table_type, count(*)
            FROM information_schema.tables
            WHERE table_schema IN ('staging', 'core', 'mart', 'meta', 'ref')
            GROUP BY 1, 2 ORDER BY 1, 2
            """
        ).fetchall()
    print(f"\nObjects in database '{settings.dbname}':")
    for schema, kind, n in rows:
        print(f"  {schema:<8} {kind:<11} {n}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
