"""The same refund can never run twice."""

import threading

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.database import AppSession
from app.models import Case, Correction, Proposal, User
from app.services import corrections
from tests.helpers import add_broken_order, latest_proposal, refunds_for


def copy_proposal(session, proposal) -> Proposal:
    """A second proposal for the same refund, as if two systems created it."""
    copy = Proposal(
        case_id=proposal.case_id,
        source="rules",
        cause=proposal.cause,
        evidence_ids=proposal.evidence_ids,
        action=proposal.action,
        target_id=proposal.target_id,
        amount_paise=proposal.amount_paise,
        needs_review=True,
        explanation="Copy",
    )
    session.add(copy)
    session.commit()
    return copy


def test_clicking_approve_twice_refunds_once(session, reviewer):
    case = add_broken_order(session, "duplicate_payment", "clear")
    proposal = latest_proposal(session, case.id)
    corrections.approve_proposal(session, proposal.id, reviewer)
    corrections.approve_proposal(session, proposal.id, reviewer)
    assert len(refunds_for(session, case.order_ref)) == 1


def test_two_proposals_for_one_refund_run_once(session, reviewer):
    case = add_broken_order(session, "duplicate_payment", "clear")
    first = latest_proposal(session, case.id)
    second = copy_proposal(session, first)
    corrections.approve_proposal(session, first.id, reviewer)
    corrections.approve_proposal(session, second.id, reviewer)
    assert len(refunds_for(session, case.order_ref)) == 1


def test_approvals_at_the_same_moment_refund_once(session, reviewer):
    case = add_broken_order(session, "duplicate_payment", "clear")
    proposals = [latest_proposal(session, case.id)]
    proposals += [copy_proposal(session, proposals[0]) for _ in range(5)]
    ids, user_id = [item.id for item in proposals], reviewer.id
    session.commit()
    barrier = threading.Barrier(len(ids))
    errors = []

    def approve(proposal_id: int) -> None:
        try:
            with AppSession() as own_session:
                user = own_session.get_one(User, user_id)
                barrier.wait()
                corrections.approve_proposal(own_session, proposal_id, user)
        except Exception as error:
            errors.append(error)

    threads = [threading.Thread(target=approve, args=(item,)) for item in ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(refunds_for(session, case.order_ref)) == 1
    assert session.scalar(select(func.count()).select_from(Correction)) == 1


def test_crash_during_approval_saves_nothing(session, reviewer, monkeypatch):
    case = add_broken_order(session, "duplicate_payment", "clear")
    proposal_id = latest_proposal(session, case.id).id
    order_ref, case_id = case.order_ref, case.id
    real_apply = corrections.apply_correction

    def apply_then_crash(*args):
        real_apply(*args)
        raise KeyboardInterrupt  # the power goes out before the commit

    monkeypatch.setattr(corrections, "apply_correction", apply_then_crash)
    with pytest.raises(KeyboardInterrupt):
        corrections.approve_proposal(session, proposal_id, reviewer)
    session.rollback()
    assert refunds_for(session, order_ref) == []
    assert session.get_one(Case, case_id).status == "awaiting_approval"

    monkeypatch.setattr(corrections, "apply_correction", real_apply)
    corrections.approve_proposal(session, proposal_id, reviewer)
    assert len(refunds_for(session, order_ref)) == 1


def test_database_refuses_a_second_key(session, reviewer):
    case = add_broken_order(session, "duplicate_payment", "clear")
    proposal = latest_proposal(session, case.id)
    for _ in range(2):
        session.add(
            Correction(
                proposal_id=proposal.id,
                action="refund_payment",
                target_id="pay_1",
                amount_paise=100,
                idempotency_key="refund_payment:pay_1",
            )
        )
    with pytest.raises(IntegrityError, match="idempotency_key"):
        session.commit()
