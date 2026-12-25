"""Starts the FastAPI application."""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.agent.runner import resume_unfinished_runs
from app.api import approvals, auth, cases, dashboard, demo, evaluation
from app.database import get_session

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    # Continue interrupted investigations without delaying the start.
    threading.Thread(target=resume_unfinished_runs, daemon=True).start()
    yield


app = FastAPI(title="PayTrace API", lifespan=lifespan)

for module in (auth, dashboard, cases, approvals, evaluation, demo):
    app.include_router(module.router)


@app.get("/api/health", tags=["health"])
def health(session: Annotated[Session, Depends(get_session)]) -> dict[str, str]:
    """Report whether the API is running and can reach the database."""
    try:
        session.execute(text("SELECT 1"))
    except SQLAlchemyError as error:
        raise HTTPException(503, "Database is not reachable") from error
    return {"status": "ok", "database": "connected"}
