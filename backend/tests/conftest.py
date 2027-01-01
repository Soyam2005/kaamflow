import os
import sys
import tempfile
from pathlib import Path

# Set before the app is imported. TEST_DATABASE_URL runs the same tests on Postgres.
os.environ["DATABASE_URL"] = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/test.db"
os.environ.update(READ_ENV_FILE="0", DEMO_LOGIN="1", BANK_DELAY="0", STEP_DELAY="0", LLM_API_KEY="", KAAMFLOW_CRASH_AT="")
sys.path.insert(0, str(Path(__file__).parents[1]))

import pytest
from fastapi.testclient import TestClient


@pytest.fixture(scope="session")
def server():
    from app.main import app
    with TestClient(app) as c:
        yield c


def signed_in(**body):
    from app.main import app
    c = TestClient(app)
    assert c.post("/api/login/demo", json=body).status_code == 200
    return c


@pytest.fixture(scope="session")
def api(server):
    """Signed in as the sample manager."""
    return signed_in(role="manager")


@pytest.fixture(scope="session")
def shopper(server):
    """Signed in as the sample customer, Ananya."""
    return signed_in(role="customer")
