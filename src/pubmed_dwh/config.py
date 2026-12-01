"""Configuration loaded from the environment / the project .env file."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SQL_DIR = PROJECT_ROOT / "sql"

load_dotenv(PROJECT_ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    host: str = os.getenv("DWH_HOST", "localhost")
    port: int = int(os.getenv("DWH_PORT", "5432"))
    dbname: str = os.getenv("DWH_DB", "pubmed_dwh")
    user: str = os.getenv("DWH_USER", "dwh_user")
    password: str = os.getenv("DWH_PASSWORD", "")
    pg_superuser: str = os.getenv("PG_SUPERUSER", "postgres")
    data_dir: Path = PROJECT_ROOT / os.getenv("DATA_DIR", "data")

    def conninfo(self, *, dbname: str | None = None, user: str | None = None,
                 password: str | None = None) -> dict:
        return {
            "host": self.host,
            "port": self.port,
            "dbname": dbname or self.dbname,
            "user": user or self.user,
            "password": self.password if password is None else password,
        }


settings = Settings()
