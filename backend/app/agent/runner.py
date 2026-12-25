"""Starts, resumes and saves investigations."""

import argparse
import atexit
import logging
from datetime import UTC, datetime
from functools import cache
from typing import Any

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.actions import plan_action
from app.agent.graph import build_graph, first_state
from app.agent.llm import LLM, get_llm
from app.agent.output import Finding
from app.config import settings
from app.database import APP_USER, AppSession
from app.models import AgentRun, AgentStep, Case, Proposal
from app.services.audit import write_audit

logger = logging.getLogger("paytrace.agent")

MAX_ATTEMPTS = 3
STARTABLE = ("open", "needs_manual_review")


class RunRefused(Exception):
    """The investigation cannot start, for example because of a spending limit."""


@cache
def get_checkpointer() -> PostgresSaver:
    """LangGraph's saved states live in their own schema, called checkpoints."""
    pool: ConnectionPool[Any] = ConnectionPool(
        kwargs={
            "host": settings.db_host,
            "port": settings.db_port,
            "dbname": settings.db_name,
            "user": APP_USER,
            "password": settings.db_app_password,
            "sslmode": settings.db_sslmode,
            "options": "-c search_path=checkpoints",
            "autocommit": True,
            "prepare_threshold": 0,
            "row_factory": dict_row,
        },
        min_size=0,
        max_size=4,
        check=ConnectionPool.check_connection,
        open=True,
    )
    atexit.register(pool.close)
    return PostgresSaver(pool)


def check_daily_limits(session: Session) -> None:
    today = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    cost, tokens = session.execute(
        select(
            func.coalesce(func.sum(AgentRun.cost_micro_usd), 0),
            func.coalesce(func.sum(AgentRun.tokens), 0),
        ).where(AgentRun.started_at >= today)
    ).one()
    if cost >= settings.daily_max_cost or tokens >= settings.daily_max_tokens:
        raise RunRefused("Today's AI budget is used up. Please try again tomorrow.")


def start_run(session: Session, case_id: int, actor: str) -> int:
    """Reserve a run for a case and return its ID. The work happens later."""
    check_daily_limits(session)
    case = session.scalar(select(Case).where(Case.id == case_id).with_for_update())
    if case is None:
        raise RunRefused("This case does not exist.")
    if case.status not in STARTABLE:
        raise RunRefused("This case cannot be investigated right now.")

    run = AgentRun(case_id=case_id, model=get_llm().name)
    session.add(run)
    case.status = "investigating"
    write_audit(session, actor, "investigation_started", case_id)
    session.commit()
    return run.id


def execute_run(run_id: int, llm: LLM | None = None) -> None:
    """Run an investigation, or continue it from the last saved step."""
    with AppSession() as session:
        run = session.get_one(AgentRun, run_id)
        if run.status != "running":
            return
        case = session.get_one(Case, run.case_id)
        order_ref, gateway_ref = case.order_ref, case.gateway_ref
        run.attempts += 1
        too_many = run.attempts > MAX_ATTEMPTS
        session.commit()

    if too_many:
        fail_run(run_id, "The investigation crashed too many times.")
        return

    try:
        graph = build_graph(llm or get_llm(), get_checkpointer())
        config: Any = {"configurable": {"thread_id": f"run-{run_id}"}}
        saved = graph.get_state(config)
        # None tells LangGraph to continue from its last saved state.
        start = None if saved.values else first_state(order_ref, gateway_ref)
        # "sync" saves each state before the next node starts.
        for state in graph.stream(
            start, config, stream_mode="values", durability="sync"
        ):
            save_progress(run_id, state)
        final = graph.get_state(config).values
        save_progress(run_id, final)
        save_result(run_id, Finding.model_validate(final["finding"]))
    except Exception:
        # The log gets the details. Visitors see only a short message.
        logger.exception("Run %s failed", run_id)
        fail_run(run_id, "The investigation failed. Please try again.")


def save_progress(run_id: int, state: dict[str, Any]) -> None:
    """Copy the trace into our own table. Repeating this changes nothing."""
    with AppSession() as session:
        for number, item in enumerate(state["steps"], start=1):
            session.execute(
                insert(AgentStep)
                .values(run_id=run_id, step_number=number, **item)
                .on_conflict_do_nothing(constraint="agent_steps_once")
            )
        run = session.get_one(AgentRun, run_id)
        run.llm_calls = state["llm_calls"]
        run.tokens = state["tokens"]
        run.cost_micro_usd = state["cost_micro_usd"]
        session.commit()


def save_result(run_id: int, finding: Finding) -> None:
    """Save the proposal and finish the run in one transaction."""
    with AppSession() as session:
        run = session.get_one(AgentRun, run_id, with_for_update=True)
        if run.status != "running":
            return
        case = session.get_one(Case, run.case_id)
        plan = plan_action(
            session.connection(), case.order_ref, finding.action, finding.target_id
        )
        session.add(
            Proposal(
                case_id=case.id,
                run_id=run_id,
                source="agent",
                cause=finding.cause,
                evidence_ids=finding.evidence_ids,
                action=finding.action,
                target_id=plan.target_id,
                amount_paise=plan.amount_paise,
                needs_review=finding.needs_review,
                explanation=finding.explanation,
            )
        )
        case.case_type = finding.cause
        case.status = (
            "needs_manual_review" if finding.cause == "unknown" else "awaiting_approval"
        )
        run.status = "completed"
        run.finished_at = func.now()
        write_audit(
            session, "agent", "investigation_finished", case.id, cause=finding.cause
        )
        session.commit()


def fail_run(run_id: int, message: str) -> None:
    with AppSession() as session:
        run = session.get_one(AgentRun, run_id)
        run.status = "failed"
        run.error = message
        run.finished_at = func.now()
        case = session.get_one(Case, run.case_id)
        case.status = "open"
        write_audit(session, "agent", "investigation_failed", case.id)
        session.commit()


def resume_unfinished_runs() -> None:
    """Called when the backend starts, to continue after a crash or restart."""
    with AppSession() as session:
        run_ids = session.scalars(
            select(AgentRun.id).where(AgentRun.status == "running")
        ).all()
    for run_id in run_ids:
        logger.info("Resuming run %s", run_id)
        execute_run(run_id)


def investigate_open_cases(limit: int) -> int:
    """Investigate several open cases, one after another."""
    with AppSession() as session:
        case_ids = session.scalars(
            select(Case.id).where(Case.status == "open").order_by(Case.id).limit(limit)
        ).all()
    for case_id in case_ids:
        with AppSession() as session:
            run_id = start_run(session, case_id, "command line")
        execute_run(run_id)
    return len(case_ids)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Investigate open cases.")
    parser.add_argument("--limit", type=int, default=10)
    options = parser.parse_args()
    try:
        total = investigate_open_cases(options.limit)
    except RunRefused as refused:
        raise SystemExit(str(refused)) from refused
    print(f"Investigated {total} cases with the model: {get_llm().name}")
