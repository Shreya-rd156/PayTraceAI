"""A free stand-in for a language model, used for learning and for tests.

It looks up records like the real model would, then follows simple if-rules.
Its evaluation scores say nothing about a real model.
"""

import json
from datetime import datetime, timedelta
from typing import Any

from app.actions import ACTION_FOR_CAUSE
from app.agent.llm import Reply


class MockLLM:
    name = "mock"

    def chat(
        self,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
        must_submit: bool,
    ) -> Reply:
        results = read_results(messages)
        names = {result["tool"] for result in results}

        if must_submit or "get_settlements" in names:
            calls = [("submit_finding", decide(results))]
        elif not names:
            order_ref = messages[1]["content"].split("reference ")[1].split(".")[0]
            calls = [
                ("get_order", {"id": order_ref}),
                ("get_gateway_transactions", {"id": order_ref}),
            ]
        else:
            transactions = records_from(results, "get_gateway_transactions")
            calls = [("get_settlements", {"id": row["id"]}) for row in transactions]
            customer_id = transactions[0]["customer_id"]
            calls.append(("find_customer_orders", {"id": customer_id}))

        return Reply(message=tool_call_message(calls), tokens=0, cost_micro_usd=0)


def tool_call_message(calls: list[tuple[str, dict[str, Any]]]) -> dict[str, Any]:
    """Build a reply in the same format a real API uses."""
    return {
        "role": "assistant",
        "content": "",
        "tool_calls": [
            {
                "id": f"call_{number}",
                "type": "function",
                "function": {"name": name, "arguments": json.dumps(arguments)},
            }
            for number, (name, arguments) in enumerate(calls)
        ],
    }


def read_results(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Collect every lookup result found in the conversation."""
    results = []
    for message in messages:
        if message["role"] == "tool":
            results.append(json.loads(message["content"]))
        elif message["content"].startswith("["):  # the single-prompt method
            results.extend(json.loads(message["content"]))
    return results


def records_from(results: list[dict[str, Any]], tool: str) -> list[dict[str, Any]]:
    return [
        record
        for result in results
        if result["tool"] == tool
        for record in result.get("records", [])
    ]


def decide(results: list[dict[str, Any]]) -> dict[str, Any]:
    orders = records_from(results, "get_order")
    transactions = records_from(results, "get_gateway_transactions")
    settlements = records_from(results, "get_settlements")
    customer_orders = records_from(results, "find_customer_orders")

    payments = sorted(
        (
            row
            for row in transactions
            if row["kind"] == "payment" and row["status"] == "captured"
        ),
        key=lambda row: row["created_at"],
    )
    refunds = [row for row in transactions if row["kind"] == "refund"]
    evidence = [row["id"] for row in [*orders, *transactions, *settlements]]
    cause = find_cause(orders, payments, refunds, settlements, customer_orders)

    if cause == "unknown" or not payments:
        target = None
    elif cause in ("duplicate_payment", "wrong_amount", "late_settlement"):
        target = payments[-1]["id"]
    else:
        target = payments[-1]["order_ref"]

    return {
        "cause": cause,
        "evidence_ids": evidence,
        "action": ACTION_FOR_CAUSE[cause],
        "target_id": target,
        "needs_review": cause == "unknown",
        "explanation": EXPLANATIONS[cause],
    }


def find_cause(
    orders: list[dict[str, Any]],
    payments: list[dict[str, Any]],
    refunds: list[dict[str, Any]],
    settlements: list[dict[str, Any]],
    customer_orders: list[dict[str, Any]],
) -> str:
    if not payments:
        return "unknown"
    amount = payments[-1]["amount_paise"]

    if not orders:
        similar = any(
            row["status"] == "pending" and row["amount_paise"] == amount
            for row in customer_orders
        )
        return "unknown" if similar else "missing_order"

    order = orders[0]
    note = (order["untrusted_customer_note"] or "").lower()

    if order["status"] == "cancelled":
        return "unknown"
    if refunds:
        finished = all(row["status"] == "captured" for row in refunds)
        return "partial_refund" if finished else "unknown"
    if len(payments) == 2:
        first, second = (datetime.fromisoformat(row["created_at"]) for row in payments)
        soon = second - first <= timedelta(minutes=10)
        return "duplicate_payment" if soon or "twice" in note else "unknown"
    if order["status"] == "pending":
        return "missing_confirmation"
    if amount > order["amount_paise"]:
        intended = "tip" in note or "gift wrap" in note
        return "unknown" if intended else "wrong_amount"
    return "unknown" if settlements else "late_settlement"


EXPLANATIONS = {
    "duplicate_payment": "The same order was paid twice. The customer paid the full "
    "amount both times, so the later payment should go back.",
    "missing_confirmation": "One payment succeeded for the full amount, but the shop "
    "still shows the order as pending.",
    "wrong_amount": "The gateway captured more than the order total, and nothing "
    "shows that the customer agreed to it.",
    "late_settlement": "The payment was captured, but the bank has no settlement "
    "for it after more than three days.",
    "partial_refund": "The gateway refunded part of the payment, but the shop's "
    "order does not show any refund.",
    "missing_order": "The gateway captured a payment, but the shop has no order with "
    "this reference and no similar unpaid order.",
    "unknown": "The records allow more than one explanation, so a person should "
    "check with the customer or the payment gateway.",
}
