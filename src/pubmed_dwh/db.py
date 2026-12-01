"""Database helpers."""

from __future__ import annotations

from pathlib import Path

import psycopg

from .config import settings


def connect(**overrides) -> psycopg.Connection:
    """Connection to the data warehouse as the application user."""
    return psycopg.connect(**settings.conninfo(**overrides))


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    """Execute a whole SQL file (several statements) in the current transaction."""
    conn.execute(path.read_text(encoding="utf-8"))
