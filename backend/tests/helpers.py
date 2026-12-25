"""Small helpers used by several test files."""

import random
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.llm import Reply
from app.agent.mock_llm import tool_call_message
from app.agent.runner import execute_run, start_run
from app.matching.engine import run_matching
from app.models import Case, GatewayTransaction, Order, Proposal
from datagen.scenarios import build_error

REVIEWER_EMAIL = "reviewer@example.com"
REVIEWER_PASSWORD = "a-long-test-password"


def add_broken_order(
    session: Session, planted_type: str, difficulty: str, note: str | None = None
) -> Case:
    """Insert one broken order, run the SQL rules and return its case."""
    rng = random.Random(f"{planted_type}-{difficulty}")
    start = datetime(2026, 11, 1, tzinfo=UTC)
    scenario = build_error(rng, start, planted_type, difficulty)
    if note is not None:
        for record in scenario.records:
            if isinstance(record, Order):
                record.customer_note = note
    session.add_all(scenario.records)
    session.flush()
    case_id = run_matching(session, scenario.order_ref)[0]
    return session.get_one(Case, case_id)


def latest_proposal(session: Session, case_id: int) -> Any:
    return session.scalars(
        select(Proposal).where(Proposal.case_id == case_id).order_by(Proposal.id.desc())
    ).first()


def investigate(session: Session, case: Case, llm=None) -> Any:
    """Run the agent on a case and return its proposal."""
    run_id = start_run(session, case.id, "test")
    execute_run(run_id, llm)
    session.expire_all()
    return latest_proposal(session, case.id)


def refunds_for(session: Session, order_ref: str) -> list[GatewayTransaction]:
    return list(
        session.scalars(
            select(GatewayTransaction).where(
                GatewayTransaction.order_ref == order_ref,
                GatewayTransaction.kind == "refund",
            )
        )
    )


class ScriptedLLM:
    """Replies with a fixed list of tool calls, one list per turn."""

    name = "mock"

    def __init__(self, *turns, tokens: int = 0, cost: int = 0) -> None:
        self.turns = list(turns)
        self.tokens = tokens
        self.cost = cost
        self.calls = 0

    def chat(self, messages, tools, must_submit) -> Reply:
        # Repeat the last turn if the script is over.
        turn = self.turns[min(self.calls, len(self.turns) - 1)]
        self.calls += 1
        return Reply(tool_call_message(turn), self.tokens, self.cost)
