import os

import psycopg
import pytest

from radar.adapters.postgres.db import migrate

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql://radar:radar@127.0.0.1:5440/radar_test"
)


@pytest.fixture
def db():
    """A clean, migrated test database. Skips when Postgres is not running."""
    try:
        conn = psycopg.connect(TEST_DATABASE_URL, autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("Postgres not running: docker compose up -d")
    with conn:
        conn.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        migrate(conn)
        yield conn
