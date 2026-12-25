"""Shows measured results. Runs with the fake model are left out."""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from app.database import get_session
from app.models import EvalRun
from app.schemas import EvaluationOut

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("")
def evaluation(
    session: Annotated[Session, Depends(get_session)],
) -> list[EvaluationOut]:
    """Return the newest real run for each method and split."""
    runs = session.scalars(
        select(EvalRun)
        .where(EvalRun.is_mock.is_(False))
        .ext(distinct_on(EvalRun.method, EvalRun.split))
        .order_by(EvalRun.method, EvalRun.split, EvalRun.id.desc())
    )
    return [EvaluationOut.model_validate(run) for run in runs]
