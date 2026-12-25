"""Compares three methods on the same cases: accuracy, cost and time.

Examples:
    python -m evaluation.run --split dev
    python -m evaluation.run --split dev --method agent --limit 5
    python -m evaluation.run --split test --confirm-final
"""

import argparse
import sys
import time

from sqlalchemy import Engine

from app.actions import ACTION_FOR_CAUSE
from app.agent.graph import build_graph, first_state
from app.agent.llm import LLM, get_llm
from app.config import settings
from app.matching.engine import find_mismatches
from evaluation import single_prompt
from evaluation.scoring import (
    Prediction,
    cases_in_split,
    evaluator_engine,
    score_and_save,
)

METHODS = ("rules", "single_prompt", "agent")


class BudgetReached(Exception):
    """The evaluation spent its whole budget."""


def run_rules(engine: Engine, order_refs: list[str]) -> list[Prediction]:
    started = time.monotonic()
    with engine.connect() as connection:
        found = {row.order_ref: row for row in find_mismatches(connection)}
    # One query handles every case, so share its time equally.
    share = round((time.monotonic() - started) * 1000 / max(len(order_refs), 1))
    causes = {
        ref: found[ref].cause if ref in found else "not_found" for ref in order_refs
    }
    return [
        Prediction(ref, cause, ACTION_FOR_CAUSE.get(cause, "none"), 0, share)
        for ref, cause in causes.items()
    ]


def run_model(
    engine: Engine, order_refs: list[str], method: str, llm: LLM, budget: int
) -> list[Prediction]:
    with engine.connect() as connection:
        payments = {
            row.order_ref: row.gateway_ref for row in find_mismatches(connection)
        }
    graph = build_graph(llm)
    predictions: list[Prediction] = []

    for number, ref in enumerate(order_refs, start=1):
        if sum(item.cost_micro_usd for item in predictions) >= budget:
            raise BudgetReached
        started = time.monotonic()
        if method == "agent":
            final = graph.invoke(first_state(ref, payments.get(ref)))
            cause, action = final["finding"]["cause"], final["finding"]["action"]
            cost = final["cost_micro_usd"]
        else:
            finding, cost = single_prompt.investigate(llm, ref)
            cause, action = finding.cause, finding.action
        duration = round((time.monotonic() - started) * 1000)
        predictions.append(Prediction(ref, cause, action, cost, duration))
        print(f"\r{method}: {number}/{len(order_refs)}", end="", flush=True)
    print()
    return predictions


def main() -> None:
    parser = argparse.ArgumentParser(description="Compare the three methods.")
    parser.add_argument("--split", choices=("dev", "test"), required=True)
    parser.add_argument("--method", choices=("all", *METHODS), default="all")
    parser.add_argument("--limit", type=int, help="try fewer cases, without saving")
    parser.add_argument(
        "--confirm-final",
        action="store_true",
        help="needed for the test split: use it only once, at the very end",
    )
    options = parser.parse_args()
    if options.split == "test" and not options.confirm_final:
        sys.exit("The test cases are for the final check. Add --confirm-final.")

    engine = evaluator_engine()
    llm = get_llm()
    order_refs = cases_in_split(engine, options.split)
    if not order_refs:
        sys.exit("No cases found. Run: python -m datagen.generate")
    if options.limit:
        order_refs = order_refs[: options.limit]

    methods = METHODS if options.method == "all" else (options.method,)
    budget = settings.evaluation_max_cost
    rows = []
    for method in methods:
        if method == "rules":
            model, predictions = "none", run_rules(engine, order_refs)
        else:
            model = llm.name
            try:
                predictions = run_model(engine, order_refs, method, llm, budget)
            except BudgetReached:
                sys.exit("\nStopped: EVALUATION_MAX_COST was reached. Nothing saved.")
        cost = sum(item.cost_micro_usd for item in predictions)
        budget -= cost
        correct = score_and_save(
            engine, method, options.split, model, predictions, save=not options.limit
        )
        time_ms = sum(item.duration_ms for item in predictions)
        rows.append((method, correct, len(predictions), cost, time_ms))

    print(
        f"\n{'Method':<15}{'Correct':>10}{'Accuracy':>10}{'Cost':>12}{'Avg time':>12}"
    )
    for method, correct, count, cost, time_ms in rows:
        print(
            f"{method:<15}{f'{correct}/{count}':>10}{correct / count:>10.1%}"
            f"{f'${cost / 1_000_000:.4f}':>12}{f'{time_ms / count:.0f} ms':>12}"
        )
    if llm.name == "mock" and options.method != "rules":
        print("\nWARNING: the fake model was used. Do not report these AI numbers.")


if __name__ == "__main__":
    main()
