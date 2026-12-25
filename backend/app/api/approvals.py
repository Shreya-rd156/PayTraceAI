"""Approve or reject a proposal. Both need a login."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import User
from app.security import current_user
from app.services.corrections import DecisionError, approve_proposal, reject_proposal

router = APIRouter(prefix="/api/proposals", tags=["approvals"])


@router.post("/{proposal_id}/approve", status_code=204)
def approve(
    proposal_id: int,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(current_user)],
) -> None:
    try:
        approve_proposal(session, proposal_id, user)
    except DecisionError as error:
        raise HTTPException(409, str(error)) from error


@router.post("/{proposal_id}/reject", status_code=204)
def reject(
    proposal_id: int,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(current_user)],
) -> None:
    try:
        reject_proposal(session, proposal_id, user)
    except DecisionError as error:
        raise HTTPException(409, str(error)) from error
