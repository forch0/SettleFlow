"""Pytest fixtures.

Database tests run against a real PostgreSQL — either the URL in
``TEST_DATABASE_URL`` (CI / local dev) or a throwaway Postgres container via
testcontainers. Each test wraps its work in an outer transaction that is
rolled back, so tests are isolated without recreating the schema.
"""

import os
import tempfile
from collections.abc import Iterator

# Must run before any `app` import: settings are cached on first use.
os.environ.setdefault("SETTLEFLOW_STORAGE_DIR", tempfile.mkdtemp(prefix="sf-storage-"))
# Tests drive processing directly via process_import_job — never touch a broker.
os.environ.setdefault("SETTLEFLOW_DISPATCH_MODE", "disabled")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

import app.model_registry  # noqa: F401  (populate Base.metadata)
from app.core.database import Base, get_db
from app.main import create_app


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        yield url
        return
    from testcontainers.postgres import PostgresContainer

    with PostgresContainer("postgres:16-alpine") as postgres:
        # testcontainers emits a psycopg2 URL; we use psycopg v3.
        yield postgres.get_connection_url().replace("postgresql+psycopg2", "postgresql+psycopg")


@pytest.fixture(scope="session")
def engine(database_url: str) -> Iterator[Engine]:
    eng = create_engine(database_url)
    Base.metadata.create_all(eng)
    yield eng
    Base.metadata.drop_all(eng)
    eng.dispose()


@pytest.fixture
def db_session(engine: Engine) -> Iterator[Session]:
    """Session bound to an outer transaction, rolled back after each test.

    ``join_transaction_mode="create_savepoint"`` means service-level
    ``commit()``/``rollback()`` operate on savepoints — a production
    rollback restores to the last commit rather than destroying the
    fixture rows, so failure paths are exercisable in tests.
    """
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    if transaction.is_active:
        transaction.rollback()
    connection.close()


@pytest.fixture
def client(db_session: Session) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
