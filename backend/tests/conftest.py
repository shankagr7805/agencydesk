import os
import subprocess
import sys

TEST_DB = "postgresql+psycopg2://postgres:postgres@localhost:5432/agencydesk_test"
TEST_APP_DB = "postgresql+psycopg2://agencydesk_app:agencydesk_app_pw@localhost:5432/agencydesk_test"

# Must happen BEFORE any `from app...` import anywhere in the test session --
# app.database builds its engines at import time from these env vars.
os.environ["DATABASE_URL"] = TEST_DB
os.environ["APP_DATABASE_URL"] = TEST_APP_DB
os.environ["JWT_SECRET"] = "test-secret"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@pytest.fixture(scope="session", autouse=True)
def _migrate_test_db():
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_ROOT, env={**os.environ}, check=True,
    )
    yield


@pytest.fixture()
def seed_data(_migrate_test_db):
    from seed import run_seed
    engine = create_engine(TEST_DB, future=True)
    result = run_seed(engine)
    engine.dispose()
    return result


@pytest.fixture()
def client(seed_data):
    from app.main import app
    with TestClient(app) as c:
        yield c


def login_as(client, email, password, context_type, agency_id=None, client_id=None):
    resp = client.post("/auth/login-as", json={
        "email": email, "password": password, "context_type": context_type,
        "agency_id": agency_id, "client_id": client_id,
    })
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def nova_admin(client, seed_data):
    return login_as(client, "alice@nova.test", seed_data["password"], "staff", agency_id=seed_data["nova_id"])


@pytest.fixture()
def nova_member(client, seed_data):
    return login_as(client, "bob@nova.test", seed_data["password"], "staff", agency_id=seed_data["nova_id"])


@pytest.fixture()
def bright_admin(client, seed_data):
    return login_as(client, "carol@bright.test", seed_data["password"], "staff", agency_id=seed_data["bright_id"])


@pytest.fixture()
def bright_member(client, seed_data):
    return login_as(client, "dave@bright.test", seed_data["password"], "staff", agency_id=seed_data["bright_id"])


@pytest.fixture()
def acme_client_user(client, seed_data):
    """frank@freelance.test acting as a client_user for Acme Corp (Nova Digital)."""
    return login_as(client, "frank@freelance.test", seed_data["password"], "client", client_id=seed_data["acme_id"])


@pytest.fixture()
def initech_client_user(client, seed_data):
    """The SAME frank@freelance.test acting as a client_user for Initech (Bright Studio)."""
    return login_as(client, "frank@freelance.test", seed_data["password"], "client", client_id=seed_data["initech_id"])


@pytest.fixture()
def bob_as_globex_client(client, seed_data):
    """bob@nova.test -- an agency_member at Nova Digital -- acting as a client_user
    for Globex Inc (Bright Studio). The cross-tenant identity edge case."""
    return login_as(client, "bob@nova.test", seed_data["password"], "client", client_id=seed_data["globex_id"])
