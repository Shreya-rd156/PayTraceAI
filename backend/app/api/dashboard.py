"""The numbers on the dashboard."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import Case
from app.schemas import CaseOut, DashboardOut, TypeCount

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])

CLOSED = ("resolved", "rejected")


@router.get("")
def dashboard(session: Annotated[Session, Depends(get_session)]) -> DashboardOut:
    is_open = Case.status.not_in(CLOSED)
    money, open_cases, awaiting, not_sure = session.execute(
        select(
            func.coalesce(func.sum(Case.amount_at_risk_paise), 0),
            func.count(),
            func.count().filter(Case.status == "awaiting_approval"),
            func.count().filter(Case.status == "needs_manual_review"),
        ).where(is_open)
    ).one()
    by_type = session.execute(
        select(Case.case_type, func.count())
        .where(is_open)
        .group_by(Case.case_type)
        .order_by(func.count().desc(), Case.case_type)
    )
    recent = session.scalars(select(Case).order_by(Case.id.desc()).limit(6))
    return DashboardOut(
        money_at_risk_paise=money,
        open_cases=open_cases,
        awaiting_approval=awaiting,
        not_sure=not_sure,
        by_type=[TypeCount(case_type=name, count=count) for name, count in by_type],
        recent=[CaseOut.model_validate(case) for case in recent],
    )
