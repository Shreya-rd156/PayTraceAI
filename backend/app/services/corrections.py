"""Approving, rejecting and applying corrections.

This is the only file that changes business records.
"""

from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.actions import InvalidAction, plan_action
from app.models import Case, Correction, GatewayTransaction, Order, Proposal, User
from app.services.audit import write_audit


class DecisionError(Exception):
    """The decision cannot be made, for example because it was already made."""


def lock_proposal(session: Session, proposal_id: int) -> Proposal:
    """Load a proposal and make other requests wait until we finish."""
    proposal = session.scalar(
        select(Proposal).where(Proposal.id == proposal_id).with_for_update()
    )
    if proposal is None:
        raise DecisionError("This proposal does not exist.")
    return proposal


def decide(session: Session, proposal: Proposal, user: User, decision: str) -> Case:
    """Record who decided, and close the case."""
    case = session.get_one(Case, proposal.case_id)
    proposal.decided_by = user.id
    proposal.decision = decision
    proposal.decided_at = func.now()
    case.status = "resolved" if decision == "approved" else "rejected"
    write_audit(session, user.email, f"proposal_{decision}", case.id)
    return case


def approve_proposal(session: Session, proposal_id: int, user: User) -> None:
    """Approve a proposal and apply its correction, all in one transaction."""
    proposal = lock_proposal(session, proposal_id)
    if proposal.decision == "approved":
        return  # A repeated click or a retry: the work is already done.
    if proposal.decision == "rejected":
        raise DecisionError("This proposal was already rejected.")
    if proposal.action == "manual_review" or proposal.target_id is None:
        raise DecisionError("There is no correction to approve.")

    case = decide(session, proposal, user, "approved")

    # The unique key is the final guard. If it already exists, no row comes back.
    key = f"{proposal.action}:{proposal.target_id}"
    correction_id = session.scalar(
        insert(Correction)
        .values(
            proposal_id=proposal.id,
            action=proposal.action,
            target_id=proposal.target_id,
            amount_paise=proposal.amount_paise,
            idempotency_key=key,
        )
        .on_conflict_do_nothing(index_elements=["idempotency_key"])
        .returning(Correction.id)
    )

    if correction_id is None:
        write_audit(session, "system", "correction_skipped", case.id, key=key)
    else:
        apply_correction(session, case, proposal, correction_id)
        write_audit(
            session,
            "system",
            "correction_applied",
            case.id,
            key=key,
            amount_paise=proposal.amount_paise,
        )
    # Everything above is saved together here, or not at all.
    session.commit()


def reject_proposal(session: Session, proposal_id: int, user: User) -> None:
    proposal = lock_proposal(session, proposal_id)
    if proposal.decision == "rejected":
        return
    if proposal.decision == "approved":
        raise DecisionError("This proposal was already approved.")
    decide(session, proposal, user, "rejected")
    session.commit()


def apply_correction(
    session: Session, case: Case, proposal: Proposal, correction_id: int
) -> None:
    """Change the business records. No real money ever moves."""
    # The records may have changed since the proposal was made, so check again.
    try:
        plan = plan_action(
            session.connection(), case.order_ref, proposal.action, proposal.target_id
        )
    except InvalidAction as error:
        raise DecisionError(f"The records have changed. {error}") from error
    if plan.amount_paise != proposal.amount_paise:
        raise DecisionError("The records have changed, so the amount is now wrong.")

    if proposal.action == "refund_payment":
        payment = session.get_one(GatewayTransaction, proposal.target_id)
        session.add(
            GatewayTransaction(
                id=f"rfnd_sim_{correction_id}",
                order_ref=payment.order_ref,
                customer_id=payment.customer_id,
                kind="refund",
                amount_paise=plan.amount_paise,
                status="captured",
                created_at=func.now(),
            )
        )
    elif proposal.action == "mark_order_paid":
        session.execute(
            update(Order).where(Order.id == case.order_ref).values(status="paid")
        )
    elif proposal.action == "record_refund":
        session.execute(
            update(Order)
            .where(Order.id == case.order_ref)
            .values(refunded_paise=Order.refunded_paise + plan.amount_paise)
        )
    elif proposal.action == "create_missing_order":
        payment = session.scalars(
            select(GatewayTransaction)
            .where(GatewayTransaction.order_ref == case.order_ref)
            .order_by(GatewayTransaction.created_at)
        ).first()
        assert payment is not None  # plan_action already checked this
        session.add(
            Order(
                id=case.order_ref,
                customer_id=payment.customer_id,
                amount_paise=plan.amount_paise,
                status="paid",
                created_at=payment.created_at,
            )
        )
    # wait_for_settlement changes no records: the bank still has to pay.
