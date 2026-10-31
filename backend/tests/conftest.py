import os

from sqlalchemy.engine import make_url

from app.core.config import get_settings

# Point the whole app at a separate test database BEFORE the app is imported.
_test_url = make_url(get_settings().database_url).set(database="operation_shadow_test")
os.environ["DATABASE_URL"] = _test_url.render_as_string(hide_password=False)
# Tests call the processing code directly, so no background tasks should start by themselves.
os.environ["AUTO_PROCESS"] = "false"
# Rate limits are switched on only inside tests/test_rate_limit.py.
os.environ["RATE_LIMIT_ENABLED"] = "false"
get_settings.cache_clear()
assert make_url(get_settings().database_url).database == "operation_shadow_test"
assert get_settings().auto_process is False

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.db.session import engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def migrated_database():
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean_tables(migrated_database):
    with engine.begin() as conn:
        # Safety: refuse to wipe anything except the test database.
        assert conn.engine.url.database == "operation_shadow_test"
        conn.execute(text("TRUNCATE users, cases, audit_events, datasets RESTART IDENTITY CASCADE"))
    yield


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client