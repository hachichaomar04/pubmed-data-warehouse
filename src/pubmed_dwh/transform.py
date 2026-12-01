"""Transform: seeds -> ref, staging -> core -> mart (full reload, one transaction).

    python -m pubmed_dwh.transform [--until core]

The SQL lives in sql/transform/*.sql and runs in file-name order:
  1x_ = reference data, 2x_ = core layer, 3x_ = mart layer.
"""

from __future__ import annotations

import argparse
import sys
import time

import psycopg

from .config import PROJECT_ROOT, SQL_DIR
from .db import connect, run_sql_file

SEEDS = PROJECT_ROOT / "seeds"


def copy_csv(conn: psycopg.Connection, table: str, columns: list[str], csv_name: str) -> None:
    with conn.cursor().copy(
        f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT csv, HEADER true)"
    ) as cp:
        cp.write((SEEDS / csv_name).read_bytes())


def load_seeds(conn: psycopg.Connection) -> None:
    conn.execute("TRUNCATE ref.country_alias, ref.country, ref.language, ref.publication_type_category")
    copy_csv(conn, "ref.country", ["iso2", "iso3", "country_name", "official_name", "continent"], "country.csv")
    copy_csv(conn, "ref.language", ["code", "language_name"], "language.csv")
    copy_csv(conn, "ref.publication_type_category", ["type_name", "ui", "category", "is_funding_type"],
             "publication_type_category.csv")
    conn.execute("CREATE TEMP TABLE tmp_alias (alias text, iso2 char(2), kind text) ON COMMIT DROP")
    copy_csv(conn, "tmp_alias", ["alias", "iso2", "kind"], "country_alias.csv")


def run_transform(conn: psycopg.Connection, until: str | None = None) -> list[str]:
    load_seeds(conn)
    done = []
    for path in sorted((SQL_DIR / "transform").glob("*.sql")):
        if until == "core" and path.name >= "3":
            break
        t0 = time.perf_counter()
        run_sql_file(conn, path)
        done.append(f"{path.name} ({time.perf_counter() - t0:.1f}s)")
    return done


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--until", choices=["core", "mart"], default="mart")
    args = parser.parse_args()
    with connect() as conn:
        for step in run_transform(conn, args.until):
            print(f"[ok] {step}")
        conn.commit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
