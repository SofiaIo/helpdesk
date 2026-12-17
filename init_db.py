"""Создание схемы базы данных: python -m app.init_db"""

from pathlib import Path

import psycopg
from psycopg import sql

from app.config import Settings, settings

SCHEMA_FILE = Path(__file__).resolve().parent.parent / "schema.sql"


def init_db(cfg: Settings = settings) -> None:
    with psycopg.connect(cfg.psycopg_url, autocommit=True) as conn:
        conn.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {}").format(sql.Identifier(cfg.schema)))
        conn.execute(sql.SQL("SET search_path TO {}").format(sql.Identifier(cfg.schema)))
        conn.execute(SCHEMA_FILE.read_text(encoding="utf-8"))


if __name__ == "__main__":
    init_db()
    print(f"Схема {settings.schema} создана")
