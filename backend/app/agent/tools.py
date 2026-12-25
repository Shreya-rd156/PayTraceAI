"""The agent's five lookup tools. All of them only read.

They run with the paytrace_agent login, so PostgreSQL itself refuses any write.
"""

from datetime import datetime
from typing import Any

from sqlalchemy import Connection, exists, select

from app.agent.output import Finding
from app.models import BankSettlement, GatewayTransaction, Order

MAX_ROWS = 20
MAX_NOTE_LENGTH = 500

# Tool name: (description, table, column to search)
LOOKUPS = {
    "get_order": (
        "Get the shop's order for an order reference.",
        Order,
        Order.id,
    ),
    "get_gateway_transactions": (
        "Get all payments and refunds for an order reference.",
        GatewayTransaction,
        GatewayTransaction.order_ref,
    ),
    "get_settlements": (
        "Get the bank settlements for one payment or refund ID.",
        BankSettlement,
        BankSettlement.gateway_ref,
    ),
    "find_customer_orders": (
        "Get all orders by a customer ID, to look for a mistyped reference.",
        Order,
        Order.customer_id,
    ),
    "find_customer_payments": (
        "Get all payments and refunds by a customer ID.",
        GatewayTransaction,
        GatewayTransaction.customer_id,
    ),
}

SUBMIT_TOOL = {
    "type": "function",
    "function": {
        "name": "submit_finding",
        "description": "Finish the investigation with your answer.",
        "parameters": Finding.model_json_schema(),
    },
}


def tool_definitions() -> list[dict[str, Any]]:
    """Describe the tools in the format LLM APIs expect."""
    lookups = [
        {
            "type": "function",
            "function": {
                "name": name,
                "description": description,
                "parameters": {
                    "type": "object",
                    "properties": {"id": {"type": "string"}},
                    "required": ["id"],
                    "additionalProperties": False,
                },
            },
        }
        for name, (description, _, _) in LOOKUPS.items()
    ]
    return [*lookups, SUBMIT_TOOL]


def clean_value(value: Any) -> Any:
    return value.isoformat() if isinstance(value, datetime) else value


def clean_record(row: Any) -> dict[str, Any]:
    """Turn a database row into plain data, and label the note as untrusted."""
    record = {key: clean_value(value) for key, value in row._mapping.items()}
    if "customer_note" in record:
        note = record.pop("customer_note")
        record["untrusted_customer_note"] = note[:MAX_NOTE_LENGTH] if note else None
    return record


def run_lookup(
    connection: Connection, name: str, record_id: Any, known_ids: list[str]
) -> dict[str, Any]:
    """Run one lookup. The agent may use only IDs from this case."""
    if name not in LOOKUPS:
        return {"tool": name, "error": "This tool does not exist."}
    if record_id not in known_ids:
        return {"tool": name, "error": "This ID is not part of the case."}

    _, model, column = LOOKUPS[name]
    rows = connection.execute(
        select(model.__table__).where(column == record_id).limit(MAX_ROWS)
    ).all()
    result = {
        "tool": name,
        "id": record_id,
        "records": [clean_record(row) for row in rows],
    }
    # Models are weak at arithmetic, so the code does the comparing for them.
    if name == "get_gateway_transactions":
        result["minutes_between_payments"] = minutes_between_payments(rows)
    if name == "find_customer_orders":
        amounts = unmatched_amounts(connection, record_id)
        for record in result["records"]:
            record["same_amount_as_payment_without_order"] = (
                record["amount_paise"] in amounts
            )
    return result


def minutes_between_payments(rows: Any) -> int | None:
    """The gap between the last two successful payments, if there are two."""
    times = sorted(
        row.created_at
        for row in rows
        if row.kind == "payment" and row.status == "captured"
    )
    if len(times) < 2:
        return None
    return round((times[-1] - times[-2]).total_seconds() / 60)


def unmatched_amounts(connection: Connection, customer_id: str) -> set[int]:
    """Amounts this customer paid for orders that the shop does not have."""
    return set(
        connection.scalars(
            select(GatewayTransaction.amount_paise).where(
                GatewayTransaction.customer_id == customer_id,
                GatewayTransaction.kind == "payment",
                GatewayTransaction.status == "captured",
                ~exists().where(Order.id == GatewayTransaction.order_ref),
            )
        )
    )


def collect_ids(result: dict[str, Any]) -> list[str]:
    """List every ID in a result. The agent may look these up next."""
    id_fields = ("id", "order_ref", "gateway_ref", "customer_id")
    return [
        record[field]
        for record in result.get("records", [])
        for field in id_fields
        if field in record
    ]
