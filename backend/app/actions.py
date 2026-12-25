"""The corrections PayTrace knows, and the rules each one must pass.

The model never decides an amount. It names an action and a record, and this
file works out the amount from the database.
"""

from dataclasses import dataclass

from sqlalchemy import Connection, select

from app.models import BankSettlement, GatewayTransaction, Order

# Each cause allows exactly one action.
ACTION_FOR_CAUSE = {
    "duplicate_payment": "refund_payment",
    "wrong_amount": "refund_payment",
    "missing_confirmation": "mark_order_paid",
    "partial_refund": "record_refund",
    "missing_order": "create_missing_order",
    "late_settlement": "wait_for_settlement",
    "unknown": "manual_review",
}


class InvalidAction(Exception):
    """The records do not support this action."""


@dataclass
class Plan:
    target_id: str | None
    amount_paise: int


def plan_action(
    connection: Connection, order_ref: str, action: str, target_id: str | None
) -> Plan:
    """Check an action against the records and work out its amount."""
    if action == "manual_review":
        return Plan(target_id=None, amount_paise=0)

    order = connection.execute(
        select(Order.__table__).where(Order.id == order_ref)
    ).one_or_none()
    captured = connection.execute(
        select(GatewayTransaction.__table__).where(
            GatewayTransaction.order_ref == order_ref,
            GatewayTransaction.status == "captured",
        )
    ).all()
    payments = {row.id: row for row in captured if row.kind == "payment"}
    paid = sum(row.amount_paise for row in payments.values())
    refunded = sum(row.amount_paise for row in captured if row.kind == "refund")

    if action == "refund_payment":
        if order is None or target_id not in payments:
            raise InvalidAction("The payment does not belong to this order.")
        excess = paid - refunded - (order.amount_paise - order.refunded_paise)
        if not 0 < excess <= payments[target_id].amount_paise:
            raise InvalidAction("This order has no extra money to refund.")
        return Plan(target_id, excess)

    if action == "wait_for_settlement":
        if target_id not in payments:
            raise InvalidAction("The payment does not belong to this order.")
        settled = connection.execute(
            select(BankSettlement.id).where(BankSettlement.gateway_ref == target_id)
        ).first()
        if settled:
            raise InvalidAction("The bank has already settled this payment.")
        return Plan(target_id, payments[target_id].amount_paise)

    # The remaining actions always act on the case's own order.
    if target_id != order_ref:
        raise InvalidAction("The action must target this case's order.")

    if action == "mark_order_paid":
        if order is None or order.status != "pending" or paid != order.amount_paise:
            raise InvalidAction("The payment does not match a pending order.")
        return Plan(order_ref, order.amount_paise)

    if action == "record_refund":
        if (
            order is None
            or not 0 < refunded - order.refunded_paise < order.amount_paise
        ):
            raise InvalidAction("There is no unrecorded partial refund.")
        return Plan(order_ref, refunded - order.refunded_paise)

    if action == "create_missing_order":
        if order is not None or paid == 0:
            raise InvalidAction("The order exists, or no payment was captured.")
        return Plan(order_ref, paid)

    raise InvalidAction(f"Unknown action: {action}")
