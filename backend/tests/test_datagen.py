"""The generator creates the right number and mix of cases."""

from collections import Counter

from sqlalchemy import func, select

from app.models import BankSettlement, EvalAnswer, GatewayTransaction, Order
from datagen.generate import generate


def test_creates_100_error_cases_split_60_and_40(owner_session):
    generate(owner_session)
    answers = owner_session.scalars(select(EvalAnswer)).all()

    assert len(answers) == 100
    assert Counter(answer.split for answer in answers) == {"dev": 60, "test": 40}
    assert len({answer.planted_type for answer in answers}) == 6
    assert sum(answer.cause == "unknown" for answer in answers) == 15
    # Both splits need ambiguous cases, or "not sure" is never tested.
    unclear = {a.split for a in answers if a.difficulty == "ambiguous"}
    assert unclear == {"dev", "test"}


def test_same_seed_creates_same_data(owner_session):
    def fingerprint():
        query = select(Order.id, Order.amount_paise).order_by(Order.id)
        return owner_session.execute(query).all()

    generate(owner_session, seed=7)
    first = fingerprint()
    for model in (EvalAnswer, Order, GatewayTransaction):
        owner_session.query(model).delete()
    owner_session.query(BankSettlement).delete()
    generate(owner_session, seed=7)
    assert fingerprint() == first


def test_creates_1000_normal_orders(owner_session):
    generate(owner_session)
    broken = set(owner_session.scalars(select(EvalAnswer.order_ref)))
    references = set(owner_session.scalars(select(Order.id)))
    # Seven of the missing-order cases also add one unpaid order.
    assert len(references - broken) == 1_000 + 7
    assert owner_session.scalar(select(func.min(Order.amount_paise))) > 0
