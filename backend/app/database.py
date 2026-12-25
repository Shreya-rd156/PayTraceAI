"""Database connections. Each part of PayTrace uses its own login."""

from collections.abc import Iterator

from sqlalchemy import URL, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import settings

APP_USER = "paytrace_app"
AGENT_USER = "paytrace_agent"
EVALUATOR_USER = "paytrace_evaluator"


def build_url(user: str, password: str) -> URL:
    return URL.create(
        drivername="postgresql+psycopg",
        username=user,
        password=password,
        host=settings.db_host,
        port=settings.db_port,
        database=settings.db_name,
        query={"sslmode": settings.db_sslmode},
    )


# pool_pre_ping replaces connections that died, for example after a restart.
app_engine = create_engine(
    build_url(APP_USER, settings.db_app_password), pool_pre_ping=True
)
agent_engine = create_engine(
    build_url(AGENT_USER, settings.db_agent_password),
    pool_pre_ping=True,
    # Stop any agent lookup that takes longer than five seconds.
    connect_args={"options": "-c statement_timeout=5000"},
)

AppSession = sessionmaker(app_engine)


def get_session() -> Iterator[Session]:
    """Give one API request its own session, then close it."""
    with AppSession() as session:
        yield session
