"""Compares three methods on the same cases: accuracy, cost and time.

Examples:
    python -m evaluation.run --split dev
    python -m evaluation.run --split dev --method agent --limit 5
    python -m evaluation.run --split test --confirm-final

If a run is interrupted, use the same command again. It continues where it
stopped, unless the agent's code or the model has changed since then.
"""

import argparse
import hashlib
import json
import sys
import tempfile
import time
from dataclasses import asdict
from pathlib import Path

from openai import OpenAIError
from sqlalchemy import Engine

from app.actions import ACTION_FOR_CAUSE
from app.agent.graph import build_graph, first_state
from app.agent.llm import LLM, get_llm, pacer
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
ATTEMPTS_PER_CASE = 3
PAUSE_AFTER_ERROR = 60  # seconds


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


def run_case(
    graph, llm: LLM, method: str, order_ref: str, gateway_ref: str | None
) -> Prediction:
    started, waited = time.monotonic(), pacer.total_waited
    if method == "agent":
        final = graph.invoke(first_state(order_ref, gateway_ref))
        cause, action = final["finding"]["cause"], final["finding"]["action"]
        cost = final["cost_micro_usd"]
    else:
        finding, cost = single_prompt.investigate(llm, order_ref)
        cause, action = finding.cause, finding.action
    # Do not count our own pauses as the model's time.
    seconds = time.monotonic() - started - (pacer.total_waited - waited)
    return Prediction(order_ref, cause, action, cost, round(seconds * 1000))


def progress_path(split: str, method: str, llm: LLM) -> Path:
    """Name the progress file after the exact code and model that created it.

    If either one changes, the name changes too, so old answers are never mixed
    with new ones.
    """
    backend = Path(__file__).parent.parent
    version = hashlib.sha256(llm.name.encode())
    for file in sorted((backend / "app" / "agent").glob("*.py")):
        version.update(file.read_bytes())
    version.update((backend / "evaluation" / "single_prompt.py").read_bytes())
    name = f"paytrace-{split}-{method}-{version.hexdigest()[:12]}.json"
    return Path(tempfile.gettempdir()) / name


def load_progress(progress: Path | None, order_refs: list[str]) -> list[Prediction]:
    if progress is None or not progress.exists():
        return []
    saved = [Prediction(**item) for item in json.loads(progress.read_text())]
    return [item for item in saved if item.order_ref in order_refs]


def run_model(
    engine: Engine,
    order_refs: list[str],
    method: str,
    llm: LLM,
    budget: int,
    progress: Path | None = None,
) -> list[Prediction]:
    with engine.connect() as connection:
        payments = {
            row.order_ref: row.gateway_ref for row in find_mismatches(connection)
        }
    graph = build_graph(llm)
    predictions = load_progress(progress, order_refs)
    finished = {item.order_ref for item in predictions}
    if finished:
        print(f"{method}: continuing after {len(finished)} finished cases")

    for number, ref in enumerate(order_refs, start=1):
        if ref in finished:
            continue
        if sum(item.cost_micro_usd for item in predictions) >= budget:
            raise BudgetReached
        for attempt in range(1, ATTEMPTS_PER_CASE + 1):
            try:
                predictions.append(run_case(graph, llm, method, ref, payments.get(ref)))
                break
            except OpenAIError as error:
                # The provider is busy or a limit was reached. Wait, then retry.
                print(f"\n{method}: {type(error).__name__} on case {number}")
                if attempt == ATTEMPTS_PER_CASE:
                    raise
                time.sleep(PAUSE_AFTER_ERROR)
        if progress:
            progress.write_text(json.dumps([asdict(item) for item in predictions]))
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
            progress = progress_path(options.split, method, llm)
            try:
                predictions = run_model(
                    engine,
                    order_refs,
                    method,
                    llm,
                    budget,
                    None if options.limit else progress,
                )
            except BudgetReached:
                sys.exit("\nStopped: EVALUATION_MAX_COST was reached.")
            except OpenAIError as error:
                sys.exit(
                    f"\nStopped: the AI provider refused. {error}\n"
                    "Finished cases are kept. Run the same command again later."
                )
        cost = sum(item.cost_micro_usd for item in predictions)
        budget -= cost
        correct = score_and_save(
            engine, method, options.split, model, predictions, save=not options.limit
        )
        if method != "rules" and not options.limit:
            progress.unlink(missing_ok=True)  # the database has the results now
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
