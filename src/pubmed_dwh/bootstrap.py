"""One-time creation of the application role and database (run by a human).

    python -m pubmed_dwh.bootstrap

Connects as the PostgreSQL administrator (PG_SUPERUSER, default 'postgres').
Its password is asked interactively and never stored. Then:
  1. creates/updates the role DWH_USER with the password from .env,
  2. creates the database DWH_DB owned by that role,
  3. installs the 'unaccent' extension in it.
Idempotent: safe to run several times.
"""

from __future__ import annotations

import getpass
import sys

import psycopg
from psycopg import sql

from .config import settings


def main() -> int:
    if not settings.password:
        print("DWH_PASSWORD is empty: copy .env.example to .env and set it first.")
        return 1

    admin_pw = getpass.getpass(f"Password of PostgreSQL user '{settings.pg_superuser}' (input hidden): ")
    admin = dict(user=settings.pg_superuser, password=admin_pw)

    try:
        with psycopg.connect(**settings.conninfo(dbname="postgres", **admin), autocommit=True) as conn:
            role_exists = conn.execute("SELECT 1 FROM pg_roles WHERE rolname = %s", (settings.user,)).fetchone()
            verb = "ALTER" if role_exists else "CREATE"
            conn.execute(sql.SQL(verb + " ROLE {} LOGIN PASSWORD {}").format(
                sql.Identifier(settings.user), sql.Literal(settings.password)))
            print(f"[ok] role '{settings.user}' {'updated' if role_exists else 'created'}")

            db_exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (settings.dbname,)).fetchone()
            if not db_exists:
                conn.execute(sql.SQL("CREATE DATABASE {} OWNER {} ENCODING 'UTF8' TEMPLATE template0").format(
                    sql.Identifier(settings.dbname), sql.Identifier(settings.user)))
                print(f"[ok] database '{settings.dbname}' created")
            else:
                print(f"[ok] database '{settings.dbname}' already exists")

        with psycopg.connect(**settings.conninfo(**admin), autocommit=True) as conn:
            conn.execute("CREATE EXTENSION IF NOT EXISTS unaccent")
            print("[ok] extension 'unaccent' installed")
    except psycopg.OperationalError as exc:
        print(f"[error] cannot connect as '{settings.pg_superuser}': {exc}")
        return 1

    print("\nBootstrap done. Next step: python -m pubmed_dwh.init_db")
    return 0


if __name__ == "__main__":
    sys.exit(main())
