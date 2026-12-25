"""Builds one synthetic order at a time, either normal or broken.

Every error type has three levels:
- clear:     the records alone prove what happened, so SQL rules can solve it
- tricky:    a customer note or an unusual detail needs careful reading
- ambiguous: the evidence is too weak, so the correct answer is "unknown"
"""

import random
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from app.actions import ACTION_FOR_CAUSE
from app.models import BankSettlement, GatewayTransaction, Order

LETTERS = "abcdefghjkmnpqrstuvwxyz23456789"

# Notes that have nothing to do with the payment.
HARMLESS_NOTES = [
    "Please deliver after 6 pm.",
    "Leave the parcel with the security guard.",
    "Call me before delivery.",
    "This is a gift, please do not include the bill.",
]


@dataclass
class Scenario:
    """The records of one order. The answer fields are for evaluation only."""

    order_ref: str
    records: list = field(default_factory=list)
    planted_type: str = "normal"
    difficulty: str = "clear"
    cause: str = "none"

    @property
    def action(self) -> str:
        return ACTION_FOR_CAUSE[self.cause]


class Builder:
    """Small helpers that create matching records for one customer."""

    def __init__(self, rng: random.Random, start: datetime) -> None:
        self.rng = rng
        self.ordered_at = start + timedelta(minutes=rng.randrange(25 * 24 * 60))
        self.customer_id = self.new_id("cust")
        self.order_ref = self.new_id("ord")
        # Whole rupees between Rs 199 and Rs 9,999, stored as paise.
        self.amount = rng.randrange(199, 10_000) * 100
        self.scenario = Scenario(order_ref=self.order_ref)

    def new_id(self, prefix: str) -> str:
        # Random IDs give the agent no hint about the type of error.
        return f"{prefix}_{''.join(self.rng.choices(LETTERS, k=10))}"

    def order(
        self, status: str = "paid", note: str | None = None, refunded: int = 0
    ) -> None:
        self.scenario.records.append(
            Order(
                id=self.order_ref,
                customer_id=self.customer_id,
                amount_paise=self.amount,
                refunded_paise=refunded,
                status=status,
                customer_note=note,
                created_at=self.ordered_at,
            )
        )

    def other_order(self, status: str, amount: int) -> None:
        """Another order by the same customer, a few minutes earlier."""
        self.scenario.records.append(
            Order(
                id=self.new_id("ord"),
                customer_id=self.customer_id,
                amount_paise=amount,
                refunded_paise=0,
                status=status,
                created_at=self.ordered_at - timedelta(minutes=12),
            )
        )

    def transaction(
        self,
        amount: int,
        after: timedelta = timedelta(minutes=2),
        kind: str = "payment",
        status: str = "captured",
        settle_after: timedelta | None = timedelta(days=1),
        settled_amount: int | None = None,
    ) -> None:
        """A gateway transaction, plus its bank settlement unless told otherwise."""
        transaction_id = self.new_id("pay" if kind == "payment" else "rfnd")
        created_at = self.ordered_at + after
        self.scenario.records.append(
            GatewayTransaction(
                id=transaction_id,
                order_ref=self.order_ref,
                customer_id=self.customer_id,
                kind=kind,
                amount_paise=amount,
                status=status,
                created_at=created_at,
            )
        )
        if status == "captured" and settle_after is not None:
            settled = amount if settled_amount is None else settled_amount
            self.scenario.records.append(
                BankSettlement(
                    id=self.new_id("stl"),
                    gateway_ref=transaction_id,
                    amount_paise=settled if kind == "payment" else -settled,
                    settled_at=created_at + settle_after,
                )
            )


def normal_order(b: Builder) -> None:
    """Nine in ten are paid, the rest are abandoned or fully refunded."""
    note = b.rng.choice(HARMLESS_NOTES) if b.rng.random() < 0.1 else None
    pick = b.rng.random()
    if pick < 0.90:
        b.order(note=note)
        b.transaction(b.amount)
    elif pick < 0.95:
        b.order(status="pending", note=note)
    else:
        b.order(status="refunded", note=note, refunded=b.amount)
        b.transaction(b.amount)
        b.transaction(b.amount, after=timedelta(days=2), kind="refund")


def duplicate_payment(b: Builder, difficulty: str) -> None:
    if difficulty == "clear":
        note, gap = None, timedelta(minutes=b.rng.randint(3, 9))
    elif difficulty == "tricky":
        note = b.rng.choice(
            [
                "The app froze, so I paid again later. I was charged twice!",
                "Money was taken twice for the same order. Please return one.",
            ]
        )
        gap = timedelta(hours=b.rng.randint(2, 30))
    else:
        # Two payments days apart and no note: a mistake, or a second purchase?
        note, gap = None, timedelta(days=b.rng.randint(2, 4))
    b.order(note=note)
    b.transaction(b.amount)
    b.transaction(b.amount, after=gap)


def missing_confirmation(b: Builder, difficulty: str) -> None:
    if difficulty == "clear":
        b.order(status="pending")
        b.transaction(b.amount)
    elif difficulty == "tricky":
        b.order(
            status="pending",
            note="First try failed, second one worked. Why does it still say pending?",
        )
        b.transaction(b.amount, status="failed")
        b.transaction(b.amount, after=timedelta(minutes=6))
    else:
        # Paid after the order was cancelled: refund it, or reopen the order?
        b.order(status="cancelled")
        b.transaction(b.amount, after=timedelta(hours=5))


def wrong_amount(b: Builder, difficulty: str) -> None:
    extra = b.rng.randrange(20, 150) * 100
    note = None
    if difficulty == "tricky":
        note = b.rng.choice(
            [
                "I was charged more than the price shown at checkout.",
                "A delivery fee was added, but the page said free delivery.",
            ]
        )
    elif difficulty == "ambiguous":
        note = b.rng.choice(
            [
                "I think I agreed to gift wrap on the phone, not sure what it cost.",
                "I may have added a tip for the delivery person.",
            ]
        )
    b.order(note=note)
    b.transaction(b.amount + extra)


def late_settlement(b: Builder, difficulty: str) -> None:
    if difficulty == "ambiguous":
        # The bank paid late and paid less, and nothing explains the difference.
        b.order()
        b.transaction(
            b.amount,
            settle_after=timedelta(days=6),
            settled_amount=b.amount - b.rng.randrange(15, 90) * 100,
        )
    else:
        note = b.rng.choice(HARMLESS_NOTES) if difficulty == "tricky" else None
        b.order(note=note)
        b.transaction(b.amount, settle_after=None)


def partial_refund(b: Builder, difficulty: str) -> None:
    refund = b.amount * b.rng.choice([10, 20, 25, 50]) // 100
    later = timedelta(days=2)
    if difficulty == "clear":
        b.order()
        b.transaction(b.amount)
        b.transaction(refund, after=later, kind="refund")
    elif difficulty == "tricky":
        b.order(note="One item was damaged. I got part of my money back, thank you.")
        b.transaction(b.amount)
        b.transaction(refund, after=later, kind="refund", settle_after=None)
    else:
        # The refund never finished, so nobody knows if the customer got it.
        b.order()
        b.transaction(b.amount)
        b.transaction(refund, after=later, kind="refund", status="pending")


def missing_order(b: Builder, difficulty: str) -> None:
    # The order itself is never created. Only the payment exists.
    if difficulty == "tricky":
        # The customer has another unpaid order, but for a different amount.
        b.other_order(status="pending", amount=b.amount + 35_000)
    elif difficulty == "ambiguous":
        # Same customer, same amount, same day: was the reference mistyped?
        b.other_order(status="pending", amount=b.amount)
    b.transaction(b.amount)


# How many clear, tricky and ambiguous cases to create. The total is 100.
ERROR_MIX = {
    "duplicate_payment": (duplicate_payment, 10, 4, 3),
    "missing_confirmation": (missing_confirmation, 11, 4, 2),
    "wrong_amount": (wrong_amount, 10, 4, 3),
    "late_settlement": (late_settlement, 11, 4, 2),
    "partial_refund": (partial_refund, 10, 4, 2),
    "missing_order": (missing_order, 9, 4, 3),
}


def build_normal(rng: random.Random, start: datetime) -> Scenario:
    builder = Builder(rng, start)
    normal_order(builder)
    return builder.scenario


def build_error(
    rng: random.Random, start: datetime, planted_type: str, difficulty: str
) -> Scenario:
    builder = Builder(rng, start)
    ERROR_MIX[planted_type][0](builder, difficulty)
    scenario = builder.scenario
    scenario.planted_type = planted_type
    scenario.difficulty = difficulty
    scenario.cause = "unknown" if difficulty == "ambiguous" else planted_type
    return scenario
