"""The SQL rules find every error, no normal order, and never guess."""

import pytest
from sqlalchemy import func, select

from app.matching.engine import find_mismatches, run_matching
from app.models import Case, EvalAnswer, Proposal
from datagen.generate import generate
from datagen.scenarios import ERROR_MIX
from tests.helpers import add_broken_order, latest_proposal


def test_rules_on_the_full_data_set(owner_session):
    generate(owner_session)
    answers = {a.order_ref: a for a in owner_session.scalars(select(EvalAnswer))}
    found = {row.order_ref: row for row in find_mismatches(owner_session.connection())}

    # Exactly the 100 broken orders, so no normal order is accused.
    assert set(found) == set(answers)
    for order_ref, answer in answers.items():
        expected = answer.cause if answer.difficulty == "clear" else "unknown"
        assert found[order_ref].cause == expected


@pytest.mark.parametrize("planted_type", ERROR_MIX)
def test_clear_case_gets_a_rule_proposal(session, planted_type):
    case = add_broken_order(session, planted_type, "clear")
    proposal = latest_proposal(session, case.id)

    assert case.status == "awaiting_approval"
    assert proposal.source == "rules"
    assert proposal.cause == planted_type
    assert proposal.decision == "pending"
    assert proposal.amount_paise == case.amount_at_risk_paise


@pytest.mark.parametrize("planted_type", ERROR_MIX)
@pytest.mark.parametrize("difficulty", ["tricky", "ambiguous"])
def test_unclear_case_waits_for_the_agent(session, planted_type, difficulty):
    case = add_broken_order(session, planted_type, difficulty)
    assert case.status == "open"
    assert latest_proposal(session, case.id) is None


def test_running_twice_opens_no_new_cases(session, owner_session):
    generate(owner_session)
    assert len(run_matching(session)) == 100
    assert run_matching(session) == []
    assert session.scalar(select(func.count()).select_from(Case)) == 100
    assert session.scalar(select(func.count()).select_from(Proposal)) == 61
