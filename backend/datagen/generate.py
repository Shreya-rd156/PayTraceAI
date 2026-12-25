"""Fills the database with 1,000 normal orders and 100 broken ones.

The correct answers go into eval.answers, which the agent cannot read.
The same seed always creates the same data.
"""

import argparse
import random
import sys
from datetime import UTC, datetime

from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

from app.config import settings
from app.database import build_url
from app.models import EvalAnswer, Order
from datagen.scenarios import ERROR_MIX, Scenario, build_error, build_normal

NORMAL_ORDERS = 1_000
DEV_CASES_PER_TYPE = 10  # six types, so 60 for development and 40 for testing
START = datetime(2026, 11, 1, tzinfo=UTC)

ALL_TABLES = (
    "orders, gateway_transactions, bank_settlements, cases, agent_runs, "
    "agent_steps, proposals, corrections, audit_log, "
    "eval.answers, eval.runs, eval.results"
)


def build_errors(rng: random.Random) -> list[tuple[Scenario, str]]:
    """Create the 100 broken orders and split them into dev and test."""
    result = []
    for planted_type, (_, clear, tricky, ambiguous) in ERROR_MIX.items():
        levels = ["clear"] * clear + ["tricky"] * tricky + ["ambiguous"] * ambiguous
        rng.shuffle(levels)
        for position, difficulty in enumerate(levels):
            split = "dev" if position < DEV_CASES_PER_TYPE else "test"
            scenario = build_error(rng, START, planted_type, difficulty)
            result.append((scenario, split))
    return result


def generate(session: Session, seed: int = 42) -> None:
    rng = random.Random(seed)
    errors = build_errors(rng)
    scenarios = [scenario for scenario, _ in errors]
    scenarios += [build_normal(rng, START) for _ in range(NORMAL_ORDERS)]
    # Mix them, so a record's position says nothing about it.
    rng.shuffle(scenarios)

    for scenario in scenarios:
        session.add_all(scenario.records)
    for scenario, split in errors:
        session.add(
            EvalAnswer(
                order_ref=scenario.order_ref,
                planted_type=scenario.planted_type,
                difficulty=scenario.difficulty,
                cause=scenario.cause,
                action=scenario.action,
                split=split,
            )
        )
    session.commit()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument(
        "--reset", action="store_true", help="delete all existing data first"
    )
    options = parser.parse_args()

    owner_url = build_url(settings.db_owner_user, settings.db_owner_password)
    with Session(create_engine(owner_url)) as session:
        if options.reset:
            session.execute(text(f"TRUNCATE {ALL_TABLES} RESTART IDENTITY"))
        elif session.scalar(select(func.count()).select_from(Order)):
            sys.exit("Data already exists. Add --reset to delete it and start again.")
        generate(session, options.seed)
    print(f"Created {NORMAL_ORDERS} normal orders and 100 error cases.")


if __name__ == "__main__":
    main()
