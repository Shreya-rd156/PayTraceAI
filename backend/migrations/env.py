"""Alembic runs this file every time you run a migration command."""

from alembic import context
from sqlalchemy import create_engine

from app.config import settings
from app.database import build_url
from app.models import Base


def include_name(name, type_, parent_names):
    """Look only at our own schemas, not at LangGraph's checkpoint tables."""
    if type_ == "schema":
        return name in (None, "eval")
    return True


def run_migrations() -> None:
    # Only the owner login may create or change tables.
    owner_url = build_url(settings.db_owner_user, settings.db_owner_password)
    engine = create_engine(owner_url)

    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            include_schemas=True,
            include_name=include_name,
        )
        with context.begin_transaction():
            context.run_migrations()

    engine.dispose()


run_migrations()
