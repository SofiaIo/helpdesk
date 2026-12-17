"""Тесты операций интерфейса работают с отдельной базой <префикс>_test.

База создаётся автоматически, перед прогоном в неё загружается малое наполнение,
поэтому ручной подготовки не требуется.
"""

import os

import psycopg
import pytest
from psycopg import sql

PREFIX = os.environ.get("PREFIX", "student")
MAIN_URL = os.environ.get("DATABASE_URL", f"postgresql+psycopg://app:changeme@localhost:5432/{PREFIX}")
TEST_DB = f"{PREFIX}_test"
os.environ["DATABASE_URL"] = MAIN_URL.rsplit("/", 1)[0] + "/" + TEST_DB

from app.config import settings  # noqa: E402


def ensure_database() -> None:
    main_url = MAIN_URL.replace("postgresql+psycopg://", "postgresql://", 1)
    with psycopg.connect(main_url, autocommit=True) as conn:
        exists = conn.execute("SELECT 1 FROM pg_database WHERE datname = %s", (TEST_DB,)).fetchone()
        if not exists:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(TEST_DB)))


@pytest.fixture(scope="session")
def prepared_db():
    ensure_database()
    from app.init_db import init_db
    from app.seed import seed

    init_db(settings)
    seed("small", settings)
    return settings


@pytest.fixture(scope="session")
def app(prepared_db):
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture()
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as c:
        yield c


def login_as(app, login: str, password: str):
    from fastapi.testclient import TestClient

    c = TestClient(app)
    response = c.post("/api/login", json={"login": login, "password": password})
    assert response.status_code == 200
    return c


@pytest.fixture()
def staff_client(app):
    with login_as(app, "demo", "demo") as c:
        yield c


@pytest.fixture()
def user_client(app):
    with login_as(app, "user", "user") as c:
        yield c
