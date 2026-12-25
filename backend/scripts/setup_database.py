"""Prepares the database: logins, tables and LangGraph's checkpoint tables.

Safe to run as often as you like. Docker Compose runs it on every start.
"""

from typing import Any

import psycopg
from alembic import command
from alembic.config import Config
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import sql
from psycopg.rows import dict_row

from app.config import settings
from app.database import AGENT_USER, APP_USER, EVALUATOR_USER


def owner_connection(**options) -> psycopg.Connection[Any]:
    return psycopg.connect(
        host=settings.db_host,
        port=settings.db_port,
        dbname=settings.db_name,
        user=settings.db_owner_user,
        password=settings.db_owner_password,
        sslmode=settings.db_sslmode,
        **options,
    )


def create_logins() -> None:
    """Create the three limited logins, or update their passwords."""
    logins = {
        APP_USER: settings.db_app_password,
        AGENT_USER: settings.db_agent_password,
        EVALUATOR_USER: settings.db_evaluator_password,
    }
    with owner_connection() as connection:
        for name, password in logins.items():
            exists = connection.execute(
                "SELECT 1 FROM pg_roles WHERE rolname = %s", (name,)
            ).fetchone()
            statement = (
                sql.SQL("ALTER ROLE {} LOGIN PASSWORD {}")
                if exists
                else sql.SQL("CREATE ROLE {} LOGIN PASSWORD {}")
            )
            connection.execute(
                statement.format(sql.Identifier(name), sql.Literal(password))
            )

        # A second lock: every agent transaction starts as read-only.
        connection.execute(
            sql.SQL("ALTER ROLE {} SET default_transaction_read_only = on").format(
                sql.Identifier(AGENT_USER)
            )
        )


def create_checkpoint_tables() -> None:
    """Let LangGraph create its own tables in a separate schema."""
    with owner_connection() as connection:
        connection.execute("CREATE SCHEMA IF NOT EXISTS checkpoints")

    with owner_connection(
        autocommit=True, row_factory=dict_row, options="-c search_path=checkpoints"
    ) as connection:
        PostgresSaver(connection).setup()

    with owner_connection() as connection:
        app_user = sql.Identifier(APP_USER)
        connection.execute(
            sql.SQL("GRANT USAGE ON SCHEMA checkpoints TO {}").format(app_user)
        )
        connection.execute(
            sql.SQL(
                "GRANT SELECT, INSERT, UPDATE, DELETE "
                "ON ALL TABLES IN SCHEMA checkpoints TO {}"
            ).format(app_user)
        )


def setup_database() -> None:
    create_logins()
    command.upgrade(Config("alembic.ini"), "head")
    create_checkpoint_tables()


if __name__ == "__main__":
    setup_database()
    print("Database is ready.")
