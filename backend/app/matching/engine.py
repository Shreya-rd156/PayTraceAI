"""Runs the SQL rules and opens a case for every mismatch."""

from pathlib import Path

from sqlalchemy import Connection, Row, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.actions import ACTION_FOR_CAUSE, plan_action
from app.database import AppSession
from app.models import Case, Proposal
from app.services.audit import write_audit

RULES = text((Path(__file__).parent / "rules.sql").read_text(encoding="utf-8"))

EXPLANATIONS = {
    "duplicate_payment": "The customer paid the same amount twice within ten minutes.",
    "missing_confirmation": "The payment succeeded, but the order is still pending.",
    "wrong_amount": "The gateway captured more money than the order total.",
    "late_settlement": "The bank has not paid out this payment after three days.",
    "partial_refund": "The gateway refunded part of the order, but the shop has not "
    "recorded it.",
    "missing_order": "A payment was captured for an order the shop does not have.",
}


def find_mismatches(connection: Connection, order_ref: str | None = None) -> list[Row]:
    """Return every mismatch, or only the one for a single order reference."""
    return list(connection.execute(RULES, {"order_ref": order_ref}))


def run_matching(
    session: Session, order_ref: str | None = None, is_demo: bool = False
) -> list[int]:
    """Open cases for new mismatches and return their case IDs."""
    connection = session.connection()
    new_case_ids = []

    for row in find_mismatches(connection, order_ref):
        solved = row.cause != "unknown"
        case_id = session.scalar(
            insert(Case)
            .values(
                order_ref=row.order_ref,
                gateway_ref=row.gateway_ref,
                case_type=row.cause,
                status="awaiting_approval" if solved else "open",
                amount_at_risk_paise=row.amount_at_risk_paise,
                is_demo=is_demo,
            )
            # The case may already exist from an earlier run.
            .on_conflict_do_nothing(index_elements=["order_ref"])
            .returning(Case.id)
        )
        if case_id is None:
            continue

        new_case_ids.append(case_id)
        write_audit(session, "rules", "case_opened", case_id, cause=row.cause)

        if solved:
            action = ACTION_FOR_CAUSE[row.cause]
            plan = plan_action(connection, row.order_ref, action, row.target_id)
            session.add(
                Proposal(
                    case_id=case_id,
                    source="rules",
                    cause=row.cause,
                    evidence_ids=row.record_ids,
                    action=action,
                    target_id=plan.target_id,
                    amount_paise=plan.amount_paise,
                    needs_review=action == "refund_payment",
                    explanation=EXPLANATIONS[row.cause],
                )
            )

    session.commit()
    return new_case_ids


if __name__ == "__main__":
    with AppSession() as app_session:
        case_ids = run_matching(app_session)
        solved_count = app_session.execute(
            text("SELECT count(*) FROM cases WHERE status = 'awaiting_approval'")
        ).scalar_one()
        open_count = app_session.execute(
            text("SELECT count(*) FROM cases WHERE status = 'open'")
        ).scalar_one()
    print(f"New cases opened: {len(case_ids)}")
    print(f"Solved by rules, awaiting approval: {solved_count}")
    print(f"Unclear, waiting for the agent: {open_count}")
