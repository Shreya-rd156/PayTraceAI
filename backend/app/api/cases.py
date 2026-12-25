"""List cases, show one case, and start an investigation."""

from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.agent.output import Cause
from app.agent.runner import RunRefused, execute_run, start_run
from app.database import get_session
from app.models import (
    AgentRun,
    AgentStep,
    AuditLog,
    BankSettlement,
    Case,
    GatewayTransaction,
    Order,
    Proposal,
    User,
)
from app.schemas import (
    AuditOut,
    CaseCreated,
    CaseDetail,
    CaseList,
    CaseOut,
    OrderOut,
    ProposalOut,
    RunOut,
    SettlementOut,
    StepOut,
    TransactionOut,
)
from app.security import current_user

router = APIRouter(prefix="/api/cases", tags=["cases"])

PAGE_SIZE = 20
Status = Literal[
    "open",
    "investigating",
    "awaiting_approval",
    "needs_manual_review",
    "resolved",
    "rejected",
]


@router.get("")
def list_cases(
    session: Annotated[Session, Depends(get_session)],
    search: Annotated[str, Query(max_length=60)] = "",
    status: Status | None = None,
    case_type: Cause | None = None,
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
) -> CaseList:
    query = select(Case)
    if search.strip():
        # autoescape treats % and _ as normal letters.
        term = search.strip().lower()
        query = query.where(
            or_(
                Case.order_ref.contains(term, autoescape=True),
                Case.gateway_ref.contains(term, autoescape=True),
            )
        )
    if status:
        query = query.where(Case.status == status)
    if case_type:
        query = query.where(Case.case_type == case_type)

    total = session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = session.scalars(
        query.order_by(Case.id.desc()).limit(PAGE_SIZE).offset((page - 1) * PAGE_SIZE)
    )
    return CaseList(
        cases=[CaseOut.model_validate(case) for case in rows],
        total=total,
        page=page,
        page_size=PAGE_SIZE,
    )


@router.get("/{case_id}")
def get_case(
    case_id: int, session: Annotated[Session, Depends(get_session)]
) -> CaseDetail:
    case = session.get(Case, case_id)
    if case is None:
        raise HTTPException(404, "This case does not exist.")

    order = session.get(Order, case.order_ref)
    transactions = session.scalars(
        select(GatewayTransaction)
        .where(GatewayTransaction.order_ref == case.order_ref)
        .order_by(GatewayTransaction.created_at)
    ).all()
    settlements = session.scalars(
        select(BankSettlement)
        .where(BankSettlement.gateway_ref.in_([row.id for row in transactions]))
        .order_by(BankSettlement.settled_at)
    )
    proposal = session.scalars(
        select(Proposal)
        .where(Proposal.case_id == case_id)
        .order_by(Proposal.id.desc())
        .limit(1)
    ).first()
    run = session.scalars(
        select(AgentRun)
        .where(AgentRun.case_id == case_id)
        .order_by(AgentRun.id.desc())
        .limit(1)
    ).first()
    steps = session.scalars(
        select(AgentStep)
        .where(AgentStep.run_id == (run.id if run else None))
        .order_by(AgentStep.step_number)
    )
    audit = session.scalars(
        select(AuditLog).where(AuditLog.case_id == case_id).order_by(AuditLog.id)
    )
    return CaseDetail(
        case=CaseOut.model_validate(case),
        order=OrderOut.model_validate(order) if order else None,
        transactions=[TransactionOut.model_validate(row) for row in transactions],
        settlements=[SettlementOut.model_validate(row) for row in settlements],
        proposal=ProposalOut.model_validate(proposal) if proposal else None,
        run=RunOut.model_validate(run) if run else None,
        steps=[StepOut.model_validate(row) for row in steps],
        audit=[AuditOut.model_validate(row) for row in audit],
    )


@router.post("/{case_id}/investigate", status_code=202)
def investigate(
    case_id: int,
    background: BackgroundTasks,
    session: Annotated[Session, Depends(get_session)],
    user: Annotated[User, Depends(current_user)],
) -> CaseCreated:
    try:
        run_id = start_run(session, case_id, user.email)
    except RunRefused as refused:
        raise HTTPException(409, str(refused)) from refused
    # Answer the browser now, and let the agent work in the background.
    background.add_task(execute_run, run_id)
    return CaseCreated(case_id=case_id)
