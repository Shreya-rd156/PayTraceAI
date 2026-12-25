"""The exact shape of an answer, and the checks every answer must pass."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection

from app.actions import ACTION_FOR_CAUSE, InvalidAction, plan_action

Cause = Literal[
    "duplicate_payment",
    "missing_confirmation",
    "wrong_amount",
    "late_settlement",
    "partial_refund",
    "missing_order",
    "unknown",
]
Action = Literal[
    "refund_payment",
    "mark_order_paid",
    "record_refund",
    "create_missing_order",
    "wait_for_settlement",
    "manual_review",
]


class Finding(BaseModel):
    """What the model must send back. Anything else is refused."""

    model_config = ConfigDict(extra="forbid")

    cause: Cause = Field(description="The cause, or unknown if evidence is weak.")
    evidence_ids: list[str] = Field(
        max_length=20, description="IDs of the records that prove the cause."
    )
    action: Action = Field(description="The one action that fits the cause.")
    target_id: str | None = Field(
        description="The payment ID or order reference to act on. "
        "Use null for manual_review."
    )
    needs_review: bool = Field(
        description="True if a person should look extra carefully."
    )
    explanation: str = Field(
        max_length=600, description="Two or three plain sentences for a reviewer."
    )


def not_sure(reason: str, evidence_ids: list[str] | None = None) -> Finding:
    """The safe answer: explain why, and leave the case to a person."""
    return Finding(
        cause="unknown",
        evidence_ids=evidence_ids or [],
        action="manual_review",
        target_id=None,
        needs_review=True,
        explanation=reason,
    )


def check_finding(
    connection: Connection, order_ref: str, finding: Finding, known_ids: list[str]
) -> Finding:
    """Never trust the model. Turn any unsupported answer into "not sure"."""
    evidence = [item for item in finding.evidence_ids if item in known_ids]

    if finding.cause == "unknown":
        return not_sure(finding.explanation, evidence)
    if not evidence or len(evidence) != len(finding.evidence_ids):
        return not_sure("The answer cited records that were never looked up.", evidence)
    if finding.action != ACTION_FOR_CAUSE[finding.cause]:
        return not_sure("The proposed action does not fit the cause.", evidence)
    try:
        plan_action(connection, order_ref, finding.action, finding.target_id)
    except InvalidAction as error:
        return not_sure(f"The records do not support this action. {error}", evidence)

    # Refunds always get a careful look, whatever the model says.
    if finding.action == "refund_payment":
        return finding.model_copy(update={"needs_review": True})
    return finding
