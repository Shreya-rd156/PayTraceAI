"""The only code that reads the correct answers."""

from dataclasses import dataclass

from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

from app.config import settings
from app.database import EVALUATOR_USER, build_url
from app.models import EvalAnswer, EvalResult, EvalRun


@dataclass
class Prediction:
    order_ref: str
    cause: str
    action: str
    cost_micro_usd: int
    duration_ms: int


def evaluator_engine() -> Engine:
    return create_engine(build_url(EVALUATOR_USER, settings.db_evaluator_password))


def cases_in_split(engine: Engine, split: str) -> list[str]:
    """Return only order references. The answers stay in this file."""
    with Session(engine) as session:
        return list(
            session.scalars(
                select(EvalAnswer.order_ref)
                .where(EvalAnswer.split == split)
                .order_by(EvalAnswer.order_ref)
            )
        )


def score_and_save(
    engine: Engine,
    method: str,
    split: str,
    model: str,
    predictions: list[Prediction],
    save: bool,
) -> int:
    """Count correct answers. Cause and action must both match."""
    with Session(engine) as session:
        answers = {
            answer.order_ref: (answer.cause, answer.action)
            for answer in session.scalars(select(EvalAnswer))
        }
        correct = [
            answers[item.order_ref] == (item.cause, item.action) for item in predictions
        ]
        if save:
            run = EvalRun(
                method=method,
                split=split,
                model=model,
                is_mock=model == "mock",
                case_count=len(predictions),
                correct_count=sum(correct),
                cost_micro_usd=sum(item.cost_micro_usd for item in predictions),
                duration_ms=sum(item.duration_ms for item in predictions),
            )
            session.add(run)
            session.flush()
            session.add_all(
                EvalResult(
                    run_id=run.id,
                    order_ref=item.order_ref,
                    predicted_cause=item.cause,
                    predicted_action=item.action,
                    is_correct=is_correct,
                    cost_micro_usd=item.cost_micro_usd,
                    duration_ms=item.duration_ms,
                )
                for item, is_correct in zip(predictions, correct, strict=True)
            )
            session.commit()
    return sum(correct)
