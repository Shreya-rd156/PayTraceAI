"""Shared test setup. Tests use their own database, never your real one."""

import os

# This must happen before anything from "app" is imported.
os.environ["DB_NAME"] = "paytrace_test"
os.environ["LLM_PROVIDER"] = "mock"
os.environ["COOKIE_SECURE"] = "false"

import psycopg
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import AppSession, build_url
from app.main import app
from app.models import User
from app.security import login_limiter
from datagen.generate import ALL_TABLES
from scripts.create_reviewer import create_reviewer
from scripts.setup_database import setup_database
from tests.helpers import REVIEWER_EMAIL, REVIEWER_PASSWORD

owner_engine = create_engine(
    build_url(settings.db_owner_user, settings.db_owner_password)
)


@pytest.fixture(scope="session", autouse=True)
def test_database():
    """Build a fresh paytrace_test database once for the whole test run."""
    with psycopg.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname="postgres",
        user=settings.db_owner_user,
        password=settings.db_owner_password,
        sslmode=settings.db_sslmode,
        autocommit=True,
    ) as connection:
        connection.execute("DROP DATABASE IF EXISTS paytrace_test WITH (FORCE)")
        connection.execute("CREATE DATABASE paytrace_test")
    setup_database()


@pytest.fixture(autouse=True)
def empty_tables(test_database):
    """Every test starts with empty tables and one reviewer."""
    checkpoints = (
        "checkpoints.checkpoints, checkpoints.checkpoint_blobs, "
        "checkpoints.checkpoint_writes"
    )
    with owner_engine.begin() as connection:
        connection.execute(
            text(f"TRUNCATE users, {ALL_TABLES}, {checkpoints} RESTART IDENTITY")
        )
    create_reviewer(REVIEWER_EMAIL, REVIEWER_PASSWORD)
    login_limiter.failures.clear()


@pytest.fixture
def owner_session():
    """The owner login, used to insert test data and to look at everything."""
    with Session(owner_engine) as session:
        yield session


@pytest.fixture
def session():
    """The normal backend login."""
    with AppSession() as app_session:
        yield app_session


@pytest.fixture
def reviewer(session):
    return session.query(User).one()


@pytest.fixture
def client():
    """A visitor who is not logged in."""
    return TestClient(app)


@pytest.fixture
def reviewer_client(client):
    response = client.post(
        "/api/auth/login",
        json={"email": REVIEWER_EMAIL, "password": REVIEWER_PASSWORD},
    )
    assert response.status_code == 200
    return client
