"""PostgreSQL itself stops each login from doing more than its job."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import ProgrammingError

from app.database import agent_engine, app_engine
from evaluation.scoring import evaluator_engine

BUSINESS_TABLES = ["orders", "gateway_transactions", "bank_settlements"]


@pytest.mark.parametrize("table", BUSINESS_TABLES)
def test_agent_can_read_business_records(table):
    with agent_engine.connect() as connection:
        connection.execute(text(f"SELECT * FROM {table}"))


@pytest.mark.parametrize("table", ["users", "proposals", "corrections", "eval.answers"])
def test_agent_cannot_read_other_tables(table):
    with agent_engine.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            connection.execute(text(f"SELECT * FROM {table}"))


@pytest.mark.parametrize("table", BUSINESS_TABLES)
def test_agent_cannot_change_records_even_without_read_only_mode(table):
    with agent_engine.connect() as connection:
        # Switch off the second lock to prove the permissions work alone.
        connection.execute(text("SET TRANSACTION READ WRITE"))
        with pytest.raises(ProgrammingError, match="permission denied"):
            connection.execute(text(f"DELETE FROM {table}"))


@pytest.mark.parametrize(
    "statement",
    [
        "SELECT * FROM eval.answers",
        "DELETE FROM audit_log",
        "UPDATE audit_log SET actor = 'nobody'",
        "DELETE FROM corrections",
    ],
)
def test_backend_cannot_read_answers_or_rewrite_history(statement):
    with app_engine.connect() as connection:
        with pytest.raises(ProgrammingError, match="permission denied"):
            connection.execute(text(statement))


def test_evaluator_can_read_answers():
    with evaluator_engine().connect() as connection:
        connection.execute(text("SELECT * FROM eval.answers"))
