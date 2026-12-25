"""The API runs, the tables exist, and the models match the migration."""

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.database import app_engine
from scripts.setup_database import setup_database


def test_health_reports_connected_database(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_all_tables_exist():
    inspector = inspect(app_engine)
    assert set(inspector.get_table_names()) == {
        "alembic_version",
        "orders",
        "gateway_transactions",
        "bank_settlements",
        "users",
        "cases",
        "agent_runs",
        "agent_steps",
        "proposals",
        "corrections",
        "audit_log",
    }
    assert set(inspector.get_table_names("eval")) == {"answers", "runs", "results"}


def test_models_match_migrations():
    # Fails if someone edits models.py and forgets to write a migration.
    command.check(Config("alembic.ini"))


def test_setup_can_run_twice():
    setup_database()
